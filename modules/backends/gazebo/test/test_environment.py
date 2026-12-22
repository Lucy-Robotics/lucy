from launch import LaunchContext
from launch.actions import SetEnvironmentVariable
from launch.utilities import perform_substitutions
from lucy_gazebo import environment as ge


def _context(**configs: str) -> LaunchContext:
    context = LaunchContext()
    context.launch_configurations.update(configs)
    return context


def _env(context: LaunchContext, actions) -> dict:
    return {
        perform_substitutions(context, a.name): perform_substitutions(context, a.value)
        for a in actions
        if isinstance(a, SetEnvironmentVariable)
    }


def test_headless_gets_a_writable_runtime_dir_and_a_local_gz_ip(monkeypatch):
    monkeypatch.delenv("LUCY_GPU_MODE", raising=False)
    monkeypatch.delenv("GZ_IP", raising=False)
    context = _context(headless="true")
    env = _env(context, ge.gpu_env_actions(context))
    assert env["XDG_RUNTIME_DIR"] == "/tmp/runtime-root"
    assert env["GZ_IP"] == "127.0.0.1"


def test_jetson_uses_the_nvidia_egl_vendor_and_keeps_a_set_gz_ip(monkeypatch):
    monkeypatch.setenv("LUCY_GPU_MODE", "Jetson")
    monkeypatch.setenv("GZ_IP", "10.0.0.2")
    context = _context(headless="false")
    env = _env(context, ge.gpu_env_actions(context))
    assert env["__GLX_VENDOR_LIBRARY_NAME"] == "nvidia"
    assert env["__EGL_VENDOR_LIBRARY_FILENAMES"].endswith("10_nvidia.json")
    assert "GZ_IP" not in env


def test_gui_session_keeps_the_user_runtime_dir(monkeypatch):
    monkeypatch.delenv("LUCY_GPU_MODE", raising=False)
    context = _context(headless="no")
    assert "XDG_RUNTIME_DIR" not in _env(context, ge.gpu_env_actions(context))


def test_plugin_path_joins_env_gz_ros2_control_and_mock_sensor(tmp_path, monkeypatch):
    (tmp_path / "robot" / "lib" / "mock_sensor").mkdir(parents=True)
    monkeypatch.setenv("GZ_SIM_SYSTEM_PLUGIN_PATH", "/env/plugins")
    monkeypatch.setattr(ge, "get_package_prefix", lambda pkg: str(tmp_path / pkg))
    assert ge.gz_plugin_path("robot").split(ge.os.pathsep) == [
        "/env/plugins",
        str(tmp_path / "gz_ros2_control" / "lib"),
        str(tmp_path / "robot" / "lib" / "mock_sensor"),
    ]


def test_plugin_path_falls_back_to_the_share_dir_then_to_nothing(tmp_path, monkeypatch):
    def prefix(pkg):
        if pkg == "gz_ros2_control":
            raise LookupError(pkg)
        return str(tmp_path / pkg)

    monkeypatch.delenv("GZ_SIM_SYSTEM_PLUGIN_PATH", raising=False)
    monkeypatch.setattr(ge, "get_package_prefix", prefix)
    monkeypatch.setattr(
        ge,
        "get_package_share_directory",
        lambda pkg: str(tmp_path / "share" / "gz_ros2_control"),
    )
    assert ge.gz_plugin_path("robot") == str(tmp_path / "share" / "lib")

    def no_share(pkg):
        raise LookupError(pkg)

    monkeypatch.setattr(ge, "get_package_share_directory", no_share)
    assert ge.gz_plugin_path("robot") == ""
