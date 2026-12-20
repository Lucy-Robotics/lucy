/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useState } from 'react';
import { Alert, Button, Card, Select, Slider, Space, Steps, Switch, Typography } from 'antd';
import { ControlModeHandler } from '../../../Services/ros/handlers/ControlMode.handler.ts';
import { ensureControl, releaseOwnControl } from './servoControl.ts';
import { boardRows, actuatorNamed, type BoardInfo, type HardwareDoc } from './boardsModel.ts';
import { DegreeField } from './DegreeField.tsx';
import { commandServoAngle } from './servoJog.ts';
import {
    clampToWindow,
    fitToReach,
    jogDurationMs,
    mappingOf,
    MIN_SPAN_DEG,
    offsetDegOf,
    reachOf,
    setupBlockers,
    setupChoices,
    startSetup,
    travelOf,
    withDirection,
    withMarks,
    withMax,
    withMin,
    withOffsetDeg,
    withRest,
    withScale,
    type SetupState,
    type UrdfLimit,
} from './servoSetupModel.ts';

const NO_REACH = 'The robot model leaves no room for this servo: check its offset, direction and the joint limits.';

interface Props {
    doc: HardwareDoc;
    board: BoardInfo;
    onEdit: (next: HardwareDoc) => void;
    urdfLimits: Map<string, UrdfLimit>;
    appliedDoc: HardwareDoc | null;
}

const hasRow = (doc: HardwareDoc, id: string) => (doc.actuators ?? []).some((candidate) => candidate.id === id);

export const ServoSetupWizard: React.FC<Props> = ({ doc, board, onEdit, urdfLimits, appliedDoc }) => {
    const rows = boardRows(doc, board.id);
    const [rowId, setRowId] = useState<string | null>(null);
    const [setup, setSetup] = useState<SetupState | null>(null);
    const [message, setMessage] = useState('');
    const [saved, setSaved] = useState(false);
    const [preview, setPreview] = useState<number | null>(null);

    useEffect(() => () => releaseOwnControl(ControlModeHandler.getInstance()), []);

    const urdfJointOf = (id: string) => String(actuatorNamed(doc, id).urdf_joint ?? id);
    const reachIn = (source: HardwareDoc, id: string) => reachOf(source, id, urdfLimits.get(urdfJointOf(id)));

    const row = rows.find((candidate) => candidate.id === rowId) ?? null;
    const reach = row ? reachIn(doc, row.id) : null;
    const blockers = row ? setupBlockers(doc, row.id) : [];
    const urdfJoint = row ? urdfJointOf(row.id) : '';
    const direction = row ? (actuatorNamed(doc, row.id).direction === -1 ? -1 : 1) : 1;
    const running = appliedDoc && row && hasRow(appliedDoc, row.id) ? appliedDoc : doc;
    const mappingPending = row
        ? JSON.stringify(mappingOf(running, row.id)) !== JSON.stringify(mappingOf(doc, row.id))
        : false;

    const change = (next: SetupState) => {
        setSetup(next);
        setSaved(false);
        setMessage('');
    };

    const choose = (id: string) => {
        const available = reachIn(doc, id);
        setRowId(id);
        setSetup(available ? startSetup(doc, id, available) : null);
        setMessage('');
        setSaved(false);
    };

    const editMapping = (next: HardwareDoc) => {
        if (!row) return;
        onEdit(next);
        const available = reachIn(next, row.id);
        setSetup(available ? (setup ? fitToReach(setup, available) : startSetup(next, row.id, available)) : null);
        setSaved(false);
        setMessage('');
    };

    const tryMapping = (build: () => HardwareDoc) => {
        try {
            editMapping(build());
        } catch (error) {
            setMessage((error as Error).message);
        }
    };

    const moveTo = async (target: number) => {
        if (!setup || !row) return;
        const runningReach = reachIn(running, row.id);
        if (!runningReach) {
            setMessage(NO_REACH);
            return;
        }
        const goal = clampToWindow(clampToWindow(target, setup), { min: runningReach.low, max: runningReach.high });
        const refusal = await ensureControl(ControlModeHandler.getInstance());
        if (refusal) {
            setMessage(refusal);
            return;
        }
        if (!commandServoAngle(urdfJoint, goal, jogDurationMs(setup.position, goal), mappingOf(running, row.id))) {
            setMessage(`${urdfJoint} is not driven by the running controllers: build, flash and reload first.`);
            return;
        }
        setMessage(
            goal === clampToWindow(target, setup)
                ? ''
                : `The running config only allows ${runningReach.low}° to ${runningReach.high}° for this joint: build and flash to use the new offset and scale.`,
        );
        setSetup({ ...setup, position: goal });
    };

    const save = () => {
        if (!row || !setup) return;
        try {
            onEdit(withMarks(doc, row.id, setup));
            setSaved(true);
            setMessage('');
        } catch (error) {
            setMessage((error as Error).message);
        }
    };

    const step = !row ? 0 : saved ? 2 : 1;

    return (
        <Card title="Servo setup" size="small">
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                <Steps size="small" current={step} items={[{ title: 'Joint' }, { title: 'Adjust' }, { title: 'Save' }]} />
                <Select
                    placeholder="Choose the joint to set up"
                    value={rowId ?? undefined}
                    style={{ width: 320 }}
                    notFoundContent="No enabled servo: enable one in the table above"
                    options={setupChoices(rows).map((candidate) => ({
                        value: candidate.id,
                        label: candidate.id,
                    }))}
                    onChange={choose}
                />
                {blockers.map((problem) => (
                    <Alert key={problem} type="warning" showIcon message={problem} />
                ))}
                {row && blockers.length === 0 && (
                    <Space wrap size="large">
                        <label>
                            Offset{' '}
                            <DegreeField
                                label="Offset"
                                value={offsetDegOf(doc, row.id)}
                                min={-360}
                                max={360}
                                step={0.5}
                                onCommit={(value) => tryMapping(() => withOffsetDeg(doc, row.id, value))}
                            />
                        </label>
                        <label>
                            Scale{' '}
                            <DegreeField
                                label="Scale"
                                suffix=""
                                value={mappingOf(doc, row.id).scale}
                                min={0.01}
                                max={10}
                                step={0.05}
                                onCommit={(value) => tryMapping(() => withScale(doc, row.id, value))}
                            />
                        </label>
                        <label>
                            Reverse direction{' '}
                            <Switch
                                checked={direction === -1}
                                onChange={(reversed) => editMapping(withDirection(doc, row.id, reversed ? -1 : 1))}
                            />
                        </label>
                    </Space>
                )}
                {mappingPending && (
                    <Alert
                        type="info"
                        showIcon
                        message="Offset, scale and direction reach the robot after Build and flash. Until then the servo moves with the running values."
                    />
                )}
                {row && blockers.length === 0 && !reach && <Alert type="warning" showIcon message={NO_REACH} />}
                {row && setup && reach && blockers.length === 0 && (
                    <>
                        <Typography.Text type="secondary">
                            {row.servoType}° servo. Drag the slider to move it. Type a lower or higher value at either
                            end to change how far it may move, between {reach.low}° and {reach.high}°
                            {reach.high - reach.low < travelOf(row.servoType) ? ' (the robot model limits this joint)' : ''}.
                        </Typography.Text>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                            <DegreeField
                                label="Minimum angle"
                                value={setup.min}
                                min={0}
                                max={setup.max - MIN_SPAN_DEG}
                                onCommit={(value) => change(withMin(setup, value, reach))}
                            />
                            <Slider
                                style={{ flex: 1, margin: '8px 6px' }}
                                min={setup.min}
                                max={setup.max}
                                step={0.5}
                                value={preview ?? setup.position ?? setup.rest}
                                marks={{ [setup.rest]: { label: 'rest' } }}
                                tooltip={{ formatter: (value) => `${value}°`, placement: 'top' }}
                                onChange={setPreview}
                                onChangeComplete={(value) => {
                                    setPreview(null);
                                    moveTo(value);
                                }}
                            />
                            <DegreeField
                                label="Maximum angle"
                                value={setup.max}
                                min={setup.min + MIN_SPAN_DEG}
                                max={reach.high}
                                onCommit={(value) => change(withMax(setup, value, reach))}
                            />
                        </div>
                        <Space wrap size="large">
                            <label>
                                Rest{' '}
                                <DegreeField
                                    label="Rest angle"
                                    value={setup.rest}
                                    min={setup.min}
                                    max={setup.max}
                                    onCommit={(value) => change(withRest(setup, value))}
                                />
                            </label>
                            <Button
                                disabled={setup.position === null}
                                onClick={() => setup.position !== null && change(withRest(setup, setup.position))}
                            >
                                Use the current position as rest
                            </Button>
                        </Space>
                        <Button type="primary" onClick={save}>
                            Use this range
                        </Button>
                        {saved && (
                            <Alert
                                type="success"
                                showIcon
                                message="Range saved in the draft. Use Build and flash to apply the new limits to the board."
                            />
                        )}
                    </>
                )}
                {message && <Alert type="error" showIcon message={message} />}
            </Space>
        </Card>
    );
};
