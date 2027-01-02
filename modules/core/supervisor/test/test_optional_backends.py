# Copyright 2026-2027 Lucy Robotics Team
#
# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import xml.etree.ElementTree as ET

CORE = Path(__file__).resolve().parents[2]
BACKENDS = {"lucy_emulator", "lucy_hardware", "lucy_gazebo"}


def test_core_packages_build_without_the_optional_backends():
    declared = {
        manifest.parent.name: BACKENDS
        & {element.text for element in ET.parse(manifest).getroot()}
        for manifest in CORE.glob("*/package.xml")
    }
    assert {"supervisor", "bringup"} <= declared.keys()
    assert not any(declared.values()), declared
