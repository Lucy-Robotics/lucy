from lucy_config_pipeline.core.pipeline import health


def _data() -> dict:
    return {
        "boards": {
            "rp2040_torso_head": {"buses": []},
            "mega": {"board_class": "mega"},
        }
    }


def test_only_servo2040_boards_that_were_flashed_get_a_health_check():
    assert health.boards_to_check(_data(), ["rp2040_torso_head", "mega"]) == [
        "rp2040_torso_head"
    ]
    assert health.boards_to_check(_data(), []) == []


def test_a_board_with_live_telemetry_is_healthy():
    asked: list[tuple[str, float]] = []
    feedback: list[dict] = []

    def alive(joint: str, timeout: float) -> bool:
        asked.append((joint, timeout))
        return True

    unhealthy = health.check_boards_alive(
        ["rp2040_torso_head"],
        wait_alive=alive,
        timeout_seconds=12,
        feedback=lambda **kw: feedback.append(kw),
    )
    assert unhealthy == []
    assert asked == [("rp2040_torso_head_sensors", 12)]
    assert feedback[-1]["detail"] == "rp2040_torso_head is alive and healthy"
    assert {item["phase"] for item in feedback} == {"health"}


def test_a_board_without_telemetry_is_reported_with_what_to_check():
    feedback: list[dict] = []
    unhealthy = health.check_boards_alive(
        ["rp2040_torso_head", "rp2040_left_arm"],
        wait_alive=lambda joint, _t: joint.startswith("rp2040_left_arm"),
        timeout_seconds=1,
        feedback=lambda **kw: feedback.append(kw),
    )
    assert unhealthy == ["rp2040_torso_head"]
    assert "power and USB cable" in feedback[1]["detail"]


def test_the_wait_comes_from_the_environment_with_a_default(monkeypatch):
    monkeypatch.delenv(health.HEALTH_WAIT_ENV, raising=False)
    assert health.health_wait_seconds() == health.DEFAULT_HEALTH_WAIT_SECONDS
    monkeypatch.setenv(health.HEALTH_WAIT_ENV, "7")
    assert health.health_wait_seconds() == 7
    monkeypatch.setenv(health.HEALTH_WAIT_ENV, "soon")
    assert health.health_wait_seconds() == health.DEFAULT_HEALTH_WAIT_SECONDS
