#!/usr/bin/env python3
"""Check the work of the Fixer without AI: fixer_prove.py <patch>.

The test of each fix must fail on the commit, then pass with the whole patch, and so must the related tests.
Reads $REMARKS and the $RESULT of the agent, writes the outputs fixed, subject, answers, report and ask.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

TIMEOUT = 15 * 60
# Only a person with a robot can try a change of these.
MOVES_THE_ROBOT = (
    "modules/",
    "control_panel/src/Constants/rosConfig.ts",
    "control_panel/src/Pages/RobotControlPanel.tsx",
    "control_panel/src/Services/api/",
    "control_panel/src/Services/ros/",
    "control_panel/src/Utils/motorOverheat",
    "control_panel/src/features/hardwareConfiguration/",
    "control_panel/src/hooks/useMotorOverheatGuard.ts",
)


class Unproved(Exception):
    pass


def git_apply(*arguments: str) -> str:
    return subprocess.run(["git", "apply", *arguments], check=True, capture_output=True, text=True).stdout


def passes(command: str) -> bool:
    print(f"::group::{command}", flush=True)
    try:
        return subprocess.run(["bash", "-c", command], timeout=TIMEOUT).returncode == 0
    except subprocess.TimeoutExpired:
        raise Unproved(f"`{command}` takes more than {TIMEOUT // 60} minutes") from None
    finally:
        print("::endgroup::", flush=True)


def can_move_the_robot(path: str) -> bool:
    harmless = path.endswith(".md") or "/test/" in path or "/tests/" in path
    return path.startswith(MOVES_THE_ROBOT) and not harmless


def needs_a_test(remark: dict) -> bool:
    return remark["kind"] == "bug" and not remark["path"].endswith(".md")


def prove(fixed: list[dict], checks: list[str], patch: str, changed: set[str]) -> None:
    if not changed:
        raise Unproved("the patch is empty")
    for answer in fixed:
        # A test missing from the patch fails first only because its file does not exist.
        if needs_a_test(answer) and not (answer["command"] and answer["tests"] and changed.issuperset(answer["tests"])):
            raise Unproved(f"no test of the patch shows the bug of `{answer['path']}`")
    commands = [answer["command"] for answer in fixed if answer["command"]]
    if not commands and not checks:
        raise Unproved("no test was run")
    # CI already failed without the tests of the patch, and the fix can be in one of them.
    for answer in fixed:
        if answer["kind"] == "ci" and answer["command"] and passes(answer["command"]):
            raise Unproved(f"`{answer['command']}` already passes without the fix")
    tests = sorted({test for answer in fixed for test in answer["tests"]} & changed)
    if tests:
        git_apply(*(f"--include={test}" for test in tests), patch)
    for answer in fixed:
        if answer["kind"] != "ci" and answer["command"] and passes(answer["command"]):
            raise Unproved(f"`{answer['command']}` already passes without the fix")
    if changed - set(tests):
        git_apply(*(f"--exclude={test}" for test in tests), patch)
    for command in [*commands, *checks]:
        if not passes(command):
            raise Unproved(f"`{command}` fails with the fix")


def settle(remarks: list[dict], result: dict, patch: str) -> list[dict]:
    """Each remark with its final verdict: the one of the agent, unless its fix is not proved."""
    said = {verdict["remark"]: verdict for verdict in result["verdicts"]}
    silent = {"verdict": "left", "reason": "The Fixer gave no answer.", "tests": [], "command": ""}
    answers = [{**remark, **said.get(number, silent)} for number, remark in enumerate(remarks)]
    fixed = [answer for answer in answers if answer["verdict"] == "fixed"]
    changed = {line.split("\t")[2] for line in git_apply("--numstat", patch).splitlines()} if fixed else set()
    if any(map(can_move_the_robot, changed)):
        for answer in fixed:
            answer["verdict"] = "human"
            answer["reason"] += " The fix changes code that can move the robot, try it on one: it is the artifact `fix` of the run."
    elif fixed:
        try:
            prove(fixed, result["checks"], patch, changed)
        except Unproved as problem:
            for answer in fixed:
                answer["verdict"] = "left"
                answer["reason"] += f" Not pushed: {problem}."
    for answer in answers:
        if answer["kind"] == "ci" and answer["verdict"] != "fixed":
            answer["verdict"] = "human"
    return answers


def line(answer: dict) -> str:
    where = f" `{answer['path']}:{answer['line']}`" if answer["path"] else ""
    return f"- **{answer['verdict'].capitalize()}**{where}: {answer['reason']}"


def main() -> None:
    result = json.loads(os.environ["RESULT"])
    # git refuses a patch without any change.
    patch = sys.argv[1]
    if not os.path.getsize(patch):
        result["verdicts"] = [
            {**verdict, "verdict": "left"} if verdict["verdict"] == "fixed" else verdict for verdict in result["verdicts"]
        ]
    answers = settle(json.loads(os.environ["REMARKS"]), result, patch)
    outputs = {
        "fixed": json.dumps(any(answer["verdict"] == "fixed" for answer in answers)),
        "subject": result["subject"].splitlines()[0] if result["subject"] else "",
        "answers": json.dumps(answers),
        "report": "\n".join(map(line, answers)),
        "ask": "\n".join(line(answer) for answer in answers if answer["verdict"] == "human"),
    }
    print(outputs["report"])
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.writelines(f"{name}<<END_OF_{name}\n{value}\nEND_OF_{name}\n" for name, value in outputs.items())


if __name__ == "__main__":
    main()
