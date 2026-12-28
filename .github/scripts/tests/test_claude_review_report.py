import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import claude_review_report
from claude_review_report import MAX_REMARKS, annotation, summary


def remark(**changes):
    return {"kind": "bug", "path": "a.py", "line": 2, "text": "It breaks."} | changes


def test_a_remark_is_shown_on_its_line_of_the_diff():
    assert annotation(remark()) == "::warning file=a.py,line=2,title=Claude bug::It breaks."


def test_a_remark_cannot_start_another_workflow_command():
    shown = annotation(remark(path="a,b:c.py", text="100%\n::error::x"))
    assert shown == "::warning file=a%2Cb%3Ac.py,line=2,title=Claude bug::100%25%0A::error::x"


def test_the_summary_lists_the_remarks_or_says_that_there_is_none():
    assert "- `a.py:2` **Bug**: It breaks." in summary([remark()])
    assert summary([]) == "Claude review: nothing to report."


def test_the_next_review_gets_the_remarks_of_every_earlier_one(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))
    for sha, found in (("one", [remark()] * (MAX_REMARKS + 3)), ("two", [])):
        monkeypatch.setenv("HEAD_SHA", sha)
        monkeypatch.setenv("RESULT", json.dumps({"remarks": found}))
        claude_review_report.main()
    kept = json.loads(claude_review_report.HISTORY.read_text())
    assert [(review["commit"], len(review["remarks"])) for review in kept] == [("one", MAX_REMARKS), ("two", 0)]
    assert capsys.readouterr().out.count("::warning") == MAX_REMARKS
