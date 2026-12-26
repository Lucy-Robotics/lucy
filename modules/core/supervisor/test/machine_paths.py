from lucy_control_supervisor.stack_plan import plan_for
from lucy_control_supervisor.stack_plan import terminal_for
from lucy_control_supervisor.state_machine import Event
from lucy_control_supervisor.state_machine import State
from lucy_control_supervisor.state_machine import StateMachine

S = State
E = Event


def flags(mock=False, uncalibrated=False):
    return {
        "use_mock_hardware": mock,
        "uncalibrated": uncalibrated,
    }


MOCK = flags(mock=True)
REAL = flags()
UNCAL = flags(uncalibrated=True)

PATHS = {
    "real": (
        REAL,
        [S.STARTING_RSP, S.STARTING_CM, S.STARTING_BRIDGES, S.SPAWNING],
        S.READY,
    ),
    "mock": (MOCK, [S.STARTING_RSP, S.STARTING_CM, S.SPAWNING], S.READY),
    "uncal": (UNCAL, [S.STARTING_RSP], S.AWAITING_CALIBRATION),
}


def preparing(kind="real"):
    flags, plan, terminal = PATHS[kind]
    m = StateMachine()
    assert m.dispatch(E.RESTART)
    assert m.dispatch(E.ALL_STOPPED)
    assert m.set_plan(plan_for(**flags), terminal_for(**flags))
    return m


def in_step(kind, step):
    m = preparing(kind)
    while m.state is not step:
        assert m.dispatch(E.STEP_DONE)
    return m
