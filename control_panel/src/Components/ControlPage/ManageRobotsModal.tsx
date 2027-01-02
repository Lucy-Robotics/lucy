/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import { Button, Popconfirm, Space, Tooltip, Typography } from 'antd';
import { AppstoreAddOutlined, DeleteOutlined, DownOutlined } from '@ant-design/icons';
import { MovableModal } from '../MovableModal.tsx';
import { CopyableCommand } from '../CopyableCommand.tsx';
import { ModuleUpdateProgress } from './ModuleUpdateProgress.tsx';
import { backendLabel, HARDWARE_BACKEND } from '../../Utils/backendSwitchMenu.ts';
import { canHover } from '../../Utils/canHover.ts';
import { moduleLabel, supportedBackends } from '../../Utils/manageModules.ts';
import { moduleSizeLabel, sizeDetails } from '../../Utils/moduleSizes.ts';
import { modulesCommand, type ModuleChanges } from '../../Utils/modulesCommand.ts';
import { hasNoPhysics, missingModules, otherUsers, type InstalledModules, type RobotAndBackend } from '../../Utils/robotBackends.ts';
import { robotLabel, type RobotList } from '../../Utils/robotPackages.ts';
import type { ModuleUpdate } from '../../hooks/useModuleUpdate.ts';
import { UI_ERROR, UI_TEXT_SUBTLE } from '../../Constants/uiTheme.ts';

const { Text } = Typography;
const GROUPS = [
    { title: 'Simulation', has: (backend: string) => backend !== HARDWARE_BACKEND },
    { title: 'Real robot', has: (backend: string) => backend === HARDWARE_BACKEND },
];

interface ManageRobotsModalProps {
    robots: RobotList;
    installed: InstalledModules;
    running: RobotAndBackend;
    shown: string;
    asked: RobotAndBackend | null;
    updater?: ModuleUpdate;
    blockedReason: string | null;
    onInstall: (pair: RobotAndBackend, missing: string[]) => void;
    onStart?: (pair: RobotAndBackend) => void;
    onClose: () => void;
}

export function ManageRobotsModal({ robots, installed, running, shown, asked, updater, blockedReason, onInstall, onStart, onClose }: ManageRobotsModalProps) {
    const [robot, setRobot] = useState(asked?.robot ?? (shown || robots.available[0] || robots.supported[0]));
    const [areAllShown, setAreAllShown] = useState(false);
    const [command, setCommand] = useState('');
    const name = (id: string) => robotLabel(id, robots.names);
    const others = robots.supported.filter((id) => !robots.available.includes(id));
    const isListOpen = areAllShown || others.length === 0 || robots.available.length === 0 || others.includes(robot);
    const isBlocked = !!updater && !!blockedReason;

    const change = (changes: ModuleChanges) => (updater ? void updater.update(changes) : setCommand(modulesCommand(changes).join('\n')));
    const install = (pair: RobotAndBackend, missing: string[]) => (updater ? onInstall(pair, missing) : change({ add: missing, remove: [] }));

    const bin = (pair: RobotAndBackend) => {
        const users = otherUsers(pair, installed).map(name);
        return (
            <Popconfirm
                title={`Remove ${backendLabel(pair.backend)}?`}
                description={users.length > 0 ? `Used by ${new Intl.ListFormat('en').format(users)} too` : undefined}
                okText="Remove"
                onConfirm={() => change({ add: [], remove: [pair.backend] })}
            >
                <Button size="small" type="text" disabled={isBlocked} aria-label={`Remove ${backendLabel(pair.backend)}`} icon={<DeleteOutlined />} />
            </Popconfirm>
        );
    };

    const state = (backend: string) => {
        const pair = { robot, backend };
        const label = backendLabel(backend);
        const missing = missingModules(pair, installed);
        if (!missing) {
            return (
                <Tooltip title={`No ${label} files for this robot`} trigger={canHover ? ['hover', 'focus'] : ['click']}>
                    <span className="module-state is-refused" tabIndex={0}>Not supported</span>
                </Tooltip>
            );
        }
        if (missing.length > 0) {
            const size = installed.sizes[backend]?.robots?.[robot];
            return (
                <>
                    {size && (
                        <Tooltip title={sizeDetails(size, moduleLabel).map((line) => <div key={line}>{line}</div>)}>
                            <span className="module-size">{moduleSizeLabel(size)}</span>
                        </Tooltip>
                    )}
                    <Tooltip title={isBlocked ? blockedReason : null}>
                        <Button size="small" disabled={isBlocked} aria-label={`Install ${label}`} onClick={() => install(pair, missing)}>Install</Button>
                    </Tooltip>
                </>
            );
        }
        if (running.robot === robot && running.backend === backend) return <span className="module-state is-running">Running</span>;
        const wasJustInstalled = updater?.isDone && asked?.robot === robot && asked.backend === backend;
        return (
            <>
                {wasJustInstalled && onStart && backend !== HARDWARE_BACKEND
                    ? <Button size="small" type="primary" disabled={isBlocked} onClick={() => onStart(pair)}>{robot === shown || !shown ? `Start ${label}` : `Start ${name(robot)} on ${label}`}</Button>
                    : <span className="module-state">Ready</span>}
                {!hasNoPhysics(backend, installed) && backend !== running.backend && bin(pair)}
            </>
        );
    };

    const canRemove = robots.available.includes(robot) && robots.supported.includes(robot) && robot !== running.robot;
    return (
        <MovableModal
            modalName="ROBOTS AND BACKENDS"
            isVisible
            onClose={onClose}
            centered
            initialSize={{ w: 560, h: 420 }}
            header={<AppstoreAddOutlined />}
            footer={[
                !updater?.isUpdating && canRemove && (
                    <Popconfirm key="remove" title={`Remove ${name(robot)}?`} okText="Remove" onConfirm={() => change({ add: [], remove: [robot] })}>
                        <Button danger disabled={isBlocked} style={{ marginRight: 'auto' }}>Remove {name(robot)}</Button>
                    </Popconfirm>
                ),
                updater?.stop && <Button key="stop" onClick={updater.stop}>Stop</Button>,
                <Button key="close" onClick={onClose}>Close</Button>,
            ]}
        >
            {updater?.running ? <ModuleUpdateProgress change={updater.running} label={(id) => robots.names[id] ?? moduleLabel(id)} /> : (
                <Space orientation="vertical" style={{ width: '100%' }} size="middle">
                    {updater && updater.problem.length > 0 && (
                        <Text role="alert" className="module-problem" style={{ color: UI_ERROR }}>{updater.problem.join('\n')}</Text>
                    )}
                    <div className="robot-choices" role="group" aria-label="Robot">
                        {[...robots.available, ...(isListOpen ? others : [])].map((id) => (
                            <Button key={id} aria-pressed={id === robot} className={others.includes(id) ? 'is-missing' : undefined} onClick={() => setRobot(id)}>{name(id)}</Button>
                        ))}
                        {!isListOpen && <Button onClick={() => setAreAllShown(true)}>Other robots <DownOutlined /></Button>}
                    </div>
                    {GROUPS.map(({ title, has }) => (
                        <div key={title} role="group" aria-label={title}>
                            <div className="module-group">{title}</div>
                            {supportedBackends(installed.backends).filter(has).map((backend) => (
                                <div key={backend} className="module-row" data-backend={backend}>
                                    <span className="module-name">{backendLabel(backend)}{hasNoPhysics(backend, installed) && <span className="module-size"> (no physics)</span>}</span>
                                    {state(backend)}
                                </div>
                            ))}
                        </div>
                    ))}
                    {isListOpen && (
                        <div>
                            <Text style={{ color: UI_TEXT_SUBTLE }}>Add your own robot</Text>
                            <CopyableCommand command="lucy new robot my_arm" />
                        </div>
                    )}
                    {command && (
                        <>
                            <CopyableCommand command={command} />
                            <Text style={{ color: UI_TEXT_SUBTLE }}>Run this in your terminal.</Text>
                        </>
                    )}
                </Space>
            )}
        </MovableModal>
    );
}
