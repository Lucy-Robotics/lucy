/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo, useState, useSyncExternalStore } from 'react';
import { message } from 'antd';
import type { Vector3 } from 'three';
import type { ControlPage, ModuleWindow, PanelModule } from '@panel/features/panelModules.ts';
import type { JointConstraint } from '@panel/features/jointConstraint.ts';
import { CONTROL_OFF_HINT } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import { RobotDescriptionHandler } from '@panel/Services/ros/handlers/RobotDescription.handler.ts';
import { robotTcps } from '@panel/Utils/robotTcps.ts';
import { chainTo, endOf, type Chain } from './chain.ts';
import { LockedPoint } from './LockedPoint.tsx';
import { TcpLockOutlined } from './TcpLockIcon.tsx';

/** Past this, something else moved the arm: an overheated servo let go, for example. */
const LOST_M = 0.005;

const subscribeToUrdf = (onChange: () => void) => RobotDescriptionHandler.getInstance().subscribe(onChange);
const currentUrdf = () => RobotDescriptionHandler.getInstance().urdf;

interface Tcp {
    link: string;
    chain: Chain;
}

function tcpOf(urdf: string | null): Tcp | null {
    if (!urdf) return null;
    const robot = new DOMParser().parseFromString(urdf, 'text/xml').documentElement;
    const tcp = robotTcps(robot).at(0);
    const chain = tcp ? chainTo(robot, tcp.link) : null;
    return tcp && chain ? { link: tcp.link, chain } : null;
}

interface Lock {
    tcp: Tcp;
    point: Vector3;
    constraint: JointConstraint;
}

function lockAt(tcp: Tcp, joints: ControlPage['joints']): Lock {
    const point = endOf(tcp.chain, Object.fromEntries(joints.map(({ name, currentValue }) => [name, currentValue])));
    return {
        tcp,
        point,
        constraint: {
            reason: 'The TCP is locked',
            heldLinkFor: (name) => (tcp.chain.some((joint) => joint.name === name) ? tcp.link : ''),
            blockedMessage: (name) => `TCP locked: ${joints.find((joint) => joint.name === name)?.displayName ?? name} cannot go further`,
        },
    };
}

/** TCP LOCK: the tool stays where it is, the other joints follow the one the user moves. */
function useWindow({ isSending, joints }: ControlPage): ModuleWindow {
    const urdf = useSyncExternalStore(subscribeToUrdf, currentUrdf);
    const tcp = useMemo(() => tcpOf(urdf), [urdf]);
    const [lock, setLock] = useState<Lock | null>(null);
    const held = isSending && lock?.tcp === tcp ? lock : null;

    useEffect(() => {
        if (lock && !held) setLock(null);
    }, [lock, held]);

    useEffect(() => {
        if (!held) return;
        const pose = Object.fromEntries(joints.map(({ name, currentValue }) => [name, currentValue]));
        if (endOf(held.tcp.chain, pose).distanceTo(held.point) < LOST_M) return;
        setLock(null);
        message.warning('TCP unlocked: the arm moved');
    }, [held, joints]);

    return {
        group: 'pose',
        movesJoints: true,
        hidden: !tcp || !joints.some(({ name }) => tcp.chain.some((joint) => joint.name === name)),
        railItem: {
            key: 'tcp_lock',
            icon: <TcpLockOutlined />,
            label: 'Keep the tool in place while you move the joints',
            caption: 'TCP LOCK',
            active: !!held,
            onClick: () => setLock(held || !tcp ? null : lockAt(tcp, joints)),
            disabled: !isSending,
            disabledReason: CONTROL_OFF_HINT,
        },
        window: null,
        jointConstraint: held?.constraint,
        scene: held && <LockedPoint point={held.point} />,
    };
}

export default { useWindow } satisfies PanelModule;
