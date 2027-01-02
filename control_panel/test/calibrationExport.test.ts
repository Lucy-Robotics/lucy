/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';
import React from 'react';
import { render } from './react-harness.ts';
import { ExportCalibrationsButton } from '../src/features/hardwareConfiguration/calibration/ExportCalibrationsButton.tsx';
import { calibrationsFile, readSavedCalibrations } from '../src/features/hardwareConfiguration/calibration/savedCalibrations.ts';
import { textFileUrl } from '../src/Utils/downloadTextFile.ts';

const CALIBRATED = 'joints: {}\ncalibration:\n  adapter_serial: A1\n';
const presets: Record<string, string> = { default: 'joints: {}\n', so101_A1: CALIBRATED };
const configs = {
    listConfigs: async () => ({ success: true, message: '', active_config: 'so101_A1', config_names: Object.keys(presets) }),
    getConfig: async (name: string) => ({
        success: true, message: '', robot_package: 'so_arm101_urdf', config_name: name, config_yaml: presets[name],
        flashed_config_name: '', flashed_at: '', actuator_models_yaml: '', actuator_model_choices_yaml: '',
    }),
};

afterEach(() => document.body.replaceChildren());

test('the file holds the calibrated presets only, as they are saved', async () => {
    const file = JSON.parse(calibrationsFile(await readSavedCalibrations(configs)));
    assert.deepEqual(file, { lucy_calibrations: 1, robot: 'so_arm101_urdf', arms: { so101_A1: CALIBRATED } });
});

test('a preset that cannot be read stops the export', async () => {
    const getConfig = async (name: string) => ({ ...await configs.getConfig(name), success: name === 'default', message: 'unreadable' });
    await assert.rejects(readSavedCalibrations({ ...configs, getConfig }), /unreadable/);
});

test('the link holds the name of the file and its whole text', () => {
    const url = textFileUrl('a b.json', 'application/json', 'é, 100 %\n#');
    assert.match(url, /^data:application\/json;name=a%20b\.json;charset=utf-8,/);
    assert.equal(decodeURIComponent(url.slice(url.indexOf(',') + 1)), 'é, 100 %\n#');
});

test('the button shows only when an arm is calibrated', async () => {
    const shown = async (arms: Record<string, string>) => {
        const read = async () => ({ robot: 'so_arm101_urdf', arms });
        const view = await render(React.createElement(ExportCalibrationsButton, { read }));
        const text = view.container.textContent;
        await view.unmount();
        return text;
    };
    assert.equal(await shown({}), '');
    assert.equal(await shown({ so101_A1: CALIBRATED }), 'Export calibrations');
});
