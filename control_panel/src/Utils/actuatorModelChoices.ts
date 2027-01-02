/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import yaml from 'js-yaml';

export interface ActuatorModelChoice {
    default: string;
    options: string[];
}

export type ActuatorModelChoices = Record<string, ActuatorModelChoice>;

function isChoice(value: unknown): value is ActuatorModelChoice {
    const choice = value as Partial<ActuatorModelChoice> | null;
    return typeof choice?.default === 'string'
        && Array.isArray(choice.options)
        && choice.options.every((option) => typeof option === 'string');
}

export function parseActuatorModelChoices(text: string | undefined): ActuatorModelChoices {
    const loaded = text ? yaml.load(text) : null;
    if (!loaded || typeof loaded !== 'object') return {};
    return Object.fromEntries(Object.entries(loaded).filter(([, choice]) => isChoice(choice)));
}

export function modelsForEveryActuator(choices: ActuatorModelChoices): string[] {
    const [first, ...others] = Object.values(choices);
    return first?.options.filter((model) => others.every((choice) => choice.options.includes(model))) ?? [];
}

export function modelByActuator(
    choices: ActuatorModelChoices,
    actuatorIds: string[],
    model: string,
): Record<string, string> {
    return Object.fromEntries(actuatorIds.map((id) => [id, model || choices[id].default]));
}

type HardwareDoc = Record<string, unknown>;

function actuatorRows(doc: HardwareDoc): Record<string, unknown>[] {
    return Array.isArray(doc.actuators) ? doc.actuators : [];
}

export function withActuatorModel(
    doc: HardwareDoc,
    choices: ActuatorModelChoices,
    actuatorIds: string[],
    model: string,
): HardwareDoc {
    const models = modelByActuator(choices, actuatorIds, model);
    const actuators = actuatorRows(doc).map((row) => {
        const id = String(row.id);
        return actuatorIds.includes(id) ? { ...row, model: models[id] } : row;
    });
    return { ...doc, actuators };
}

export function withFittedActuators(doc: HardwareDoc, choices: ActuatorModelChoices): HardwareDoc {
    if (Object.keys(choices).length === 0) return doc;
    const fitted = actuatorRows(doc)
        .filter((row) => row.model && choices[String(row.id)] && row.model !== choices[String(row.id)].default)
        .map((row) => [String(row.id), row.model]);
    const next = { ...doc };
    delete next.fitted_actuators;
    if (fitted.length > 0) next.fitted_actuators = Object.fromEntries(fitted);
    return next;
}
