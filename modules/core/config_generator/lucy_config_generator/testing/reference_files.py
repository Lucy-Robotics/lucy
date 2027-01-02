# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import difflib
import os
from pathlib import Path
import re
from typing import Any
from typing import Mapping
import xml.etree.ElementTree as ET

from lucy_config_generator.publish import SOURCE_FILE
import yaml

UPDATE_ENV = "LUCY_UPDATE_REFERENCES"


class _NoAliasDumper(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:
        return True


def _path_patterns(tokens: Mapping[Path, str]) -> list[tuple[re.Pattern[str], str]]:
    spellings = {
        spelling: token
        for folder, token in tokens.items()
        for path in (Path(folder), Path(folder).resolve())
        for spelling in (str(path), path.as_posix())
    }
    return [
        (re.compile(re.escape(spelling) + r"(?![\w.-])"), spellings[spelling])
        for spelling in sorted(spellings, key=len, reverse=True)
    ]


def _neutralised(value: Any, patterns: list[tuple[re.Pattern[str], str]]) -> Any:
    if isinstance(value, str):
        for pattern, token in patterns:
            value = pattern.sub(lambda _match: token, value)
        return value
    if isinstance(value, dict):
        return {
            _neutralised(key, patterns): _neutralised(item, patterns)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_neutralised(item, patterns) for item in value]
    return value


def _canonical(element: ET.Element) -> str:
    text = ET.tostring(element, encoding="unicode")
    return ET.canonicalize(text, strip_text=True).replace("\n", "&#10;")


def _attributes(element: ET.Element, *skipped: str) -> str:
    return "".join(
        f" {key}={value}" for key, value in element.attrib.items() if key not in skipped
    )


def _param(element: ET.Element) -> str:
    value = (element.text or "").strip()
    return f"{element.get('name')}{_attributes(element, 'name')}={value}"


def _interface(element: ET.Element) -> str:
    children = [
        _param(child) if child.tag == "param" else _canonical(child)
        for child in element
    ]
    body = "{" + ", ".join(children) + "}" if children else ""
    return f"{element.get('name')}{_attributes(element, 'name')}{body}"


def _control_joint(joint: ET.Element) -> str:
    params, commands, states, others = [], [], [], []
    for child in joint:
        if child.tag == "param":
            params.append(_param(child))
        elif child.tag == "command_interface":
            commands.append(_interface(child))
        elif child.tag == "state_interface":
            states.append(_interface(child))
        else:
            others.append(_canonical(child))
    line = (
        f"  joint {joint.get('name')}{_attributes(joint, 'name')}"
        f" params[{', '.join(params)}]"
        f" command[{', '.join(commands)}]"
        f" state[{', '.join(states)}]"
    )
    return " ".join([line, *others])


def _hardware(hardware: ET.Element) -> list[str]:
    lines = [f"  hardware{_attributes(hardware)}"]
    for child in hardware:
        if child.tag == "plugin":
            lines.append(f"    plugin{_attributes(child)} {(child.text or '').strip()}")
        elif child.tag == "param":
            lines.append(f"    param {_param(child)}")
        else:
            lines.append(f"    {_canonical(child)}")
    return lines


def _ros2_control(block: ET.Element) -> list[str]:
    lines = [f"ros2_control{_attributes(block)}"]
    for child in block:
        if child.tag == "hardware":
            lines.extend(_hardware(child))
        elif child.tag == "joint":
            lines.append(_control_joint(child))
        else:
            lines.append(f"  {_canonical(child)}")
    return lines


def _movable_joint(joint: ET.Element) -> str:
    line = f"  {joint.get('name')} {joint.get('type')}"
    for tag in ("limit", "mimic"):
        for element in joint.findall(tag):
            line += f" {tag}[{_attributes(element).strip()}]"
    return line


def _urdf_lines(urdf: Path) -> list[str]:
    robot = ET.parse(urdf).getroot()
    lines = [f"robot{_attributes(robot)}"]
    for block in robot.findall("ros2_control"):
        lines.extend(_ros2_control(block))
    lines.extend(_canonical(element) for element in robot.findall("gazebo"))
    lines.append("movable joints")
    lines.extend(
        _movable_joint(joint)
        for joint in robot.findall("joint")
        if joint.get("type") != "fixed"
    )
    return lines


def run_folder_summary(run_dir: Path, tokens: Mapping[Path, str]) -> str:
    patterns = _path_patterns(tokens)
    urdf = "\n".join(_urdf_lines(run_dir / "robot.urdf"))
    sections = [f"== robot.urdf\n{_neutralised(urdf, patterns)}\n"]
    for path in sorted(run_dir.glob("*.yaml")):
        if path.name == SOURCE_FILE:
            sections.append(f"== {path.name}\n")
            continue
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        dumped = yaml.dump(
            _neutralised(data, patterns),
            Dumper=_NoAliasDumper,
            sort_keys=False,
            default_flow_style=False,
            allow_unicode=True,
            width=10**9,
        )
        sections.append(f"== {path.name}\n{dumped}")
    return "".join(sections)


def robots_of(repository: Path) -> list[Path]:
    manifests = repository.glob("modules/robots/*/package.xml")
    return sorted(manifest.parent for manifest in manifests)


def check_every_robot_has_a_reference(
    references: Path, repository: Path, backend: str
) -> None:
    robots = robots_of(repository)
    assert robots
    expected = {f"{robot.name}.{backend}.txt" for robot in robots}
    assert {path.name for path in references.iterdir()} == expected


def check_reference(summary: str, reference: Path) -> None:
    hint = f"run the tests with {UPDATE_ENV}=1 to rewrite the references"
    if os.environ.get(UPDATE_ENV) == "1":
        reference.parent.mkdir(parents=True, exist_ok=True)
        reference.write_text(summary, encoding="utf-8", newline="\n")
        return
    if not reference.is_file():
        raise AssertionError(f"missing reference {reference.as_posix()}: {hint}")
    expected = reference.read_text(encoding="utf-8")
    if summary == expected:
        return
    diff = difflib.unified_diff(
        expected.splitlines(keepends=True),
        summary.splitlines(keepends=True),
        fromfile=f"reference/{reference.name}",
        tofile="generated",
    )
    raise AssertionError(
        f"generated files differ from {reference.as_posix()}; "
        f"if this is intended, {hint}\n{''.join(diff)}"
    )
