import io
import json
import re
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

zstd = pytest.importorskip("compression.zstd")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prebuilt import extraction  # noqa: E402

PATHS = [{"path_type": "hardlink", "size_in_bytes": 5000}, {"path_type": "softlink", "size_in_bytes": 9_000_000},
         {"path_type": "hardlink", "size_in_bytes": 1}]


def archive(mode):
    content, listed = io.BytesIO(), json.dumps({"paths": PATHS}).encode()
    with tarfile.open(fileobj=content, mode=mode) as tar:
        entry = tarfile.TarInfo("info/paths.json")
        entry.size = len(listed)
        tar.addfile(entry, io.BytesIO(listed))
    return content.getvalue()


def conda():
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as package:
        package.writestr("pkg-demo-1.0-0.tar.zst", b"0" * 900_000)
        package.writestr("info-demo-1.0-0.tar.zst", zstd.compress(archive("w")))
    return content.getvalue()


@pytest.fixture
def downloaded(monkeypatch):
    packages, received = {"https://a/demo-1.0-0.conda": conda(), "https://a/demo-1.0-0.tar.bz2": archive("w:bz2")}, []

    def urlopen(request, timeout):
        asked = re.fullmatch(r"bytes=(\d+)-(\d+)", request.get_header("Range", ""))
        part = slice(int(asked[1]), int(asked[2]) + 1) if asked else slice(None)
        received.append(packages[request.full_url][part])
        return io.BytesIO(received[-1])

    monkeypatch.setattr(extraction.urllib.request, "urlopen", urlopen)
    return packages, received


@pytest.mark.parametrize("url", ["https://a/demo-1.0-0.conda", "https://a/demo-1.0-0.tar.bz2"])
def test_a_link_takes_no_room_and_each_file_whole_blocks(downloaded, url):
    assert extraction.extracted(url, len(downloaded[0][url])) == 8192 + 4096


def test_only_the_description_of_a_package_is_downloaded(downloaded):
    packages, received = downloaded
    url = "https://a/demo-1.0-0.conda"
    extraction.extracted(url, len(packages[url]))
    assert sum(map(len, received)) < len(packages[url]) / 2
