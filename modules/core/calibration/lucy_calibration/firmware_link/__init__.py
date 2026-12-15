import sys

if sys.platform == "win32":
    from lucy_calibration.firmware_link.windows import channel_path, connect
else:
    from lucy_calibration.firmware_link.unix import channel_path, connect

__all__ = ["channel_path", "connect"]
