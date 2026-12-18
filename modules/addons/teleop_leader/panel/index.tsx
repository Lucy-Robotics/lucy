/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';
import { MovableModal } from '@panel/Components/MovableModal.tsx';
import { RobotStream } from '@panel/Services/api/robotStream.ts';
import { callRosService } from '@panel/Services/ros/callRosService.ts';
import { useTopic } from '@panel/hooks/useTopic.ts';
import { LeaderBody, LeaderHeader } from './LeaderWindow.tsx';
import { buildLeaderLook } from './leaderLook.ts';
import { createPoseStore, railItem, type LeaderStatus } from './railItem.tsx';

const STATUS_TOPIC = '/lucy/teleop_leader/status';
const JOINTS_TOPIC = '/lucy/teleop_leader/joints';
const ENABLE_SERVICE = '/lucy/teleop_leader/enable';
const DELEGATION = 'teleop_leader';


function setNodeEnabled(enabled: boolean) {
    callRosService(ENABLE_SERVICE, 'std_srvs/srv/SetBool', { data: enabled }).catch(() => {});
}

function useWindow({ isSending }: ControlPage) {
    const [status, setStatus] = useState<LeaderStatus | null>(null);
    const [open, setOpen] = useState(false);
    const poseStore = useMemo(createPoseStore, []);
    const [hasPose, setHasPose] = useState(false);

    useTopic<{ data: string }>(STATUS_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            setStatus(JSON.parse(msg.data) as LeaderStatus);
        } catch {
            setStatus(null);
        }
    }, { latched: true });

    const reading = open && !!status?.reading;
    const following = reading && isSending;

    useEffect(() => {
        if (reading) return;
        poseStore.clear();
        setHasPose(false);
    }, [reading, poseStore]);

    const [delegated, setDelegated] = useState(false);

    useTopic<{ name: string[]; position: number[] }>(JOINTS_TOPIC, 'sensor_msgs/msg/JointState', open, (msg) => {
        poseStore.set(Object.fromEntries(msg.name.map((name, i) => [name, msg.position[i]])));
        setHasPose(true);
    });

    useEffect(() => {
        if (!following) return;
        const stream = RobotStream.getInstance();
        let active = true;
        void stream.delegate(DELEGATION).then((reply) => {
            if (active) setDelegated(reply?.delegate === DELEGATION);
        });
        return () => {
            active = false;
            setDelegated(false);
            void stream.delegate(null);
        };
    }, [following]);

    // Open once, when Lucy finds a leader arm plugged in; closing it afterwards stays closed.
    const autoOpened = useRef(false);
    useEffect(() => {
        if (status?.available && !autoOpened.current) {
            autoOpened.current = true;
            setOpen(true);
        }
    }, [status?.available]);

    useEffect(() => setNodeEnabled(open), [open]);
    const nodeOffQuietly = !!status && !status.enabled && !status.problem;
    useEffect(() => {
        if (open && nodeOffQuietly) setNodeEnabled(true);
    }, [open, nodeOffQuietly]);
    useEffect(() => () => setNodeEnabled(false), []);

    return {
        railItem: railItem(status, open, () => setOpen((v) => !v)),
        drivingReason: delegated ? 'The leader arm is moving the robot: close Leader to use the sliders' : undefined,
        window: (
            <MovableModal
                modalName="LEADER"
                header={(
                    <LeaderHeader
                        status={status}
                        isSending={isSending}
                    />
                )}
                isVisible={open}
                onClose={() => setOpen(false)}
                initialPosition={{ x: 24, y: 420 }}
                initialSize={{ w: 360, h: 260 }}
                contentPadding={0}
            >
                {open && <LeaderBody status={status} store={hasPose ? poseStore : null} />}
            </MovableModal>
        ),
    };
}

const leaderTeleop: PanelModule = { useWindow, armLooks: { leader: buildLeaderLook } };
export default leaderTeleop;
