/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useEffect, useRef, useState } from 'react';
import { Button, Modal, Spin, Typography, message } from 'antd';
import { useCloseOnRosDisconnect } from '../../../hooks/useCloseOnRosDisconnect.ts';
import { CalibrationHandler } from '../../../Services/ros/handlers/Calibration.handler.ts';
import { nextFindStep, pluggedSerials, type FindStep } from './findFollower.ts';
import type { ArmRole } from './armCards.ts';

const { Text } = Typography;

export const FindFollowerModal: React.FC<{ open: boolean; onClose: () => void; role?: ArmRole }> = ({
    open,
    onClose,
    role = 'follower',
}) => {
    const other = role === 'leader' ? 'follower' : 'leader';
    const [find, setFind] = useState<FindStep>({ step: 'unplug' });
    const [selecting, setSelecting] = useState(false);
    const [error, setError] = useState('');
    const before = useRef<string[] | null>(null);
    const ports = useRef(new Map<string, string>());
    useCloseOnRosDisconnect(open, onClose);
    const findRef = useRef(find);
    findRef.current = find;

    useEffect(() => {
        if (!open) return;
        before.current = null;
        setFind({ step: 'unplug' });
        setError('');
        return CalibrationHandler.subscribeStatus((status) => {
            const now = pluggedSerials(status);
            status.adapters.forEach((a) => a.serial && ports.current.set(a.serial, a.port));
            if (before.current === null) {
                before.current = now;
                return;
            }
            const current = findRef.current;
            if (current.step === 'replug' && now.includes(current.serial)) {
                void select(current.serial);
                return;
            }
            setFind(nextFindStep(before.current, current, now));
        });
    }, [open]);

    const select = async (serial: string) => {
        if (selecting) return;
        setSelecting(true);
        try {
            const result = await CalibrationHandler.command(role === 'leader' ? 'assign_leader' : 'select_adapter', serial);
            if (!result.success) throw new Error(result.message || result.error);
            message.success({ content: `Saved ${ports.current.get(serial) ?? serial} as the ${role} port`, key: 'arm-port' });
            onClose();
        } catch (e) {
            setError(e instanceof Error ? e.message : String(e));
        } finally {
            setSelecting(false);
        }
    };

    const retry = () => {
        before.current = null;
        setFind({ step: 'unplug' });
        setError('');
    };

    return (
        <Modal open={open} title={`Find the ${role}`} onCancel={onClose} footer={null} destroyOnHidden>
            {error ? (
                <>
                    <Text type="danger">Not selected: {error}</Text>
                    <div><Button onClick={retry}>Try again</Button></div>
                </>
            ) : find.step === 'too_many' ? (
                <>
                    <Text>Several arms were unplugged. Plug them all back in, then unplug only the {role}.</Text>
                    <div><Button onClick={retry}>Try again</Button></div>
                </>
            ) : find.step === 'replug' ? (
                <Text>
                    <Spin size="small" /> Found it: <Text code>{ports.current.get(find.serial) ?? find.serial}</Text>. Plug the {role} back in.
                </Text>
            ) : (
                <Text>
                    <Spin size="small" /> Unplug the {role}&apos;s USB cable. Leave the {other} plugged in.
                </Text>
            )}
        </Modal>
    );
};
