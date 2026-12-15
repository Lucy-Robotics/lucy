from lucy_config_pipeline.core.control_arbitration import ARM_NOT_ANSWERING
from lucy_config_pipeline.core.control_arbitration import blocked_reason
from lucy_config_pipeline.core.control_arbitration import decide_control
from lucy_config_pipeline.core.control_arbitration import NO_SERVO_POWER


def test_blocked_reason_names_the_link_before_the_power():
    assert blocked_reason(arm_answering=False, servo_powered=False) == ARM_NOT_ANSWERING
    assert blocked_reason(arm_answering=True, servo_powered=False) == NO_SERVO_POWER
    assert blocked_reason(arm_answering=True, servo_powered=True) == ""


def test_a_blocked_acquire_is_refused_with_its_reason():
    assert decide_control(
        client_id="cp_1",
        acquire=True,
        active_client="",
        lock_owner="",
        blocked=ARM_NOT_ANSWERING,
    ) == ("", ARM_NOT_ANSWERING, "")


def test_releasing_works_while_blocked():
    assert decide_control(
        client_id="cp_1",
        acquire=False,
        active_client="cp_1",
        lock_owner="",
        blocked=ARM_NOT_ANSWERING,
    ) == ("", "", "")
