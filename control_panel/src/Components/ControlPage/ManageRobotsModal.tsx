/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { Button, Space, Tooltip, Typography } from 'antd';
import { AppstoreAddOutlined } from '@ant-design/icons';
import { MovableModal } from '../MovableModal.tsx';
import { ChamferCheckbox } from '../ChamferCheckbox.tsx';
import { robotLabel } from '../../Utils/robotPackages.ts';
import type { RobotList } from '../../Utils/robotPackages.ts';
import { robotModulesCommand } from '../../Utils/robotModulesCommand.ts';
import { UI_BORDER_SOFT, UI_COLOR_TRANSPARENT, UI_TEXT_PRIMARY_ON_DARK, UI_TEXT_SUBTLE } from '../../Constants/uiTheme.ts';

const { Paragraph, Text } = Typography;

interface ManageRobotsModalProps {
    robots: RobotList;
    onClose: () => void;
}

export function ManageRobotsModal({ robots, onClose }: ManageRobotsModalProps) {
    const [wanted, setWanted] = useState<ReadonlySet<string>>(() => new Set(robots.available));
    const command = robotModulesCommand(robots, wanted).join('\n');

    const toggle = (robot: string, checked: boolean) => setWanted((current) => {
        const next = new Set(current);
        if (checked) next.add(robot);
        else next.delete(robot);
        return next;
    });

    return (
        <MovableModal
            modalName="MANAGE ROBOTS"
            isVisible
            onClose={onClose}
            centered
            initialSize={{ w: 520, h: 420 }}
            header={<AppstoreAddOutlined />}
            footer={[
                <Button
                    key="close"
                    onClick={onClose}
                    style={{ backgroundColor: UI_COLOR_TRANSPARENT, borderColor: UI_BORDER_SOFT, color: UI_TEXT_PRIMARY_ON_DARK }}
                >
                    Close
                </Button>,
            ]}
        >
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
                <Text style={{ color: UI_TEXT_PRIMARY_ON_DARK }}>Tick the robots Lucy should have installed.</Text>
                {robots.supported.length === 0 && <Text style={{ color: UI_TEXT_SUBTLE }}>Lucy did not send its list of supported robots.</Text>}
                {robots.supported.map((robot) => {
                    const box = (
                        <ChamferCheckbox
                            checked={wanted.has(robot)}
                            disabled={robot === robots.active}
                            label={robotLabel(robot)}
                            onChange={(checked) => toggle(robot, checked)}
                        />
                    );
                    return robot === robots.active ? (
                        <Tooltip key={robot} title="Lucy runs on this robot: switch to another one to remove it">
                            <span>{box}</span>
                        </Tooltip>
                    ) : <div key={robot}>{box}</div>;
                })}
                {command ? (
                    <>
                        <Paragraph code copyable={{ text: command }} style={{ whiteSpace: 'pre-wrap', marginBottom: 0 }}>
                            {command}
                        </Paragraph>
                        <Text style={{ color: UI_TEXT_SUBTLE }}>Run it in a terminal, then restart Lucy to use the new robots.</Text>
                    </>
                ) : (
                    <Text style={{ color: UI_TEXT_SUBTLE }}>The command to run appears here once you tick or untick a robot.</Text>
                )}
            </Space>
        </MovableModal>
    );
}
