import threading
import time

from launcher.background_apply import BackgroundApply


def test_request_returns_while_a_slow_apply_runs():
    release = threading.Event()
    applier = BackgroundApply(lambda state: release.wait(5))
    started = time.monotonic()
    applier.request("state")
    assert time.monotonic() - started < 0.5
    assert applier.busy
    release.set()
    applier.wait()
    assert not applier.busy


def test_requests_during_an_apply_run_once_more_with_the_latest_state():
    release = threading.Event()
    started = threading.Event()
    seen = []

    def apply(state):
        seen.append(state["robot"])
        started.set()
        release.wait(5)

    applier = BackgroundApply(apply)
    state = {"robot": "so101"}
    applier.request(state)
    started.wait(5)
    state["robot"] = "inmoov"
    applier.request(state)
    applier.request(state)
    release.set()
    applier.wait()
    assert seen == ["so101", "inmoov"]


def test_a_failed_apply_frees_the_worker():
    def apply(state):
        raise RuntimeError("tmux gone")

    applier = BackgroundApply(apply)
    applier.request("state")
    applier.wait()
    assert not applier.busy and applier.error == "tmux gone"
