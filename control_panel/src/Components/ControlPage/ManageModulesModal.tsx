/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { Button, Space, Tooltip, Typography } from 'antd';
import { AppstoreAddOutlined } from '@ant-design/icons';
import { MovableModal } from '../MovableModal.tsx';
import { ChamferCheckbox } from '../ChamferCheckbox.tsx';
import { CopyableCommand } from '../CopyableCommand.tsx';
import type { ManagedModules } from '../../Utils/manageModules.ts';
import { modulesCommand } from '../../Utils/modulesCommand.ts';
import { UI_BORDER_SOFT, UI_COLOR_TRANSPARENT, UI_TEXT_PRIMARY_ON_DARK, UI_TEXT_SUBTLE } from '../../Constants/uiTheme.ts';

const { Text } = Typography;
const TWO_COLUMNS = { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 16 };

interface ManageModulesModalProps extends ManagedModules {
    onClose: () => void;
}

export function ManageModulesModal({ kind, modules, label = (id) => id, descriptions = {}, locked = {}, fromSource = [], onClose }: ManageModulesModalProps) {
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
                <CopyableCommand command={`lucy list ${plural}`} />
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
                        <CopyableCommand command={command} />
                        <Text style={{ color: UI_TEXT_SUBTLE }}>Run this in your terminal.</Text>
                    </>
                )}
                {fromSource.length > 0 && (
                    <>
                        <Text style={{ color: UI_TEXT_SUBTLE }}>{fromSource.map(label).join(', ')} needs the source code</Text>
                        <CopyableCommand command="lucy install --dev" />
                    </>
                )}
            </Space>
        </MovableModal>
    );
}
