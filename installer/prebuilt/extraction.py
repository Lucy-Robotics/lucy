from __future__ import annotations

import io
import json
import sys
import tarfile
import urllib.request
import zipfile
from compression import zstd
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "installer"))
from host.disk_space import EXTRACTED_PER_DOWNLOADED_BYTE, locked_packages  # noqa: E402
from module_sizes import EXTRACTION_RATIOS, conda_name, on_disk  # noqa: E402

PLATFORMS = ("linux-64", "linux-aarch64", "osx-64", "osx-arm64", "win-64")
IGNORED_ERROR_BYTES = 1_000_000
CLIENT = {"User-Agent": "package-sizes"}


def download(url: str, **headers: str) -> bytes:
    request = urllib.request.Request(url, headers={**CLIENT, **headers})
    for is_last in (False, False, True):
        try:
            with urllib.request.urlopen(request, timeout=300) as reply:
                return reply.read()
        except OSError:
            if is_last:
                raise


class RemoteFile(io.RawIOBase):
    def __init__(self, url: str, size: int):
        self.url, self.size, self.position = url, size, 0

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        self.position = offset + {io.SEEK_SET: 0, io.SEEK_CUR: self.position, io.SEEK_END: self.size}[whence]
        return self.position

    def readinto(self, buffer) -> int:
        end = min(self.size, self.position + len(buffer))
        if self.position >= end:
            return 0
        content = download(self.url, Range=f"bytes={self.position}-{end - 1}")
        buffer[:len(content)] = content
        self.position += len(content)
        return len(content)


def information(url: str, size: int) -> tarfile.TarFile:
    if not url.endswith(".conda"):
        return tarfile.open(fileobj=io.BytesIO(download(url)))
    with zipfile.ZipFile(io.BufferedReader(RemoteFile(url, size), 65536)) as package:
        name = next(name for name in package.namelist() if name.startswith("info-"))
        return tarfile.open(fileobj=io.BytesIO(zstd.decompress(package.read(name))))


def extracted(url: str, size: int) -> int:
    with information(url, size) as archive:
        paths = json.load(archive.extractfile("info/paths.json"))["paths"]
    return sum(on_disk(path.get("size_in_bytes", 0)) for path in paths if path["path_type"] != "softlink")


def unusual_ratios(lock: str, platform: str) -> dict[str, float]:
    sizes = {url: size for url, (size, _) in sorted(locked_packages(lock, platform, "full").items()) if size}
    with ThreadPoolExecutor(32) as pool:
        measured = zip(sizes.items(), pool.map(extracted, sizes, sizes.values()))
        return {conda_name(url): round(disk / size, 1) for (url, size), disk in measured
                if abs(disk - size * EXTRACTED_PER_DOWNLOADED_BYTE) > IGNORED_ERROR_BYTES}


def main() -> None:
    lock = (ROOT / "pixi.lock").read_text(encoding="utf-8")
    lines = [f'"{platform}": {json.dumps(unusual_ratios(lock, platform))}' for platform in PLATFORMS]
    EXTRACTION_RATIOS.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
