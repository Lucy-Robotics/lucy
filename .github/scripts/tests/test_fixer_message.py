import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fixer_message import for_a_person, out_of_tries, report


@pytest.fixture(autouse=True)
def run(monkeypatch):
    for name, value in {
        "GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "Lucy-Robotics/lucy", "GITHUB_RUN_ID": "7", "HEAD_SHA": "abc",
    }.items():
        monkeypatch.setenv(name, value)


def answer(verdict, **changes):
    return {
        "kind": "bug", "path": "a b.ts", "line": 3, "verdict": verdict, "headline": "Hands drove the arm.",
        "happens": "Hands still drove the arm after leaving the page. It now stops.", "choices": [],
        "try": "open HANDS, leave the page, show a hand. The arm must not move.", "details": "The new test fails without the fix.",
    } | changes


def test_a_question_shows_what_is_asked_then_the_choices_and_folds_the_proof():
    asked = answer("question", kind="ci", path="", headline="Which tolerance\nfor the pose check?", happens="It misses by 0.042 rad.",
                   choices=["accept 0.045", "a stiffer servo"], details="Replayed in MuJoCo.")
    assert for_a_person([asked]) == """**Which tolerance for the pose check?**

It misses by 0.042 rad.

- **A, advised:** accept 0.045
- **B:** a stiffer servo

<details><summary>What I checked</summary>

Replayed in MuJoCo.

</details>"""


def test_a_fix_to_try_gives_the_steps_and_folds_where_to_get_it():
    visible, folded = for_a_person([answer("try")]).split("<details>")
    assert visible == """**A fix is ready, try it on the robot before it goes in**

Hands still drove the arm after leaving the page. It now stops.

Try: open HANDS, leave the page, show a hand. The arm must not move.

"""
    assert "[`a b.ts:3`](https://github.com/Lucy-Robotics/lucy/blob/abc/a%20b.ts#L3)" in folded
    assert "https://github.com/Lucy-Robotics/lucy/actions/runs/7#artifacts" in folded


def test_several_fixes_are_one_block_with_a_line_each_and_every_question_has_its_own():
    said = for_a_person([answer("question", headline="Stop at once?"), answer("try"), answer("try", headline="No steering.", **{"try": ""})])
    fixes, question = said.split("\n\n---\n\n")
    assert fixes.startswith("""**2 fixes are ready, try them on the robot before they go in**

- **Hands drove the arm.**
  Try: open HANDS, leave the page, show a hand. The arm must not move.
- **No steering.**
""")
    assert question.startswith("**Stop at once?**")


def test_a_person_is_told_about_a_red_ci_but_not_about_a_remark_that_asks_nothing():
    assert for_a_person([answer("fixed"), answer("left"), answer("rejected")]) == ""
    assert for_a_person([answer("left", kind="ci", headline="Run it again")]).startswith("**Run it again**")
    assert for_a_person([answer("left", kind="ci", headline="")]).startswith("**CI fails and I have no proved fix, please look at it**")


def test_after_the_last_try_the_problems_are_a_list_of_titles():
    remark = {"kind": "bug", "path": "a.sh", "line": 2, "title": "The install stops", "text": "A long explanation."}
    visible, folded = out_of_tries([remark], 3).split("<details>")
    assert visible == "**Please finish this one, 1 problem is left after my 3 fixes**\n\n- The install stops\n\n"
    assert "A long explanation." in folded


@pytest.mark.parametrize("verdict", ["fixed", "rejected", "left", "question", "try"])
def test_no_name_of_a_verdict_is_shown_to_people(verdict):
    shown = report([answer(verdict)]) + for_a_person([answer(verdict)])
    assert not {"Human", "Left", "Rejected"} & set(shown.replace("*", " ").split())
