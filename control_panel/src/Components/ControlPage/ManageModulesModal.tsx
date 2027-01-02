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
import { ModuleUpdateProgress } from './ModuleUpdateProgress.tsx';
import { useModuleSizes } from '../../hooks/useModuleSizes.ts';
import { moduleLabel } from '../../Utils/manageModules.ts';
import type { ManagedModules } from '../../Utils/manageModules.ts';
import { moduleSizeLabel, sizeDetails } from '../../Utils/moduleSizes.ts';
import { moduleChanges, modulesCommand } from '../../Utils/modulesCommand.ts';
import type { ModuleUpdate } from '../../hooks/useModuleUpdate.ts';
import { UI_BORDER_SOFT, UI_COLOR_TRANSPARENT, UI_ERROR, UI_TEXT_ON_ACCENT, UI_TEXT_PRIMARY_ON_DARK, UI_TEXT_SUBTLE } from '../../Constants/uiTheme.ts';

const { Text } = Typography;
const ACCENT = 'var(--color-highlight-fill, var(--color-highlight))';
const TWO_COLUMNS = { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 16 };
const NAME_THEN_SIZE = { display: 'flex', alignItems: 'center', gap: 8, width: 'fit-content' };

interface ManageModulesModalProps extends ManagedModules {
    /** Absent where lucyd does not answer, as on a phone: the window then gives the command to run. */
    updater?: ModuleUpdate;
    /** Why the modules cannot change now, e.g. someone controls the robot. */
    blockedReason?: string | null;
    onClose: () => void;
}

export function ManageModulesModal({ kind, modules, label = (id) => id, descriptions = {}, locked = {}, createCommand, updater, blockedReason, onClose }: ManageModulesModalProps) {
    /** Only the boxes the user touched: the others follow what is installed, which changes while the window is open. */
    const [touched, setTouched] = useState<Record<string, boolean>>({});
    const sizes = useModuleSizes(modules.available);
    const wanted = new Set(modules.supported.filter((id) => touched[id] ?? modules.available.includes(id)));
    const changes = moduleChanges(modules, wanted);
    const command = modulesCommand(changes).join('\n');
    const isUpdating = updater?.isUpdating ?? false;
    const plural = `${kind}s`;

    return (
        <MovableModal
            modalName={`MANAGE ${plural.toUpperCase()}`}
            isVisible
            onClose={onClose}
            centered
            initialSize={{ w: 520, h: 420 }}
            header={<AppstoreAddOutlined />}
            footer={[
                updater && (
                    <Tooltip key="update" zIndex={1200} title={command && !isUpdating ? blockedReason : null}>
                        <Button
                            type="primary"
                            loading={isUpdating}
                            disabled={!isUpdating && (!command || !!blockedReason)}
                            onClick={() => void updater.update(changes)}
                            style={command && !blockedReason || isUpdating ? { backgroundColor: ACCENT, borderColor: ACCENT, color: UI_TEXT_ON_ACCENT } : undefined}
                        >
                            Update
                        </Button>
                    </Tooltip>
                ),
                <Button
                    key="close"
                    onClick={onClose}
                    style={{ backgroundColor: UI_COLOR_TRANSPARENT, borderColor: UI_BORDER_SOFT, color: UI_TEXT_PRIMARY_ON_DARK }}
                >
                    Close
                </Button>,
            ]}
        >
            {updater?.running ? <ModuleUpdateProgress change={updater.running} label={label} /> : <Space orientation="vertical" style={{ width: '100%' }} size="middle">
                {updater && updater.problem.length > 0 && (
                    <Text role="alert" style={{ color: UI_ERROR, whiteSpace: 'pre-line' }}>{updater.problem.join('\n')}</Text>
                )}
                <CopyableCommand command={`lucy list ${plural}`} />
                {modules.supported.length === 0 && <Text style={{ color: UI_TEXT_SUBTLE }}>Lucy did not send its list of supported {plural}.</Text>}
                <div style={TWO_COLUMNS}>
                    {modules.supported.map((id) => {
                        const box = (
                            <ChamferCheckbox
                                checked={wanted.has(id)}
                                disabled={isUpdating || id in locked}
                                label={label(id)}
                                onChange={(checked) => setTouched((current) => ({ ...current, [id]: checked }))}
                            />
                        );
                        const size = sizes[id];
                        const hint = [descriptions[id], ...(size ? sizeDetails(size, moduleLabel) : []), locked[id]].filter(Boolean);
                        return (
                            <Tooltip key={id} zIndex={1200} title={hint.length ? hint.map((line) => <div key={line}>{line}</div>) : null}>
                                <div style={NAME_THEN_SIZE}>
                                    {box}
                                    {size && <Text style={{ color: UI_TEXT_SUBTLE, fontSize: 12 }}>{moduleSizeLabel(size)}</Text>}
                                </div>
                            </Tooltip>
                        );
                    })}
                </div>
                {createCommand && (
                    <div>
                        <Text style={{ color: UI_TEXT_SUBTLE }}>Add your own {kind}</Text>
                        <CopyableCommand command={createCommand} />
                    </div>
                )}
                {!updater && command && (
                    <>
                        <CopyableCommand command={command} />
                        <Text style={{ color: UI_TEXT_SUBTLE }}>Run this in your terminal.</Text>
                    </>
                )}
            </Space>}
        </MovableModal>
    );
}
