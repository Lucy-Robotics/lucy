from __future__ import annotations

from lucy_config_generator.control_rate import is_fast
from lucy_config_pipeline.ros.fast_control_node import FastControlNode
import pytest
from std_msgs.msg import String
from std_srvs.srv import SetBool


class FakePipeline:
    def __init__(self):
        self.busy = False
        self.reply = (True, "restart complete")
        self.restarts = 0

    def try_begin(self):
        if self.busy:
            return False
        self.busy = True
        return True

    def finish(self):
        self.busy = False

    def restart_stack(self):
        assert self.busy
        self.restarts += 1
        return self.reply


@pytest.fixture
def pipeline():
    return FakePipeline()


@pytest.fixture
def fast_node(rclpy_init_shutdown, tmp_path, pipeline):
    node = FastControlNode(run_dir=tmp_path, pipeline=pipeline)
    yield node
    node.destroy_node()


def switch(node, fast):
    reply = node._on_set(SetBool.Request(data=fast), SetBool.Response())
    return reply.success, reply.message


def test_fast_restarts_the_stack_once(fast_node, pipeline, tmp_path):
    fast_node._on_active_client(String(data=""))
    assert switch(fast_node, True)[0]
    assert is_fast(tmp_path)
    assert switch(fast_node, True)[0]
    assert pipeline.restarts == 1
    assert not pipeline.busy


@pytest.mark.parametrize("client", [None, "lucy_api_1"])
def test_fast_is_refused_unless_nobody_is_known_in_control(
    fast_node, pipeline, tmp_path, client
):
    if client:
        fast_node._on_active_client(String(data=client))
    assert switch(fast_node, True) == (False, "turn Control Robot off first")
    assert not is_fast(tmp_path) and pipeline.restarts == 0


def test_fast_waits_for_a_running_configuration(fast_node, pipeline, tmp_path):
    fast_node._on_active_client(String(data=""))
    pipeline.busy = True
    assert switch(fast_node, True) == (False, "a configuration is being applied")
    assert pipeline.busy and not is_fast(tmp_path)


def test_a_failed_restart_keeps_the_previous_rate(fast_node, pipeline, tmp_path):
    fast_node._on_active_client(String(data=""))
    pipeline.reply = (False, "hardware.stack@arm failed")
    assert switch(fast_node, True) == pipeline.reply
    assert not is_fast(tmp_path) and not pipeline.busy
