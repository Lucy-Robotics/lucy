from __future__ import annotations

import os
from urllib.parse import quote

STATES = {
    "fixed": "Fixed", "rejected": "Not a problem", "left": "Not fixed",
    "question": "Needs your choice", "try": "Ready, try it on the robot",
}


def repository_url() -> str:
    return f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"


def one_line(text: str) -> str:
    return " ".join(text.split())


def place(remark: dict) -> str:
    if not remark["path"]:
        return ""
    link = f"{repository_url()}/blob/{os.environ['HEAD_SHA']}/{quote(remark['path'])}#L{remark['line']}"
    return f"[`{remark['path']}:{remark['line']}`]({link})"


def checked(answer: dict) -> str:
    return "\n\n".join(filter(None, [place(answer), answer["details"]]))


def message(wanted: str, visible: list[str], folded: list[str]) -> str:
    fold = "\n\n".join(["<details><summary>What I checked</summary>", *filter(None, folded), "</details>"])
    return "\n\n".join([f"**{one_line(wanted)}**", *filter(None, visible), fold])


def question(answer: dict) -> str:
    names = ["A, advised", "B", "C"]
    choices = "\n".join(f"- **{name}:** {one_line(choice)}" for name, choice in zip(names, answer["choices"]))
    return message(answer["headline"], [one_line(answer["happens"]), choices], [checked(answer)])


def try_it(answer: dict) -> str:
    return f"Try: {one_line(answer['try'])}" if answer["try"] else ""


def to_try(answers: list[dict]) -> str:
    run = os.environ["GITHUB_RUN_ID"]
    get_it = (
        f"Get the fix from [this run]({repository_url()}/actions/runs/{run}#artifacts), or with "
        f"`gh run download {run} -R {os.environ['GITHUB_REPOSITORY']} -n fix && git apply fix.patch`"
    )
    if len(answers) == 1:
        visible = [one_line(answers[0]["happens"]), try_it(answers[0])]
        return message("A fix is ready, try it on the robot before it goes in", visible, [checked(answers[0]), get_it])
    fixes = "\n".join("\n  ".join(filter(None, [f"- **{one_line(answer['headline'])}**", try_it(answer)])) for answer in answers)
    folded = [f"{one_line(answer['happens'])}\n\n{checked(answer)}" for answer in answers]
    return message(f"{len(answers)} fixes are ready, try them on the robot before they go in", [fixes], [*folded, get_it])


def red_ci(answer: dict) -> str:
    return message(answer["headline"] or "CI fails and I have no proved fix, please look at it", [one_line(answer["happens"])], [checked(answer)])


def for_a_person(answers: list[dict]) -> str:
    ready = [answer for answer in answers if answer["verdict"] == "try"]
    questions = [answer for answer in answers if answer["verdict"] == "question"]
    red = [answer for answer in answers if answer["kind"] == "ci" and answer["verdict"] in ("left", "rejected")]
    return "\n\n---\n\n".join([*([to_try(ready)] if ready else []), *map(question, questions), *map(red_ci, red)])


def out_of_tries(remarks: list[dict], tries: int) -> str:
    problems = "1 problem is" if len(remarks) == 1 else f"{len(remarks)} problems are"
    titles = "\n".join(f"- {one_line(remark['title'])}" for remark in remarks)
    folded = ["\n\n".join(filter(None, [place(remark), remark["text"]])) for remark in remarks]
    return message(f"Please finish this one, {problems} left after my {tries} fixes", [titles], folded)


def report(answers: list[dict]) -> str:
    lines = []
    for answer in answers:
        where = f", {place(answer)}" if answer["path"] else ""
        lines.append(f"- **{STATES[answer['verdict']]}**{where}: {one_line(answer['happens'])}")
        if answer["details"]:
            lines.append(f"  - {one_line(answer['details'])}")
    return "\n".join(lines)
