import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from review_cases import CLAUDE, CODERABBIT, case

PULL = {"number": 7, "title": "feat(x): y", "head": {"sha": "last"}}
REVIEW = {"user": {"login": CLAUDE}, "body": "Claude review: nothing to report.", "commit_id": "first"}


def comment(login, id=1, reply_to=None, association="NONE", down=0):
    return {
        "id": id, "in_reply_to_id": reply_to, "user": {"login": login}, "author_association": association,
        "original_commit_id": "first", "path": "a.py", "original_line": 3, "body": f"by {login}",
        "reactions": {"+1": 0, "-1": down},
    }


def test_a_problem_that_only_coderabbit_saw_is_a_case():
    found = case(PULL, [REVIEW], [comment(CODERABBIT)])
    assert found["claude_reviews"] == [{"commit": "first", "body": REVIEW["body"]}]
    assert [remark["author"] for remark in found["remarks"]] == [CODERABBIT]


def test_the_answer_of_the_team_to_claude_is_a_case():
    found = case(PULL, [REVIEW], [comment(CLAUDE), comment("mathieu", 2, 1, "MEMBER")])
    assert found["remarks"][0]["replies"] == ["by mathieu"]
    assert case(PULL, [REVIEW], [comment(CLAUDE, down=1)])


def test_a_stranger_teaches_nothing():
    assert case(PULL, [REVIEW], [comment("stranger")]) is None
    assert case(PULL, [REVIEW], [comment(CLAUDE), comment("stranger", 2, 1)]) is None


def test_no_case_without_a_review_by_claude_or_an_opinion_on_it():
    assert case(PULL, [], [comment(CODERABBIT)]) is None
    assert case(PULL, [REVIEW], [comment(CLAUDE)]) is None
