/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { afterEach, test } from 'node:test';
import React from 'react';
import { act, render, renderHook } from './react-harness.ts';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { ActuatorModelSelect } from '../src/features/hardwareConfiguration/tables/ActuatorModelSelect.tsx';
import { FitEveryActuatorSelect } from '../src/features/hardwareConfiguration/components/FitEveryActuatorSelect.tsx';
import { useHardwareConfigMutations } from '../src/features/hardwareConfiguration/hooks/useHardwareConfigMutations.ts';
import { useHardwareConfigServerOps } from '../src/features/hardwareConfiguration/hooks/useHardwareConfigServerOps.tsx';
import { modelsForEveryActuator, parseActuatorModelChoices, withFittedActuators } from '../src/Utils/actuatorModelChoices.ts';
import { parseHardwareConfigYaml } from '../src/Utils/hardwareConfigYaml.ts';

const AT_12V = 'sts3215/12v_345';
const AT_7V4 = 'sts3215/7v4_345';
const SERVICE = '/config/save';
const choice = { default: AT_12V, options: [AT_12V, AT_7V4] };
const choices = { pitch: choice, jaw: choice };

type Doc = Record<string, unknown>;

afterEach(() => document.body.replaceChildren());

async function choose(select: Element, label: string) {
    const selector = select.querySelector('.ant-select-selector') ?? select;
    await act(async () => {
        selector.dispatchEvent(new window.MouseEvent('mousedown', { bubbles: true }));
    });
    const option = [...document.querySelectorAll('.ant-select-item-option')].find((item) => item.textContent === label);
    assert.ok(option, `${label} is offered`);
    await act(async () => {
        option.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
    });
}

test('choices from an older server or a malformed answer are ignored', () => {
    assert.deepEqual(parseActuatorModelChoices(undefined), {});
    assert.deepEqual(parseActuatorModelChoices('jaw: {default: a}\n'), {});
    assert.deepEqual(parseActuatorModelChoices(`jaw: {default: ${AT_12V}, options: [${AT_12V}]}`), {
        jaw: { default: AT_12V, options: [AT_12V] },
    });
});

test('only the models every actuator accepts are offered for all of them', () => {
    assert.deepEqual(modelsForEveryActuator(choices), [AT_12V, AT_7V4]);
    assert.deepEqual(modelsForEveryActuator({ ...choices, led: { default: 'x/1', options: ['x/1'] } }), []);
    assert.deepEqual(modelsForEveryActuator({}), []);
});

test('each actuator fits its own model, and the robot default clears it', async () => {
    const fitted: unknown[] = [];
    const onFit = (...call: unknown[]) => fitted.push(call);
    const props = { actuatorId: 'jaw', choice, onFit };
    const view = await render(React.createElement(ActuatorModelSelect, { ...props, model: AT_12V }));
    await choose(view.container, AT_7V4);
    await view.rerender(React.createElement(ActuatorModelSelect, { ...props, model: AT_7V4 }));
    await choose(view.container, `${AT_12V} (robot default)`);
    assert.deepEqual(fitted, [[['jaw'], AT_7V4], [['jaw'], '']]);
    await view.unmount();
});

test('an actuator the robot gives no model has no selector', async () => {
    const props = { actuatorId: 'led', model: '', choice: undefined, onFit: () => {} };
    const view = await render(React.createElement(ActuatorModelSelect, props));
    assert.equal(view.container.querySelector('.ant-select'), null);
    await view.unmount();
});

test('one choice fits every actuator', async () => {
    const fitted: unknown[] = [];
    const onFit = (...call: unknown[]) => fitted.push(call);
    const view = await render(React.createElement(FitEveryActuatorSelect, { choices, disabled: false, onFit }));
    await choose(view.container, AT_7V4);
    await choose(view.container, 'Robot default');
    assert.deepEqual(fitted, [[['pitch', 'jaw'], AT_7V4], [['pitch', 'jaw'], '']]);
    await view.unmount();
});

test('choosing a model edits the preset like any other field', async () => {
    const edits: Doc[] = [];
    const hook = await renderHook(useHardwareConfigMutations, {
        yamlDoc: { actuators: [{ id: 'pitch', model: AT_12V, offset: 0.5 }, { id: 'jaw', model: AT_7V4 }] },
        patchDoc: (next: Doc) => edits.push(next),
        messageApi: {} as never,
        boardsEligibleForNewActuator: [],
        addPressureSensorActuatorId: undefined,
        actuatorModelChoices: choices,
    });
    hook.result.current.fitActuators(['pitch'], AT_7V4);
    hook.result.current.fitActuators(['pitch', 'jaw'], '');
    assert.deepEqual(edits, [
        { actuators: [{ id: 'pitch', model: AT_7V4, offset: 0.5 }, { id: 'jaw', model: AT_7V4 }] },
        { actuators: [{ id: 'pitch', model: AT_12V, offset: 0.5 }, { id: 'jaw', model: AT_12V }] },
    ]);
    await hook.unmount();
});

test('the saved block follows the rows: robot defaults and removed actuators leave it', () => {
    const fitted_actuators = { pitch: AT_7V4, removed: AT_7V4 };
    const jawAt = (model: string) => ({ actuators: [{ id: 'pitch', model: AT_12V }, { id: 'jaw', model }] });
    assert.deepEqual(withFittedActuators({ ...jawAt(AT_7V4), fitted_actuators }, choices), {
        ...jawAt(AT_7V4),
        fitted_actuators: { jaw: AT_7V4 },
    });
    assert.deepEqual(withFittedActuators({ ...jawAt(AT_12V), fitted_actuators }, choices), jawAt(AT_12V));
    assert.deepEqual(withFittedActuators({ fitted_actuators }, {}), { fitted_actuators });
});

test('saving a preset writes the models chosen for it', async () => {
    const ros = fakeRosConnection({ services: { [SERVICE]: { success: true, message: 'saved' } } });
    const ignore = () => {};
    const hook = await renderHook(useHardwareConfigServerOps, {
        messageApi: { success: ignore, error: ignore } as never,
        yamlDoc: { actuators: [{ id: 'jaw', model: AT_7V4 }] },
        actuatorModelChoices: choices,
        isConnected: true,
        loadConfigName: 'arm',
        setLoadConfigName: ignore,
        setYamlDoc: ignore,
        loadedSnapshot: null,
        setLoadedSnapshot: ignore,
        resolvedName: 'arm',
        setResolvedName: ignore,
        setLoading: ignore,
        setSaving: ignore,
        setIsDirty: ignore,
        setServerFieldErrors: ignore,
        setLastValidationLines: ignore,
        setUrdfWarnings: ignore,
        clearServerValidation: ignore,
        refreshSavedConfigs: async () => undefined,
        refetchActiveHardware: async () => ({ ok: true as const, doc: {}, configName: 'arm' }),
        recordServerRobotPackage: ignore,
        recordServerFlashedMeta: ignore,
    });
    await act(async () => { await hook.result.current.saveConfigByName('arm'); });
    const [saved] = ros.serviceCalls(SERVICE) as { config_yaml: string }[];
    assert.deepEqual(parseHardwareConfigYaml(saved.config_yaml).fitted_actuators, { jaw: AT_7V4 });
    await hook.unmount();
});
