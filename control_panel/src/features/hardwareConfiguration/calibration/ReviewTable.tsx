/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, Table } from 'antd';
import { modelByActuator } from '../../../Utils/actuatorModelChoices.ts';
import { FitEveryActuatorSelect } from '../components/FitEveryActuatorSelect.tsx';
import { ActuatorModelSelect } from '../tables/ActuatorModelSelect.tsx';
import type { CalibrationJoint, CalibrationStatus } from './calibrationModel.ts';

export interface ReviewTableProps {
    status: Pick<CalibrationStatus, 'joints' | 'accepted' | 'model_choices'>;
    busy: boolean;
    redoDisabled: boolean;
    send: (command: string, argument?: string) => Promise<boolean>;
}

export function ReviewTable({ status, busy, redoDisabled, send }: ReviewTableProps) {
    const choices = status.model_choices;
    const hasModels = Object.keys(choices).length > 0;
    const fit = (actuatorIds: string[], model: string) => {
        void send('fit_actuators', JSON.stringify(modelByActuator(choices, actuatorIds, model)));
    };
    const modelColumn = {
        title: 'Servo model',
        key: 'model',
        render: (_: unknown, joint: CalibrationJoint) => (
            <ActuatorModelSelect
                actuatorId={joint.actuator ?? ''}
                model={joint.model ?? ''}
                choice={choices[joint.actuator ?? '']}
                disabled={busy}
                onFit={fit}
            />
        ),
    };
    return (
        <>
            {hasModels && (
                <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 8 }}>
                    <FitEveryActuatorSelect choices={choices} disabled={busy} onFit={fit} />
                </div>
            )}
            <Table<CalibrationJoint>
                size="small"
                pagination={false}
                rowKey="name"
                scroll={{ x: 'max-content' }}
                dataSource={status.joints}
                columns={[
                    { title: 'Joint', dataIndex: 'name' },
                    { title: 'Lowest tick', key: 'low', render: (_, joint) => status.accepted[joint.name]?.[0] },
                    { title: 'Highest tick', key: 'high', render: (_, joint) => status.accepted[joint.name]?.[1] },
                    ...(hasModels ? [modelColumn] : []),
                    {
                        title: '',
                        key: 'redo',
                        render: (_, joint) => (
                            <Button
                                size="small"
                                disabled={redoDisabled}
                                onClick={() => void send('begin_joint', joint.name)}
                            >
                                Redo
                            </Button>
                        ),
                    },
                ]}
            />
        </>
    );
}
