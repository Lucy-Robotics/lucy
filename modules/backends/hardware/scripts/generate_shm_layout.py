"""Write the shared memory constants of C++, Rust and Python from common/shm_layout.toml.

python generate_shm_layout.py           write the generated files
python generate_shm_layout.py --check   fail when one of them is stale
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tomllib
import zlib

BACKENDS = Path(__file__).resolve().parents[2]
SOURCE = BACKENDS / "hardware/common/shm_layout.toml"
COMMAND = "python modules/backends/hardware/scripts/generate_shm_layout.py"
SIZES = {"u32": 4, "u64": 8, "f32": 4}
CPP_TYPES = {"f32": "float"}
CPP_LICENSE = """\
// Copyright 2026 Lucy Robotics Team
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""
NUMPY_TYPES = {"u32": "uint32", "u64": "uint64", "f32": "float32"}


def layout_version(layout: dict) -> int:
    content = {
        "header": {
            name: [field["type"], field["offset"]]
            for name, field in layout["header"].items()
        },
        "payload_offset": layout["payload_offset"],
        "element": layout["element"],
        "columns": layout["columns"],
    }
    return zlib.crc32(json.dumps(content, sort_keys=True).encode()) or 1


def check_layout(layout: dict) -> None:
    end = 0
    fields = sorted(layout["header"].items(), key=lambda item: item[1]["offset"])
    for name, field in [
        *fields,
        ("payload", {"type": layout["element"], "offset": layout["payload_offset"]}),
    ]:
        offset, size = field["offset"], SIZES[field["type"]]
        if offset % size:
            raise ValueError(f"{name} is not aligned: offset {offset}, size {size}")
        if offset < end:
            raise ValueError(f"{name} overlaps the field before it: offset {offset}")
        end = offset + size
    if "layout_version" not in layout["header"]:
        raise ValueError("the header has no layout_version")
    if len(set(layout["columns"])) != len(layout["columns"]):
        raise ValueError("two columns have the same name")


def camel(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_"))


def cpp(layout: dict) -> str:
    offsets = [
        f"constexpr std::size_t k{camel(name)}Offset = {field['offset']};"
        for name, field in layout["header"].items()
    ]
    columns = [f"  k{camel(name)}," for name in layout["columns"]]
    return "\n".join(
        [
            CPP_LICENSE,
            f"// GENERATED from common/shm_layout.toml, DO NOT EDIT. Run: {COMMAND}",
            "",
            "#ifndef LUCY_ROS2_CONTROL_HARDWARE__SHM_LAYOUT_HPP_",
            "#define LUCY_ROS2_CONTROL_HARDWARE__SHM_LAYOUT_HPP_",
            "",
            "#include <cstddef>",
            "#include <cstdint>",
            "",
            "namespace shm_layout",
            "{",
            f"using Element = {CPP_TYPES[layout['element']]};",
            "",
            f"constexpr std::uint32_t kLayoutVersion = {layout_version(layout):#010x};",
            *offsets,
            f"constexpr std::size_t kPayloadOffset = {layout['payload_offset']};",
            "",
            "enum Column : std::size_t",
            "{",
            *columns,
            "  kColumns",
            "};",
            "}  // namespace shm_layout",
            "",
            "#endif  // LUCY_ROS2_CONTROL_HARDWARE__SHM_LAYOUT_HPP_",
            "",
        ]
    )


def rust(layout: dict) -> str:
    offsets = [
        f"pub const {name.upper()}_OFFSET: usize = {field['offset']};"
        for name, field in layout["header"].items()
    ]
    columns = [
        f"    pub const {name.upper()}: usize = {index};"
        for index, name in enumerate(layout["columns"])
    ]
    return "\n".join(
        [
            f"// GENERATED from common/shm_layout.toml, DO NOT EDIT. Run: {COMMAND}",
            "",
            f"pub type Element = {layout['element']};",
            "",
            f"pub const LAYOUT_VERSION: u32 = {layout_version(layout):#010x};",
            *offsets,
            f"pub const PAYLOAD_OFFSET: usize = {layout['payload_offset']};",
            f"pub const COLUMNS: usize = {len(layout['columns'])};",
            "",
            "pub mod column {",
            *columns,
            "}",
            "",
        ]
    )


def python(layout: dict) -> str:
    header = [
        f'    "{name}": ("{NUMPY_TYPES[field["type"]]}", {field["offset"]}),'
        for name, field in layout["header"].items()
    ]
    columns = [f'    "{name}",' for name in layout["columns"]]
    return "\n".join(
        [
            "# GENERATED from hardware/common/shm_layout.toml, DO NOT EDIT. Run:",
            f"# {COMMAND}",
            "# Copyright 2026 Lucy Robotics Team",
            "#",
            "# SPDX-License-Identifier: GPL-3.0-only",
            "",
            f"LAYOUT_VERSION = {layout_version(layout):#010x}",
            "HEADER = {",
            *header,
            "}",
            f"PAYLOAD_OFFSET = {layout['payload_offset']}",
            f'ELEMENT = "{NUMPY_TYPES[layout["element"]]}"',
            "COLUMNS = (",
            *columns,
            ")",
            "",
        ]
    )


def read_layout() -> dict:
    return tomllib.loads(SOURCE.read_text(encoding="utf-8"))


def generated_files(layout: dict) -> dict[Path, str]:
    check_layout(layout)
    return {
        BACKENDS
        / "hardware/ros2_control_hardware/src/include/shm_layout.hpp": cpp(layout),
        BACKENDS / "hardware/common/core/src/shm_layout.rs": rust(layout),
        BACKENDS / "mujoco/lucy_mujoco/shm_layout.py": python(layout),
    }


def stale_files(layout: dict) -> dict[Path, str]:
    return {
        path: text
        for path, text in generated_files(layout).items()
        if not path.is_file() or path.read_text(encoding="utf-8") != text
    }


def main(arguments: list[str]) -> int:
    stale = stale_files(read_layout())
    if "--check" in arguments:
        for path in stale:
            print(f"{path} is stale: run {COMMAND}", file=sys.stderr)
        return 1 if stale else 0
    for path, text in stale.items():
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
