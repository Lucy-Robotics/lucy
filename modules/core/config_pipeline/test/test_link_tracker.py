from lucy_config_pipeline.core.link_tracker import LinkTracker


def test_nothing_is_decided_without_any_link_flag():
    assert LinkTracker().answering({}) is None


def test_no_board_answering_yet_blocks_control():
    assert LinkTracker().answering({"neck": True, "elbow": True}) is False


def test_a_board_that_never_connected_does_not_block_the_one_that_did():
    tracker = LinkTracker()
    assert tracker.answering({"neck": False, "elbow": True}) is True


def test_a_board_that_answered_then_dropped_blocks_control_again():
    tracker = LinkTracker()
    assert tracker.answering({"neck": False, "elbow": True}) is True
    assert tracker.answering({"neck": True, "elbow": True}) is False
    assert tracker.answering({"neck": False, "elbow": True}) is True


def test_a_board_plugged_in_later_is_tracked_from_its_first_answer():
    tracker = LinkTracker()
    tracker.answering({"neck": False, "elbow": True})
    assert tracker.answering({"neck": False, "elbow": False}) is True
    assert tracker.answering({"neck": False, "elbow": True}) is False
