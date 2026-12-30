# Copyright 2025-2026 Lucy Robotics Team
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Where a preset's files live, and the meta block of ``active.yaml`` that names one."""

from __future__ import annotations

from contextlib import contextmanager
from contextlib import ExitStack
from datetime import datetime
from datetime import timezone
from pathlib import Path

from lucy_config_generator.data_dir import definition_file
from lucy_config_store.config_lock import configuration_lock
from lucy_config_store.seeding import with_meta
from lucy_config_generator.definition import META_KEY
from lucy_config_generator.definition import seeded_text
from lucy_config_generator.root_blocks import read_root_block


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='microseconds').replace('+00:00', 'Z')


def template_config(package_root: Path) -> Path:
    """Return the robot definition every new preset starts from (never written)."""
    return definition_file(package_root)


def template_text(package_root: Path, robot_package: str) -> str:
    """Return the definition as the pipeline seeds it: stamped, without physical limits."""
    text = template_config(package_root).read_text(encoding='utf-8')
    return seeded_text(robot_package, text)


def preset_path(hardware_dir: Path, preset_name: str) -> Path:
    return hardware_dir / "configs" / f"{preset_name}.yaml"


def active_text(hardware_dir: Path, preset_text: str, preset_name: str) -> str:
    """Return ``active.yaml`` for this preset, keeping what its meta says about the flash."""
    active = hardware_dir / 'active.yaml'
    text = active.read_text(encoding='utf-8') if active.is_file() else ''
    meta = read_root_block(text, META_KEY)
    meta.update({'name': preset_name, 'activated_at': now()})
    return with_meta(preset_text, meta)


@contextmanager
def written_configs_locked(args, hardware_dir: Path):
    config_dirs = {
        named.parent.resolve()
        for path in map(Path, args.configs or [])
        for named in (path, path.resolve())
        if named.name == 'active.yaml' and named.parent.is_dir()
    }
    if not args.configs:
        config_dirs = {hardware_dir}
    with ExitStack() as locks:
        for config_dir in [] if args.dry_run else sorted(config_dirs):
            locks.enter_context(configuration_lock(config_dir))
        yield
