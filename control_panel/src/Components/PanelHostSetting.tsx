/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useState } from 'react';
import { AutoComplete, Button, Form, Space, message } from 'antd';
import { InfoCircleOutlined } from '@ant-design/icons';
import { readPanelHost, savePanelHost } from '../Services/api/panelHost.ts';

const HOSTS = [
    { value: '127.0.0.1', label: '127.0.0.1 (this device only)' },
    { value: '0.0.0.0', label: '0.0.0.0 (every network)' },
];

export const PanelHostSetting: React.FC = () => {
    const [saved, setSaved] = useState<string | null>(null);
    const [host, setHost] = useState('');

    useEffect(() => {
        void readPanelHost().then((current) => {
            setSaved(current);
            setHost(current ?? '');
        });
    }, []);

    if (saved === null) return null;

    const save = async () => {
        try {
            await savePanelHost(host.trim());
            setSaved(host.trim());
            message.success('Saved. Restart Lucy to apply it');
        } catch (error) {
            message.error((error as Error).message);
        }
    };

    return (
        <Form.Item
            label="Open the panel on"
            extra="On a network, anyone connected to it can take control of the robot. Applies when Lucy restarts."
            tooltip={{
                title: 'Pick an address, or type one of this device to open the panel on that network only.',
                icon: <InfoCircleOutlined />,
                zIndex: 1100,
            }}
        >
            <Space.Compact style={{ width: '100%' }}>
                <AutoComplete
                    aria-label="Open the panel on"
                    options={HOSTS}
                    value={host}
                    onChange={setHost}
                    styles={{ popup: { root: { zIndex: 1100 } } }}
                    style={{ width: '100%' }}
                />
                <Button onClick={() => void save()} disabled={host.trim() === saved}>
                    Save
                </Button>
            </Space.Compact>
        </Form.Item>
    );
};
