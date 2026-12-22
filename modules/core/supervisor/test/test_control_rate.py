import threading
from types import SimpleNamespace

from engine_setup import setup_node
from lucy_control_supervisor.control_rate import control_rate
import pytest
from std_srvs.srv import SetBool


@pytest.mark.parametrize(
    "bridge, fast, rate",
    [("host", False, 60), ("host", True, None), ("mcu_bridge", False, None)],
)
def test_only_the_host_firmware_is_slowed_down(monkeypatch, bridge, fast, rate):
    monkeypatch.setenv("LUCY_BRIDGE", bridge)
    assert control_rate(fast) == rate


def ask(h, fast):
    reply = {}
    call = threading.Thread(
        target=lambda: reply.update(
            r=h.node._on_fast(SetBool.Request(data=fast), SetBool.Response())
        ),
        daemon=True,
    )
    call.start()
    assert h.tick_until(lambda: not call.is_alive())
    return reply["r"]


def test_fast_restarts_the_control_once(make_node, tmp_path):
    h, _, _ = setup_node(make_node, tmp_path)
    assert h.restart()[0]
    runs = h.names().count("READY")
    assert ask(h, True).success and h.states[-1]["fast"]
    assert ask(h, True).success
    assert h.names().count("READY") == runs + 1


def test_fast_is_refused_while_a_client_controls_the_robot(make_node, tmp_path):
    h, _, _ = setup_node(make_node, tmp_path)
    assert h.restart()[0]
    h.node._on_active_client(SimpleNamespace(data="panel"))
    reply = ask(h, True)
    assert (reply.success, reply.message) == (False, "turn Control Robot off first")
    assert not h.states[-1]["fast"]
