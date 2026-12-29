"""`lucy add` leaves a request that makes Lucy start on the robot or backend it just installed."""

from types import SimpleNamespace

from launcher.added_modules import request_switch, switch_to_added, take_switch_request


def pkg(id, selected=False, robot=None, backend_module=None, backend=False):
    return SimpleNamespace(id=id, selected=selected, requires_pkg=robot, requires_module=backend_module,
                           choice="backend" if backend or backend_module else None)


def state_of(*packages):
    return SimpleNamespace(packages=list(packages),
                           _robot_packages=lambda: [p for p in packages if p.requires_pkg])


def test_the_first_added_robot_and_backend_replace_the_saved_ones():
    so101, marty, robocar = pkg("so101", True, "so_arm101_urdf"), pkg("marty", robot="marty_urdf"), pkg("car", robot="robocar_urdf")
    emulator, gazebo, mujoco = pkg("emulator", True, backend=True), pkg("gazebo", backend_module="gazebo"), pkg("mujoco", backend_module="mujoco")
    state = state_of(so101, marty, robocar, emulator, gazebo, mujoco)
    switch_to_added(state, ["teleop_hand", "robocar_urdf", "mujoco", "marty_urdf", "gazebo"])
    assert [p.id for p in state.packages if p.selected] == ["car", "mujoco"]


def test_an_addon_keeps_the_saved_robot_and_backend():
    so101, emulator = pkg("so101", True, "so_arm101_urdf"), pkg("emulator", True, backend=True)
    state = state_of(so101, pkg("gazebo", backend_module="gazebo"), emulator)
    switch_to_added(state, ["teleop_hand"])
    assert [p.id for p in state.packages if p.selected] == ["so101", "emulator"]


def test_the_request_is_read_once(tmp_path):
    path = tmp_path / ".lucy" / "switch_to.json"
    request_switch(["marty_urdf", "gazebo"], path)
    assert take_switch_request(path) == ["marty_urdf", "gazebo"]
    assert take_switch_request(path) == []
    path.write_text("not json")
    assert take_switch_request(path) == []
