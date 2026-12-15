/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, Badge, Button, Card, Descriptions, Form, Input, Popconfirm, Select, Space, Tree, Typography } from 'antd';
import type { TreeProps } from 'antd';
import {
    CaretRightOutlined,
    PauseOutlined,
    ReloadOutlined,
    SyncOutlined,
} from '@ant-design/icons';
import { LucydClient } from '../Services/lucyd/client.ts';
import {
    applyEvent,
    applyModules,
    applyStatus,
    findUnit,
    initialUnitsView,
    type UnitsView,
} from '../Services/lucyd/store.ts';
import { robotTemplateOf, startRobot, stopRobot } from '../Services/lucyd/instances.ts';
import { useRobotInstances } from '../hooks/useRobotInstances.ts';
import type { ActiveState, TimerDetail, UnitDetail } from '../Services/lucyd/types.ts';

const { Text, Paragraph } = Typography;

type DataNode = NonNullable<TreeProps['treeData']>[number];

const STATE_BADGE: Record<ActiveState, 'success' | 'processing' | 'default' | 'error' | 'warning'> = {
    inactive: 'default',
    activating: 'processing',
    active: 'success',
    deactivating: 'warning',
    failed: 'error',
};

/** Same labels as TimerDetail::fields in lucyd-proto. */
function timerFields(timer: TimerDetail, nowMs: number): [string, string][] {
    const seconds = (ms: number) => `${ms / 1000}s`;
    const fields: [string, string][] = [['starts', timer.unit]];
    if (timer.on_active_ms !== undefined) fields.push(['on active', seconds(timer.on_active_ms)]);
    if (timer.on_unit_active_ms !== undefined) fields.push(['on unit active', seconds(timer.on_unit_active_ms)]);
    if (timer.on_unit_inactive_ms !== undefined) fields.push(['on unit inactive', seconds(timer.on_unit_inactive_ms)]);
    if (timer.next_unix_ms !== undefined) fields.push(['next in', seconds(Math.max(0, timer.next_unix_ms - nowMs))]);
    return fields;
}

function dependencyItems(detail: UnitDetail): [string, string[]][] {
    const d = detail.dependencies;
    return [
        ['requires', d.requires],
        ['wants', d.wants],
        ['after', d.after],
        ['before', d.before],
        ['required by', d.required_by],
        ['wanted by', d.wanted_by],
    ];
}

export const UnitsPage: React.FC = () => {
    const clientRef = useRef<LucydClient | null>(null);
    const selectedRef = useRef<string | undefined>(undefined);
    const [view, setView] = useState<UnitsView>(initialUnitsView);
    const [selected, setSelected] = useState<string | undefined>(undefined);
    const [detail, setDetail] = useState<UnitDetail | undefined>(undefined);
    const [detailError, setDetailError] = useState<string | undefined>(undefined);
    const [busy, setBusy] = useState(false);
    const [actionError, setActionError] = useState<string | undefined>(undefined);

    const refreshList = useCallback(async (client: LucydClient) => {
        try {
            const reply = await client.request({ cmd: 'list' });
            if (reply.kind === 'modules') setView((current) => applyModules(current, reply.modules));
        } catch (error) {
            setActionError(error instanceof Error ? error.message : String(error));
        }
    }, []);

    const refreshDetail = useCallback(async (client: LucydClient, unit: string) => {
        try {
            const reply = await client.request({ cmd: 'get', unit });
            if (reply.kind === 'unit') {
                setDetail(reply.unit);
                setDetailError(undefined);
            }
        } catch (error) {
            // The list stays usable, but say why the detail is missing.
            setDetail(undefined);
            setDetailError(error instanceof Error ? error.message : String(error));
        }
    }, []);

    useEffect(() => {
        const client = new LucydClient();
        clientRef.current = client;
        client.onStatusChange((status) => {
            setView((current) => applyStatus(current, status));
            if (status === 'connected') void refreshList(client);
        });
        client.onEvent((event) => {
            setView((current) => applyEvent(current, event));
            if (event.event === 'reloaded') void refreshList(client);
            if (event.event === 'state' || event.event === 'reloaded') void robotsRefreshRef.current();
            if (event.event === 'state' && selectedRef.current) {
                void refreshDetail(client, selectedRef.current);
            }
        });
        void client.start().catch(() => undefined);
        return () => {
            client.stop();
            clientRef.current = null;
        };
    }, [refreshList, refreshDetail]);

    useEffect(() => {
        selectedRef.current = selected;
        const client = clientRef.current;
        setDetailError(undefined);
        if (selected && client) void refreshDetail(client, selected);
        else setDetail(undefined);
    }, [selected, refreshDetail]);

    // A reload can remove the selected unit: drop the selection instead of
    // showing a stale detail.
    useEffect(() => {
        if (selected && view.status === 'connected' && view.modules.length > 0 && !findUnit(view, selected)) {
            setSelected(undefined);
        }
    }, [view, selected]);

    const runAction = async (action: 'start' | 'stop' | 'restart' | 'reload') => {
        const client = clientRef.current;
        if (!client) return;
        setBusy(true);
        setActionError(undefined);
        try {
            if (action === 'reload') {
                await client.request({ cmd: 'reload' });
                await refreshList(client);
            } else {
                if (!selected) return;
                await client.request({ cmd: action, unit: selected });
                await refreshDetail(client, selected);
            }
        } catch (error) {
            setActionError(error instanceof Error ? error.message : String(error));
        } finally {
            setBusy(false);
        }
    };

    const canAct = view.status === 'connected' && Boolean(selected) && !busy;
    const selectedUnit = selected ? findUnit(view, selected) : undefined;

    // Multi-robot: running instances and the robot form. The selected instance
    // drives the ROS bridge connection (see useRobotInstances).
    const client = clientRef.current;
    const robots = useRobotInstances(client, view.status === 'connected', view.modules);
    const robotsRefreshRef = useRef(robots.refresh);
    robotsRefreshRef.current = robots.refresh;
    const [robotForm] = Form.useForm();
    const [addingRobot, setAddingRobot] = useState(false);
    const [robotError, setRobotError] = useState<string | undefined>(undefined);

    const submitRobot = async () => {
        const values = robotForm.getFieldsValue(true) as { template?: string; instance?: string; robot?: string };
        if (!client || !values.template || !values.instance || !values.robot) return;
        setRobotError(undefined);
        try {
            await startRobot(client, values.template, values.instance, values.robot);
            robotForm.resetFields();
            setAddingRobot(false);
            await robots.refresh();
            robots.select(values.instance);
        } catch (error) {
            setRobotError(error instanceof Error ? error.message : String(error));
        }
    };

    const treeData: DataNode[] = view.modules.map((module) => ({
        key: module.id,
        title: <Text strong>{module.id}</Text>,
        children: module.units.map((unit) => ({
            key: unit.name,
            title: (
                <Space size={6}>
                    <Badge status={STATE_BADGE[unit.state]} />
                    <Text>{unit.name}</Text>
                    <Text type="secondary">{unit.state}{unit.job ? ` (${unit.job})` : ''}</Text>
                </Space>
            ),
        })),
    }));

    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, padding: 16, minHeight: '100%', boxSizing: 'border-box' }}>
            {view.status !== 'connected' && (
                <Alert
                    type="warning"
                    showIcon
                    message="lucyd injoignable"
                    description="The panel cannot reach the lucyd daemon (WebSocket /lucyd). It retries on its own; start lucyd to see the units."
                />
            )}
            {view.shuttingDown && (
                <Alert type="info" showIcon message="lucyd is shutting down" />
            )}
            {actionError && (
                <Alert type="error" showIcon closable message={actionError} onClose={() => setActionError(undefined)} />
            )}

            <Space wrap>
                <Button
                    icon={<CaretRightOutlined />}
                    disabled={!canAct}
                    loading={busy}
                    onClick={() => void runAction('start')}
                >
                    Start
                </Button>
                <Popconfirm
                    title={`Stop ${selected}?`}
                    description="Units that depend on it may stop too."
                    disabled={!canAct}
                    onConfirm={() => void runAction('stop')}
                >
                    <Button icon={<PauseOutlined />} disabled={!canAct} loading={busy}>
                        Stop
                    </Button>
                </Popconfirm>
                <Popconfirm
                    title={`Restart ${selected}?`}
                    description="Units that depend on it may stop too."
                    disabled={!canAct}
                    onConfirm={() => void runAction('restart')}
                >
                    <Button icon={<SyncOutlined />} disabled={!canAct} loading={busy}>
                        Restart
                    </Button>
                </Popconfirm>
                <Button
                    icon={<ReloadOutlined />}
                    disabled={view.status !== 'connected' || busy}
                    loading={busy}
                    onClick={() => void runAction('reload')}
                >
                    Reload all
                </Button>
            </Space>

            <Card
                title="Robots (instances)"
                extra={
                    <Button size="small" onClick={() => setAddingRobot((open) => !open)}>
                        {addingRobot ? 'Close' : 'Add robot'}
                    </Button>
                }
            >
                <Space wrap>
                    <Text type="secondary">Active instance:</Text>
                    <Select
                        style={{ minWidth: 160 }}
                        placeholder="legacy rosbridge"
                        allowClear
                        value={robots.selected}
                        onChange={(value) => robots.select(value)}
                        options={robots.instances.map((entry) => ({
                            value: entry.instance,
                            label: `${entry.instance}${entry.arg ? ` (${entry.arg})` : ''}`,
                        }))}
                    />
                    <Button
                        size="small"
                        disabled={!robots.selected || !client || !robotTemplateOf(view.modules, robots.selected)}
                        onClick={async () => {
                            const instance = robots.selected!;
                            const template = robotTemplateOf(view.modules, instance);
                            if (!client) return;
                            if (!template) {
                                setRobotError(`no *.robot@${instance} unit found for this instance`);
                                return;
                            }
                            try {
                                await stopRobot(client, template, instance);
                                await robots.refresh();
                            } catch (error) {
                                setRobotError(error instanceof Error ? error.message : String(error));
                            }
                        }}
                    >
                        Stop instance
                    </Button>
                    {robots.error && <Text type="danger">{robots.error}</Text>}
                    {robotError && <Text type="danger">{robotError}</Text>}
                </Space>
                {addingRobot && (
                    <Form form={robotForm} layout="inline" style={{ marginTop: 12 }}>
                        <Form.Item name="template" label="Backend">
                            <Select
                                style={{ minWidth: 180 }}
                                placeholder="robot@ template"
                                options={robots.templates.map((entry) => ({ value: entry.template, label: entry.template }))}
                            />
                        </Form.Item>
                        <Form.Item name="instance" label="Instance" rules={[{ required: true, pattern: /^[A-Za-z0-9_-]+$/ }]}>
                            <Input placeholder="arm" style={{ width: 140 }} />
                        </Form.Item>
                        <Form.Item name="robot" label="Robot" rules={[{ required: true }]}>
                            <Select
                                style={{ minWidth: 180 }}
                                placeholder="robot module"
                                options={robots.robots.map((id) => ({ value: id, label: id }))}
                            />
                        </Form.Item>
                        <Form.Item>
                            <Button type="primary" onClick={() => void submitRobot()}>
                                Start
                            </Button>
                        </Form.Item>
                    </Form>
                )}
            </Card>

            <div style={{ display: 'flex', gap: 16, alignItems: 'flex-start', flexWrap: 'wrap' }}>
                <Card title="Modules" style={{ minWidth: 340, maxWidth: 480 }}>
                    {treeData.length === 0 ? (
                        <Text type="secondary">{view.status === 'connected' ? 'No unit.' : 'Waiting for lucyd…'}</Text>
                    ) : (
                        <Tree
                            treeData={treeData}
                            defaultExpandAll
                            selectedKeys={selected ? [selected] : []}
                            onSelect={(keys) => setSelected(keys[0] as string | undefined)}
                        />
                    )}
                </Card>

                <Card title={selected ?? 'Unit detail'} style={{ flex: 1, minWidth: 340 }}>
                    {!selected && <Text type="secondary">Select a unit to see its exec, pid, logs, dependencies and timer.</Text>}
                    {selected && !detail && !detailError && <Text type="secondary">Loading…</Text>}
                    {selected && detailError && <Alert type="error" showIcon message={detailError} />}
                    {detail && (
                        <Space direction="vertical" size={12} style={{ width: '100%' }}>
                            <Descriptions column={2} size="small" bordered>
                                <Descriptions.Item label="state">
                                    <Badge status={STATE_BADGE[detail.summary.state]} /> {detail.summary.state}
                                    {detail.summary.job ? ` (${detail.summary.job})` : ''}
                                </Descriptions.Item>
                                <Descriptions.Item label="kind">{detail.summary.kind}</Descriptions.Item>
                                <Descriptions.Item label="exec" span={2}>
                                    <Text code>{detail.exec.join(' ')}</Text>
                                </Descriptions.Item>
                                {detail.cwd && <Descriptions.Item label="cwd" span={2}>{detail.cwd}</Descriptions.Item>}
                                <Descriptions.Item label="pid">{detail.pid ?? '-'}</Descriptions.Item>
                                <Descriptions.Item label="since">
                                    {detail.since_unix_ms ? new Date(detail.since_unix_ms).toLocaleString() : '-'}
                                </Descriptions.Item>
                                <Descriptions.Item label="exit code">{detail.exit_code ?? '-'}</Descriptions.Item>
                                <Descriptions.Item label="reason">{detail.reason ?? '-'}</Descriptions.Item>
                                {detail.summary.description && (
                                    <Descriptions.Item label="description" span={2}>{detail.summary.description}</Descriptions.Item>
                                )}
                                {detail.timer && timerFields(detail.timer, Date.now()).map(([label, value]) => (
                                    <Descriptions.Item key={label} label={`timer ${label}`}>{value}</Descriptions.Item>
                                ))}
                            </Descriptions>

                            <div>
                                <Text strong>Dependencies</Text>
                                <Descriptions column={2} size="small" style={{ marginTop: 4 }}>
                                    {dependencyItems(detail).map(([label, items]) => (
                                        <Descriptions.Item key={label} label={label}>
                                            {items.length === 0 ? '-' : items.map((item) => <div key={item}><Text code>{item}</Text></div>)}
                                        </Descriptions.Item>
                                    ))}
                                </Descriptions>
                            </div>

                            <div>
                                <Text strong>Logs</Text>
                                <Paragraph style={{ marginTop: 4, marginBottom: 0 }}>
                                    <pre style={{
                                        maxHeight: 240,
                                        overflow: 'auto',
                                        background: 'rgba(128, 128, 128, 0.12)',
                                        padding: 8,
                                        margin: 0,
                                        fontSize: 12,
                                    }}>
                                        {detail.logs.length === 0 ? '(no log line yet)' : detail.logs.slice(-100).join('\n')}
                                    </pre>
                                </Paragraph>
                            </div>
                        </Space>
                    )}
                    {selected && selectedUnit && !detail && (
                        <Text type="secondary">Last known state: {selectedUnit.state}</Text>
                    )}
                </Card>
            </div>
        </div>
    );
};

export default UnitsPage;
