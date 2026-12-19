import os
import sys
import threading

from lucy_calibration.firmware_link import windows
import pytest

ERROR_PIPE_CONNECTED = 535

needs_windows = pytest.mark.skipif(sys.platform != "win32", reason="named pipes")


def test_channel_is_the_firmware_named_pipe():
    assert str(windows.channel_path("so_arm")) == r"\\.\pipe\lucy-so_arm"


@pytest.fixture
def pipe_server():
    import _winapi

    path = windows.channel_path(f"test-{os.getpid()}")
    handle = _winapi.CreateNamedPipe(
        str(path),
        _winapi.PIPE_ACCESS_DUPLEX,
        _winapi.PIPE_WAIT,
        1,
        4096,
        4096,
        0,
        _winapi.NULL,
    )

    def serve(reply):
        def run():
            try:
                _winapi.ConnectNamedPipe(handle, False)
            except OSError as e:
                if e.winerror != ERROR_PIPE_CONNECTED:
                    raise
            _winapi.ReadFile(handle, 4096)
            if reply is not None:
                _winapi.WriteFile(handle, reply)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    yield path, serve
    _winapi.CloseHandle(handle)


@needs_windows
def test_reply_comes_back_over_the_pipe(pipe_server):
    path, serve = pipe_server
    thread = serve(b'{"ok": true}\n')
    channel = windows.connect(path, timeout=2.0)
    channel.sendall(b"status\n")
    assert channel.readline() == '{"ok": true}\n'
    channel.close()
    thread.join(2.0)


@needs_windows
def test_silent_firmware_times_out(pipe_server):
    path, serve = pipe_server
    serve(None)
    channel = windows.connect(path, timeout=0.3)
    channel.sendall(b"status\n")
    with pytest.raises(TimeoutError):
        channel.readline()
    channel.close()


def test_absent_firmware_cannot_be_reached():
    with pytest.raises(OSError):
        windows.connect(windows.channel_path(f"absent-{os.getpid()}"), timeout=0.1)
