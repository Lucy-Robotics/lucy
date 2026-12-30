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

"""The CLI entry point, and a round trip against the real stock config."""

from __future__ import annotations

import json

from conftest import ROOT
from conftest import try_load_module
from conftest import yaml_g
import pytest
import yaml

mod, _skip_reason = try_load_module()
pytestmark = pytest.mark.skipif(mod is None, reason=_skip_reason or '')

# Fixture windows must differ from stock default.yaml so apply() is not a no-op.
REAL_CALIBRATION = {
    'shoulder_pan': {'id': 1, 'drive_mode': 0, 'homing_offset': -1695,
                     'range_min': 867, 'range_max': 3274},
    'shoulder_lift': {'id': 2, 'drive_mode': 0, 'homing_offset': -1031,
                      'range_min': 752, 'range_max': 3242},
    'elbow_flex': {'id': 3, 'drive_mode': 0, 'homing_offset': 1631,
                   'range_min': 835, 'range_max': 3059},
    'wrist_flex': {'id': 4, 'drive_mode': 0, 'homing_offset': -2012,
                   'range_min': 877, 'range_max': 3226},
    'wrist_roll': {'id': 5, 'drive_mode': 0, 'homing_offset': 1899,
                   'range_min': 0, 'range_max': 4095},
    'gripper': {'id': 6, 'drive_mode': 0, 'homing_offset': 1536,
                'range_min': 2046, 'range_max': 3515},
}


def test_real_config_round_trips(tmp_path):
    """
    Applying the recorded ticks is idempotent on a copy of the stock config.

    Use the package's ``robot_definition.yaml`` as the template: it carries no
    physical limits, so the first apply inserts them and the second changes nothing.
    """
    stock = (ROOT / 'config/robot_definition.yaml').read_text(encoding='utf-8')

    copy = tmp_path / 'active.yaml'
    copy.write_text(stock, encoding='utf-8')
    out, urdf_limits, warnings = mod.apply_to_file(copy, REAL_CALIBRATION)
    assert not warnings
    assert set(urdf_limits) == {
        'Rotation', 'Pitch', 'Elbow', 'Wrist_Pitch', 'Wrist_Roll', 'Jaw',
    }
    assert out != stock
    copy.write_text(out, encoding='utf-8')
    out2, _, warnings2 = mod.apply_to_file(copy, REAL_CALIBRATION)
    assert out2 == out
    assert not warnings2

    # Spot-check Rotation window from REAL_CALIBRATION shoulder_pan ticks.
    data = yaml.safe_load(out)
    rotation = next(a for a in data['actuators'] if a['id'] == 'rotation')
    assert rotation['limit_min'] == yaml_g(mod.ticks_to_radians(867))
    assert rotation['limit_max'] == yaml_g(mod.ticks_to_radians(3274))
    assert rotation['offset'] == yaml_g(mod.ticks_to_radians(2048))


def test_main_is_self_sufficient_for_the_real_package(tmp_path, capsys, monkeypatch):
    """Default path creates my_custom_so101_config and leaves default.yaml alone."""
    monkeypatch.setenv('LUCY_DATA_DIR', str(tmp_path / 'data'))
    cal_path = tmp_path / 'cal.json'
    cal_path.write_text(json.dumps(REAL_CALIBRATION), encoding='utf-8')
    rc = mod.main([str(cal_path), '--dry-run'])
    out = capsys.readouterr().out
    assert rc == 0
    assert 'my_custom_so101_config.yaml' in out
    assert 'active.yaml' in out
    assert 'template: ' in out and 'robot_definition.yaml' in out
    assert 'robot_description.urdf.xacro' not in out
    # Derived files are regenerated at launch, never written here.
    assert 'joint_limits.yaml' not in out
    assert 'so_arm101_ros2_control.xacro' not in out


def test_main_writes_the_preset_and_activates_it(tmp_path, capsys, monkeypatch):
    """The preset has no meta; active.yaml is the same text, named by its meta block."""
    monkeypatch.setenv('LUCY_DATA_DIR', str(tmp_path / 'data'))
    monkeypatch.delenv('LUCY_CONFIG_DIR', raising=False)
    cal_path = tmp_path / 'cal.json'
    cal_path.write_text(json.dumps(REAL_CALIBRATION), encoding='utf-8')
    assert mod.main([str(cal_path)]) == 0
    capsys.readouterr()

    hardware = tmp_path / 'data' / 'robots' / 'so_arm101_urdf' / 'hardware'
    preset = yaml.safe_load(
        (hardware / 'configs' / 'my_custom_so101_config.yaml').read_text(encoding='utf-8')
    )
    active = yaml.safe_load((hardware / 'active.yaml').read_text(encoding='utf-8'))
    assert 'meta' not in preset
    assert active.pop('meta')['name'] == 'my_custom_so101_config'
    assert active == preset
    assert preset['definition']['package'] == 'so_arm101_urdf'
    rotation = next(a for a in preset['actuators'] if a['id'] == 'rotation')
    assert rotation['limit_min'] == yaml_g(mod.ticks_to_radians(867))
    # The stock template follows the definition, uncalibrated.
    default = yaml.safe_load((hardware / 'configs' / 'default.yaml').read_text(encoding='utf-8'))
    assert 'limit_min' not in default['actuators'][0]


def test_main_refuses_stock_preset_name(tmp_path, capsys):
    cal = tmp_path / 'cal.json'
    cal.write_text(json.dumps(REAL_CALIBRATION), encoding='utf-8')
    rc = mod.main([str(cal), '--preset-name', 'default', '--dry-run'])
    err = capsys.readouterr().err
    assert rc == 1
    assert 'default' in err


def test_a_preset_calibrated_again_keeps_its_fitted_actuators(tmp_path, monkeypatch):
    monkeypatch.setenv('LUCY_DATA_DIR', str(tmp_path / 'data'))
    cal_path = tmp_path / 'cal.json'
    cal_path.write_text(json.dumps(REAL_CALIBRATION), encoding='utf-8')
    assert mod.main([str(cal_path)]) == 0
    preset = next((tmp_path / 'data').rglob('my_custom_so101_config.yaml'))
    fitted = {'jaw': 'sts3215/7v4_345'}
    with preset.open('a', encoding='utf-8') as f:
        f.write(yaml.safe_dump({'fitted_actuators': fitted}))
    assert mod.main([str(cal_path)]) == 0
    for path in (preset, preset.parents[1] / 'active.yaml'):
        assert yaml.safe_load(path.read_text(encoding='utf-8'))['fitted_actuators'] == fitted


@pytest.mark.parametrize('target', ['preset', 'active', 'linked'])
def test_main_changes_nothing_while_the_configuration_is_in_use(
    tmp_path, capsys, monkeypatch, target
):
    from lucy_config_store.config_lock import configuration_lock

    monkeypatch.setenv('LUCY_DATA_DIR', str(tmp_path / 'data'))
    monkeypatch.delenv('LUCY_CONFIG_DIR', raising=False)
    cal = tmp_path / 'cal.json'
    cal.write_text(json.dumps(REAL_CALIBRATION), encoding='utf-8')
    hardware = tmp_path / 'data' / 'robots' / 'so_arm101_urdf' / 'hardware'
    mod._seeding.prepare_config_dir('so_arm101_urdf', ROOT)
    active = hardware / 'active.yaml'
    if target == 'linked':
        active.rename(hardware / 'saved.yaml')
        active.symlink_to('saved.yaml')
    before = active.read_bytes()
    argv = [str(cal)] + ([] if target == 'preset' else ['--config', str(active)])

    with configuration_lock(hardware):
        assert mod.main(argv) == 1
    assert 'error: the robot configuration is in use' in capsys.readouterr().err
    assert active.read_bytes() == before
    assert [p.name for p in (hardware / 'configs').iterdir()] == ['default.yaml']

    assert mod.main(argv) == 0
    assert active.read_bytes() != before


def test_a_mistyped_config_path_creates_no_folder(tmp_path, monkeypatch):
    monkeypatch.setenv('LUCY_DATA_DIR', str(tmp_path / 'data'))
    monkeypatch.delenv('LUCY_CONFIG_DIR', raising=False)
    cal = tmp_path / 'cal.json'
    cal.write_text(json.dumps(REAL_CALIBRATION), encoding='utf-8')
    with pytest.raises(FileNotFoundError):
        mod.main([str(cal), '--config', str(tmp_path / 'typo' / 'hardware' / 'active.yaml')])
    assert not (tmp_path / 'typo').exists()
