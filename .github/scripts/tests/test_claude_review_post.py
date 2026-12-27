import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from claude_review_post import MAX_REMARKS, lines_in_diff, review

PATCH = "@@ -1,3 +1,4 @@\n a\n-b\n+B\n+new\n c\n@@ -20,2 +21,2 @@ def f():\n x\n+y\n\\ No newline at end of file"
FILES = [{"filename": "a.py", "patch": PATCH}, {"filename": "robot.stl"}]


def remark(path="a.py", line=2):
    return {"kind": "bug", "path": path, "line": line, "text": "It breaks."}


def test_only_the_lines_the_diff_shows_can_be_commented():
    assert lines_in_diff(PATCH) == {1, 2, 3, 4, 21, 22}


def test_a_remark_on_the_diff_is_a_comment_on_its_line():
    assert review([remark()], FILES, True)["comments"] == [
        {"path": "a.py", "line": 2, "side": "RIGHT", "body": "**Bug**: It breaks."}]


def test_a_remark_outside_the_diff_goes_in_the_body():
    for lost in (remark(line=10), remark(path="robot.stl"), remark(path="other.py")):
        posted = review([lost], FILES, True)
        assert posted["comments"] == []
        assert f"`{lost['path']}:{lost['line']}` **Bug**: It breaks." in posted["body"]


def test_a_review_stays_short():
    assert len(review([remark()] * (MAX_REMARKS + 3), FILES, True)["comments"]) == MAX_REMARKS


def test_only_the_first_review_says_that_there_is_nothing():
    assert review([], FILES, True)["body"] == "Claude review: nothing to report."
    assert review([], FILES, False) is None
