/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useState } from 'react';
import { Alert, Button, Card, Select, Slider, Space, Steps, Switch, Typography } from 'antd';
import { boardRows, actuatorNamed, type BoardInfo, type HardwareDoc } from './boardsModel.ts';
import { commandServoAngle } from './servoJog.ts';
import {
    clampToWindow,
    JOG_STEPS_DEG,
    jogDurationMs,
    jogWindow,
    markPosition,
    marksComplete,
    setupBlockers,
    setupChoices,
    startSetup,
    travelOf,
    widenReach,
    withDirection,
    withMarks,
    type MarkName,
    type SetupState,
} from './servoSetupModel.ts';

interface Props {
    doc: HardwareDoc;
    board: BoardInfo;
    onEdit: (next: HardwareDoc) => void;
}

const MARKS: { name: MarkName; label: string }[] = [
    { name: 'min', label: 'Mark minimum' },
    { name: 'max', label: 'Mark maximum' },
    { name: 'rest', label: 'Mark rest' },
];

export const ServoSetupWizard: React.FC<Props> = ({ doc, board, onEdit }) => {
    const rows = boardRows(doc, board.id);
    const [rowId, setRowId] = useState<string | null>(null);
    const [setup, setSetup] = useState<SetupState | null>(null);
    const [message, setMessage] = useState('');
    const [saved, setSaved] = useState(false);
    const [preview, setPreview] = useState<number | null>(null);

    const row = rows.find((candidate) => candidate.id === rowId) ?? null;
    const blockers = row ? setupBlockers(doc, row.id) : [];
    const urdfJoint = row ? String(actuatorNamed(doc, row.id).urdf_joint ?? row.id) : '';
    const travel = row ? travelOf(row.servoType) : 180;
    const window = setup ? jogWindow(setup.marks.rest, setup.reach, travel) : null;
    const direction = row ? (actuatorNamed(doc, row.id).direction === -1 ? -1 : 1) : 1;

    const choose = (id: string) => {
        setRowId(id);
        setSetup(startSetup(doc, id));
        setMessage('');
        setSaved(false);
    };

    const moveTo = (target: number) => {
        if (!setup || !window) return;
        const goal = clampToWindow(target, window);
        if (!commandServoAngle(urdfJoint, goal, jogDurationMs(setup.position, goal))) {
            setMessage(`${urdfJoint} is not driven by the running controllers: build, flash and reload first.`);
            return;
        }
        setMessage('');
        setSetup({ ...setup, position: goal });
    };

    const mark = (name: MarkName) => {
        if (!setup) return;
        try {
            setSetup(markPosition(setup, name));
            setMessage('');
        } catch (error) {
            setMessage((error as Error).message);
        }
    };

    const save = () => {
        if (!row || !setup) return;
        try {
            onEdit(withMarks(doc, row.id, setup.marks));
            setSaved(true);
            setMessage('');
        } catch (error) {
            setMessage((error as Error).message);
        }
    };

    const step = !row ? 0 : !setup || setup.position === null ? 1 : marksComplete(setup) ? 3 : 2;

    return (
        <Card title="Servo setup" size="small">
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                <Steps
                    size="small"
                    current={step}
                    items={[{ title: 'Joint' }, { title: 'Jog' }, { title: 'Mark' }, { title: 'Save' }]}
                />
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
                {row && setup && window && blockers.length === 0 && (
                    <>
                        <Typography.Text>
                            Reach {setup.reach}° around rest {setup.marks.rest}°, travel {travel}°. Position:{' '}
                            {setup.position === null ? 'not moved yet' : `${setup.position}°`}
                        </Typography.Text>
                        <Slider
                            min={window.min}
                            max={window.max}
                            step={0.5}
                            value={preview ?? setup.position ?? setup.marks.rest}
                            onChange={setPreview}
                            onChangeComplete={(value) => {
                                setPreview(null);
                                moveTo(value);
                            }}
                        />
                        <Space wrap>
                            {[...JOG_STEPS_DEG].reverse().map((delta) => (
                                <Button key={`-${delta}`} onClick={() => moveTo((setup.position ?? setup.marks.rest) - delta)}>
                                    -{delta}°
                                </Button>
                            ))}
                            {JOG_STEPS_DEG.map((delta) => (
                                <Button key={`+${delta}`} onClick={() => moveTo((setup.position ?? setup.marks.rest) + delta)}>
                                    +{delta}°
                                </Button>
                            ))}
                            <Button onClick={() => moveTo(setup.marks.rest)}>Go to rest</Button>
                            <Button onClick={() => setSetup({ ...setup, reach: widenReach(setup.reach, travel) })}>
                                Widen reach +10°
                            </Button>
                        </Space>
                        <Space wrap>
                            {MARKS.map(({ name, label }) => (
                                <Button key={name} type={setup.marked.includes(name) ? 'primary' : 'default'} onClick={() => mark(name)}>
                                    {label} ({setup.marks[name]}°)
                                </Button>
                            ))}
                        </Space>
                        <label>
                            Reverse direction{' '}
                            <Switch
                                checked={direction === -1}
                                onChange={(reversed) => onEdit(withDirection(doc, row.id, reversed ? -1 : 1))}
                            />
                        </label>
                        <Button type="primary" disabled={!marksComplete(setup)} onClick={save}>
                            Use these marks
                        </Button>
                        {saved && (
                            <Alert
                                type="success"
                                showIcon
                                message="Marks saved in the draft. Use Build and flash to apply the new limits to the board."
                            />
                        )}
                    </>
                )}
                {message && <Alert type="error" showIcon message={message} />}
            </Space>
        </Card>
    );
};
