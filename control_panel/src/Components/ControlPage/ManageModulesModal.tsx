/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { Button, Space, Tooltip, Typography } from 'antd';
import { AppstoreAddOutlined } from '@ant-design/icons';
import { MovableModal } from '../MovableModal.tsx';
import { ChamferCheckbox } from '../ChamferCheckbox.tsx';
import { CopyCommandButton } from '../CopyCommandButton.tsx';
import type { ManagedModules } from '../../Utils/manageModules.ts';
import { modulesCommand } from '../../Utils/modulesCommand.ts';
import { UI_BORDER_SOFT, UI_COLOR_TRANSPARENT, UI_TEXT_PRIMARY_ON_DARK, UI_TEXT_SUBTLE } from '../../Constants/uiTheme.ts';

const { Paragraph, Text } = Typography;
const FOOTER_BUTTON = { backgroundColor: UI_COLOR_TRANSPARENT, borderColor: UI_BORDER_SOFT, color: UI_TEXT_PRIMARY_ON_DARK };
const TWO_COLUMNS = { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 16 };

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
                <CopyCommandButton key="list" command="lucy list" style={{ ...FOOTER_BUTTON, marginRight: 'auto' }} />,
                <Button key="close" onClick={onClose} style={FOOTER_BUTTON}>Close</Button>,
            ]}
        >
            <Space direction="vertical" style={{ width: '100%' }} size="middle">
                {modules.supported.length === 0 && <Text style={{ color: UI_TEXT_SUBTLE }}>Lucy did not send its list of supported {plural}.</Text>}
                <div style={TWO_COLUMNS}>
                    {modules.supported.map((id) => {
                        const box = (
                            <ChamferCheckbox
                                checked={wanted.has(id)}
                                disabled={id in locked}
                                label={label(id)}
                                onChange={(checked) => toggle(id, checked)}
                            />
                        );
                        const hint = [descriptions[id], locked[id]].filter(Boolean);
                        return (
                            <div key={id}>
                                {hint.length ? <Tooltip zIndex={1200} title={hint.map((line) => <div key={line}>{line}</div>)}><span>{box}</span></Tooltip> : box}
                            </div>
                        );
                    })}
                </div>
                {command && (
                    <>
                        <Paragraph code copyable={{ text: command }} style={{ whiteSpace: 'pre-wrap', marginBottom: 0 }}>
                            {command}
                        </Paragraph>
                        <Text style={{ color: UI_TEXT_SUBTLE }}>Run it in a terminal, then restart Lucy to use the new {plural}.</Text>
                    </>
                )}
            </Space>
        </MovableModal>
    );
}
