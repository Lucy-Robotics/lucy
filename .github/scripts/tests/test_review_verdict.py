import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from review_verdict import anonymous, is_better, sheet, table, totals

BUG, COPY = {"kind": "bug"}, {"kind": "duplication"}
TRIALS = {"old-0-1": [BUG, COPY], "old-0-2": [COPY], "new-0-1": [BUG], "new-0-2": [BUG, BUG]}


def judged(**marks):
    return [
        {"id": anonymous(name.replace("_", "-")), "found": found, "others": others, "false_alarms": false}
        for name, (found, others, false) in marks.items()
    ]


def test_the_sheet_does_not_tell_which_prompt_wrote_a_review():
    rows = sheet(dict.fromkeys(TRIALS, []), [{"number": 7, "commit": "abc", "problems": ["p"]}])
    assert len(rows) == 4 and not any("old" in str(row) or "new" in str(row) for row in rows)


def test_the_marks_and_the_remarks_of_each_prompt_are_added():
    total = totals(TRIALS, judged(old_0_1=(1, 1, 0), old_0_2=(0, 1, 2), new_0_1=(1, 0, 0), new_0_2=(1, 0, 1)))
    assert total["old"] == {"found": 1, "others": 2, "false_alarms": 2, "bug": 1, "duplication": 2}
    assert total["new"] == {"found": 2, "others": 0, "false_alarms": 1, "bug": 3}
    assert "| new | 2 | 0 | 1 | 3 | 0 | 0 | 0 |" in table(total, 2)


def test_a_review_left_unjudged_stops_the_comparison():
    with pytest.raises(KeyError):
        totals(TRIALS, judged(old_0_1=(1, 0, 0)))


@pytest.mark.parametrize("new, better", [
    ((3, 2, 1), True), ((3, 1, 1), True), ((3, 0, 1), False), ((2, 5, 0), False), ((3, 2, 2), False),
])
def test_a_better_prompt_finds_more_without_losing_the_rest_or_crying_wolf(new, better):
    marks = ("found", "others", "false_alarms")
    assert is_better({"old": Counter(dict(zip(marks, (2, 2, 1)))), "new": Counter(dict(zip(marks, new)))}) is better


def test_a_prompt_that_no_longer_sees_duplication_is_refused():
    old = Counter(found=1, others=2, bug=1, duplication=2)
    assert not is_better({"old": old, "new": Counter(found=3, others=0, bug=3)})
    assert is_better({"old": old, "new": Counter(found=3, others=1, bug=3, duplication=1)})
