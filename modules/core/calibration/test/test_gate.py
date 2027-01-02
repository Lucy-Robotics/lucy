from lucy_calibration.firmware_client import FirmwareUnreachable
from lucy_calibration.gate import ControlGate
from lucy_calibration.gate import gate_due
from lucy_calibration.identity import Identity
from lucy_calibration.session import IDLE


class FakeBackend:
    def __init__(self, unreachable: bool = False) -> None:
        self.unreachable = unreachable
        self.link = "ambiguous"
        self.plugged = ["FT1234", "LEADER"]
        self.selected: list[str] = []

    def status(self) -> dict:
        if self.unreachable:
            raise FirmwareUnreachable("offline")
        return {"link": self.link, "adapters": [{"serial": s} for s in self.plugged]}

    def select(self, serial: str) -> None:
        if self.unreachable:
            raise FirmwareUnreachable("offline")
        self.selected.append(serial)
        self.link = "open"


class FakeLock:
    def __init__(self, releases: bool = True) -> None:
        self.releases = releases
        self.acquired = 0
        self.released = 0

    def acquire(self) -> bool:
        self.acquired += 1
        return True

    def release(self) -> bool:
        self.released += 1
        return self.releases


class FakeStore:
    def __init__(
        self, selected: str = "", bound: tuple[str, ...] = (), leader: str = ""
    ) -> None:
        self._selected = selected
        self._bound = list(bound)
        self._leader = leader

    def leader_adapter(self) -> str:
        return self._leader

    def selected_adapter(self) -> str:
        return self._selected

    def bound_adapters(self) -> list[str]:
        return self._bound


def make_gate(*, backend=None, lock=None, store=None, control_allowed=True):
    return ControlGate(
        backend=backend or FakeBackend(),
        lock=lock or FakeLock(),
        store=store or FakeStore(),
        identity_fn=lambda: Identity(state="ok", control_allowed=control_allowed),
    )


def test_restore_selection_sends_the_stored_adapter_once_the_bus_is_open():
    backend = FakeBackend()
    gate = make_gate(backend=backend, store=FakeStore(selected="FT1234"))

    gate.restore_selection()
    gate.restore_selection()

    assert backend.selected == ["FT1234"]


def test_restore_selection_sends_it_again_to_a_restarted_firmware():
    backend = FakeBackend()
    gate = make_gate(backend=backend, store=FakeStore(selected="FT1234"))

    gate.restore_selection()
    backend.link = "ambiguous"
    gate.restore_selection()

    assert backend.selected == ["FT1234", "FT1234"]


def test_restore_selection_skips_a_stored_adapter_that_is_unplugged():
    backend = FakeBackend()
    backend.plugged = ["OTHER", "LEADER"]
    gate = make_gate(backend=backend, store=FakeStore(selected="FT1234"))

    gate.restore_selection()

    assert backend.selected == []


def test_restore_selection_with_no_stored_adapter_does_nothing():
    backend = FakeBackend()
    gate = make_gate(backend=backend, store=FakeStore(selected=""))

    gate.restore_selection()

    assert backend.selected == []


def test_restore_selection_retries_after_firmware_unreachable():
    backend = FakeBackend(unreachable=True)
    gate = make_gate(backend=backend, store=FakeStore(selected="FT1234"))

    gate.restore_selection()
    backend.unreachable = False
    gate.restore_selection()

    assert backend.selected == ["FT1234"]


def test_restore_selection_picks_the_only_calibrated_adapter_next_to_a_leader():
    backend = FakeBackend()
    gate = make_gate(backend=backend, store=FakeStore(bound=("FT1234",)))

    gate.restore_selection()

    assert backend.selected == ["FT1234"]


def test_restore_selection_does_not_guess_between_two_calibrated_adapters():
    backend = FakeBackend()
    gate = make_gate(backend=backend, store=FakeStore(bound=("FT1234", "LEADER")))

    gate.restore_selection()

    assert backend.selected == []


def test_restore_selection_never_opens_the_leader_on_its_own():
    backend = FakeBackend()
    store = FakeStore(bound=("FT1234", "LEADER"), leader="LEADER")
    gate = make_gate(backend=backend, store=store)

    gate.restore_selection()

    assert backend.selected == ["FT1234"]


def test_a_missing_chosen_arm_gives_way_to_the_only_other_plugged_arm():
    backend = FakeBackend()
    backend.link = "selected_missing"
    backend.plugged = ["NEW"]
    store = FakeStore(selected="GONE")
    gate = make_gate(backend=backend, store=store)

    gate.restore_selection()

    assert backend.selected == ["NEW"]
    assert store.selected_adapter() == "GONE"


def test_a_missing_chosen_arm_never_gives_way_to_the_leader_or_mid_session():
    backend = FakeBackend()
    backend.link = "selected_missing"
    backend.plugged = ["LEADER"]
    make_gate(
        backend=backend, store=FakeStore(selected="GONE", leader="LEADER")
    ).restore_selection()
    backend.plugged = ["NEW"]
    make_gate(backend=backend, store=FakeStore(selected="GONE")).restore_selection(
        "joints"
    )

    assert backend.selected == []


def test_restore_selection_prefers_the_chosen_adapter_over_the_calibrated_one():
    backend = FakeBackend()
    gate = make_gate(
        backend=backend, store=FakeStore(selected="LEADER", bound=("FT1234",))
    )

    gate.restore_selection()

    assert backend.selected == ["LEADER"]


def test_update_does_nothing_outside_idle():
    lock = FakeLock()
    gate = make_gate(lock=lock, control_allowed=False)

    gate.update("joints")

    assert lock.acquired == 0
    assert lock.released == 0


def test_update_releases_the_lock_when_control_is_allowed():
    lock = FakeLock()
    gate = make_gate(lock=lock, control_allowed=True)

    gate.update(IDLE)

    assert lock.released == 1
    assert lock.acquired == 0


def test_control_is_not_allowed_while_the_lock_could_not_be_released():
    lock = FakeLock(releases=False)
    gate = make_gate(lock=lock, control_allowed=True)

    assert not gate.update(IDLE).control_allowed

    lock.releases = True
    assert gate.update(IDLE).control_allowed


def test_update_acquires_the_lock_when_control_is_not_allowed():
    lock = FakeLock()
    gate = make_gate(lock=lock, control_allowed=False)

    gate.update(IDLE)

    assert lock.acquired == 1
    assert lock.released == 0


def test_gate_checks_every_second_while_the_arm_is_blocked():
    assert [p for p in range(1, 61) if gate_due(p, control_allowed=False)] == [
        1,
        11,
        21,
        31,
        41,
        51,
    ]


def test_gate_checks_every_five_seconds_while_the_arm_may_be_driven():
    assert [p for p in range(1, 61) if gate_due(p, control_allowed=True)] == [1, 51]
