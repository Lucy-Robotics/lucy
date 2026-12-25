import pytest

from launcher.choices import settle_selection


@pytest.fixture
def state(two_backends):
    return two_backends


def _on(state):
    return {p.id for p in state.packages if p.selected}


def _launch_args(state):
    return " ".join(
        p.command
        for p in state.packages
        if p.type == "modifier" and p.selected and not p.requires_pkg and p.command
    )


def test_ticking_core_ticks_emulator(state):
    state.toggle("core")
    assert "emulator" in _on(state)
    assert not _on(state) & {"physics"}


def test_ticking_a_backend_replaces_the_emulator(state):
    state.toggle("core")
    state.toggle("physics")
    assert "physics" in _on(state)
    assert "emulator" not in _on(state)


def test_unticking_the_running_backend_stops_core(state):
    state.toggle("emulator")
    assert "core" in _on(state)
    assert state.toggle("emulator") is None
    assert "core" not in _on(state)


def test_ticking_a_backend_starts_core(state):
    state.toggle("physics")
    assert {"core", "physics"} <= _on(state)
    assert "emulator" not in _on(state)


def test_unticking_a_backend_stops_core_and_its_option(state):
    from launcher.choices import is_active

    state.toggle("physics")
    state.toggle("physics_option")
    assert state.toggle("physics") is None
    assert "core" not in _on(state)
    assert not is_active(state, state.get_by_id("physics_option"))


def test_ticking_it_again_restarts_core_on_the_same_backend(state):
    state.toggle("physics")
    state.toggle("physics")
    state.toggle("physics")
    assert {"core", "physics"} <= _on(state)


def test_switching_to_the_emulator_unticks_its_option(state):
    state.toggle("core")
    state.toggle("physics")
    state.toggle("physics_option")
    assert "physics_option" in _on(state)
    state.toggle("emulator")
    assert not _on(state) & {"physics", "physics_option"}


def _core_off_with_physics(state):
    state.toggle("core")
    state.toggle("physics")
    state.toggle("rviz")
    state.toggle("lucy_cli")
    state.toggle("core")


def test_unticking_core_keeps_backend_and_rviz_ticked(state):
    _core_off_with_physics(state)
    assert "core" not in _on(state)
    assert {"physics", "rviz"} <= _on(state)


def test_unticking_core_keeps_the_ticked_robot(state):
    state.toggle("core")
    state.toggle("robot_so_arm101")
    state.toggle("core")
    assert "robot_so_arm101" in _on(state)
    assert "robot_inmoov" not in _on(state)


def test_unticking_core_still_unticks_interfaces_and_tools_that_need_it(state):
    state.toggle("core")
    state.toggle("lucy_cli")
    state.toggle("rqt")
    state.toggle("core")
    assert not _on(state) & {"lucy_cli", "rqt"}


def test_reticking_core_restores_the_previous_backend(state):
    _core_off_with_physics(state)
    state.toggle("core")
    assert {"core", "physics", "rviz"} <= _on(state)
    assert "emulator" not in _on(state)


def test_settle_still_drops_an_option_without_its_backend_while_core_is_off(state):
    state.toggle("core")
    state.toggle("core")
    state.get_by_id("physics_option").selected = True
    settle_selection(state)
    assert "physics_option" not in _on(state)


def test_default_launch_arguments(state):
    state.toggle("core")
    assert _launch_args(state) == "backend:=emulator"


def test_physics_option_launch_arguments(state):
    state.toggle("core")
    state.toggle("physics")
    state.toggle("physics_option")
    assert _launch_args(state) == "backend:=physics physics_option:=true"


def test_enabling_the_emulator_unticks_its_option_without_settling(state):
    for pkg_id in ("core", "physics", "physics_option"):
        state.get_by_id(pkg_id).selected = True
    state._enable(state.get_by_id("emulator"))
    assert not state.get_by_id("physics_option").selected
