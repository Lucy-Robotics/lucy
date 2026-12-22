/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { Button, Space, Tooltip, Typography } from 'antd';
import { AppstoreAddOutlined } from '@ant-design/icons';
import { MovableModal } from '../MovableModal.tsx';
import { ChamferCheckbox } from '../ChamferCheckbox.tsx';
import type { ManagedModules } from '../../Utils/manageModules.ts';
import { modulesCommand } from '../../Utils/modulesCommand.ts';
import { UI_BORDER_SOFT, UI_COLOR_TRANSPARENT, UI_TEXT_PRIMARY_ON_DARK, UI_TEXT_SUBTLE } from '../../Constants/uiTheme.ts';

const { Paragraph, Text } = Typography;

interface ManageModulesModalProps extends ManagedModules {
    onClose: () => void;
}

export function ManageModulesModal({ kind, modules, label = (id) => id, descriptions = {}, locked = {}, onClose }: ManageModulesModalProps) {
    const [wanted, setWanted] = useState<ReadonlySet<string>>(() => new Set(modules.available));
    const command = modulesCommand(modules, wanted).join('\n');
    const plural = `${kind}s`;

    const toggle = (id: string, checked: boolean) => setWanted((current) => {
        const next = new Set(current);
        if (checked) next.add(id);
        else next.delete(id);
        return next;
    });

    return (
        <MovableModal
            modalName={`MANAGE ${plural.toUpperCase()}`}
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
                <Text style={{ color: UI_TEXT_PRIMARY_ON_DARK }}>Tick the {plural} Lucy should have installed.</Text>
                {modules.supported.length === 0 && <Text style={{ color: UI_TEXT_SUBTLE }}>Lucy did not send its list of supported {plural}.</Text>}
                {modules.supported.map((id) => {
                    const box = (
                        <ChamferCheckbox
                            checked={wanted.has(id)}
                            disabled={id in locked}
                            label={label(id)}
                            onChange={(checked) => toggle(id, checked)}
                        />
                    );
                    return (
                        <div key={id}>
                            {id in locked ? <Tooltip title={locked[id]}><span>{box}</span></Tooltip> : box}
                            {descriptions[id] && <div><Text style={{ color: UI_TEXT_SUBTLE }}>{descriptions[id]}</Text></div>}
                        </div>
                    );
                })}
                {command ? (
                    <>
                        <Paragraph code copyable={{ text: command }} style={{ whiteSpace: 'pre-wrap', marginBottom: 0 }}>
                            {command}
                        </Paragraph>
                        <Text style={{ color: UI_TEXT_SUBTLE }}>Run it in a terminal, then restart Lucy to use the new {plural}.</Text>
                    </>
                ) : (
                    <Text style={{ color: UI_TEXT_SUBTLE }}>The command to run appears here once you tick or untick a {kind}.</Text>
                )}
                <Text style={{ color: UI_TEXT_SUBTLE }}>
                    <Text keyboard copyable>lucy list</Text> lists every module Lucy has.
                </Text>
            </Space>
        </MovableModal>
    );
}
