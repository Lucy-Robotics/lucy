import json
import re
import sys
from html import escape
from pathlib import Path

from prune import PREFIX, UBUNTU_PACKAGES_KEPT, conda_packages, kept_conda_packages

BUILT_IN_THE_APP = {
    "PRoot": ("GPL-2.0-or-later", "https://github.com/termux/proot", "GPL-2"),
    "talloc": ("LGPL-3.0-or-later", "https://talloc.samba.org", "LGPL-3"),
    "libusb": ("LGPL-2.1-or-later", "https://github.com/libusb/libusb", "LGPL-2.1"),
    "XZ for Java": ("0BSD", "https://github.com/tukaani-project/xz-java", None),
}
STYLE = "body{font:16px/1.5 sans-serif;margin:1rem;color:#ddd;background:#111}a{color:#8cf}li{margin:.4rem 0}"


class Pages:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.sections: list[str] = []
        self.shipped_by_the_panel = sorted(path.name for path in folder.glob("*.txt"))

    def text(self, name: str, content: str) -> str:
        (self.folder / f"{name}.txt").write_text(content)
        return f'<a href="{escape(name)}.txt">text</a>'

    def section(self, title: str, lines: list[str]) -> None:
        self.sections.append(f"<h2>{title}</h2><ul>{''.join(f'<li>{line}</li>' for line in lines)}</ul>")

    def write(self) -> None:
        head = f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Licenses</title><style>{STYLE}</style>'
        (self.folder / "index.html").write_text(f'{head}<a href="/">Back to Lucy</a><h1>Open source licenses</h1>{"".join(self.sections)}</html>')


def read_all(folder: Path) -> str:
    files = sorted(path for path in folder.rglob("*") if path.is_file())
    return "\n\n".join(f"{path.relative_to(folder)}\n\n{path.read_text(errors='replace')}" for path in files)


def conda_lines(pages: Pages, prefix: Path, unpacked: Path) -> list[str]:
    packages = conda_packages(prefix)
    infos = {path.parents[1].name: path.parent for path in unpacked.rglob("info/about.json")}
    lines = []
    for name in sorted(kept_conda_packages(packages)):
        meta = packages[name]
        info = infos[re.sub(r"\.(conda|tar\.bz2)$", "", meta["fn"])]
        about = json.loads((info / "about.json").read_text())
        home = about.get("home") or about.get("dev_url") or ""
        home = home[0] if isinstance(home, list) else home
        title = f'<a href="{escape(home)}">{escape(name)}</a>' if home else escape(name)
        text = f", {pages.text(name, read_all(info / 'licenses'))}" if (info / "licenses").is_dir() else ""
        lines.append(f"{title} {escape(meta['version'])}: {escape(meta.get('license') or 'see its page')}{text}")
    return lines


def main(root: Path, unpacked: Path, panel_licenses: Path, lucy_license: Path) -> None:
    prefix = root / PREFIX
    common = root / "usr/share/common-licenses"
    pages = Pages(prefix / "share/lucy/panel/licenses")
    source = '<a href="https://github.com/Lucy-Robotics/lucy">source</a>'
    pages.section("Lucy", [f"GPL-3.0, {pages.text('GPL-3', lucy_license.read_text())}, {source}"])
    pages.section("Android app", [
        f'<a href="{home}">{name}</a>: {license}' + (f", {pages.text(text, (common / text).read_text())}" if text else "")
        for name, (license, home, text) in BUILT_IN_THE_APP.items()])
    pages.section("Control Panel", [f"Libraries: {pages.text('control-panel', panel_licenses.read_text())}", *(
        f'Font: <a href="{file}">{file.removesuffix(".txt")}</a>' for file in pages.shipped_by_the_panel)])
    pages.section("Robot software", conda_lines(pages, prefix, unpacked))
    pages.section("Ubuntu", ['<a href="https://packages.ubuntu.com/source/noble/">source of these packages</a>', *(
        f"{name}: {pages.text(f'ubuntu-{name}', copyright.read_text(errors='replace'))}"
        for name in sorted(UBUNTU_PACKAGES_KEPT) if (copyright := root / "usr/share/doc" / name / "copyright").is_file())])
    pages.write()


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
