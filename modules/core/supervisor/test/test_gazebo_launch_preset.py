from lucy_control_supervisor import gazebo_launch as gl


def test_only_simulated_cameras_with_both_topics_get_a_compressor():
    cameras = [
        {"topic": " /head/image ", "compressed_topic": "/head/jpeg", "link": "head"},
        {
            "topic": "/world/image",
            "compressed_topic": "/world/jpeg",
            "external": True,
            "sim_gz_topic": "/gz/world",
        },
        {"topic": "/ext/image", "compressed_topic": "/ext/jpeg", "external": True},
        {"topic": "/nolink/image", "compressed_topic": "/nolink/jpeg"},
        {"topic": "/raw/only", "link": "x"},
        {"topic": " ", "compressed_topic": "/blank", "link": "x"},
        "not a camera",
    ]
    assert gl._sim_camera_topics({"cameras": cameras}) == [
        ("/head/image", "/head/jpeg"),
        ("/world/image", "/world/jpeg"),
    ]
    assert gl._sim_camera_topics({"cameras": "none"}) == []


def test_active_config_reads_the_config_dir_and_counts_broken_yaml_as_empty(
    tmp_path, monkeypatch
):
    hardware = tmp_path / "hardware"
    hardware.mkdir()
    monkeypatch.setattr(gl, "_hardware_dir", lambda package: hardware)
    share = str(tmp_path / "share")
    (hardware / "active.yaml").write_text("cameras: []\n", encoding="utf-8")
    assert gl._active_config("robot", share) == {"cameras": []}
    (hardware / "active.yaml").write_text("a: [\n", encoding="utf-8")
    assert gl._active_config("robot", share) == {}
    (hardware / "active.yaml").write_text("- 1\n", encoding="utf-8")
    assert gl._active_config("robot", share) == {}


def test_plugin_path_joins_env_gz_ros2_control_and_mock_sensor(tmp_path, monkeypatch):
    (tmp_path / "robot" / "lib" / "mock_sensor").mkdir(parents=True)
    monkeypatch.setenv("GZ_SIM_SYSTEM_PLUGIN_PATH", "/env/plugins")
    monkeypatch.setattr(gl, "get_package_prefix", lambda pkg: str(tmp_path / pkg))
    assert gl._gz_plugin_path("robot").split(gl.os.pathsep) == [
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
    monkeypatch.setattr(gl, "get_package_prefix", prefix)
    monkeypatch.setattr(
        gl, "get_package_share_directory", lambda pkg: "/opt/ros/share/gz_ros2_control"
    )
    assert gl._gz_plugin_path("robot") == "/opt/ros/share/lib"

    def no_share(pkg):
        raise LookupError(pkg)

    monkeypatch.setattr(gl, "get_package_share_directory", no_share)
    assert gl._gz_plugin_path("robot") == ""
