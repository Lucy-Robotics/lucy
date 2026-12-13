/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import ROSLIB from 'roslib';
import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';
import { MovableModal } from '@panel/Components/MovableModal.tsx';
import { RosBridgeService } from '@panel/Services/ros/ros.service.ts';
import { subscribeTopic } from '@panel/Services/ros/subscribeTopic.ts';
import { LeaderBody, LeaderHeader } from './LeaderWindow.tsx';
import { createPoseStore, railItem, type LeaderStatus } from './railItem.tsx';

const STATUS_TOPIC = '/lucy/teleop_leader/status';
const JOINTS_TOPIC = '/lucy/teleop_leader/joints';
const ENABLE_SERVICE = '/lucy/teleop_leader/enable';

const FOLLOW_STEP_MS = 50;
const SOFT_START_MS = 1500;

function useTopic<T>(
    name: string,
    messageType: string,
    active: boolean,
    onMessage: (msg: T) => void,
    latched = false,
) {
    const handler = useRef(onMessage);
    handler.current = onMessage;
    useEffect(() => {
        if (!active) return;
        return subscribeTopic<T>(name, messageType, (msg) => handler.current(msg), { latched });
    }, [name, messageType, active, latched]);
}

function setNodeEnabled(enabled: boolean) {
    const ros = RosBridgeService.getInstance().rosConnection;
    if (!ros) return;
    new ROSLIB.Service({ ros, name: ENABLE_SERVICE, serviceType: 'std_srvs/srv/SetBool' })
        .callService(new ROSLIB.ServiceRequest({ data: enabled }), () => {}, () => {});
}

function useWindow({ isSending, publishPose }: ControlPage) {
    const [status, setStatus] = useState<LeaderStatus | null>(null);
    const [open, setOpen] = useState(false);
    const [following, setFollowing] = useState(false);
    const streamFrom = useRef(0);
    const poseStore = useMemo(createPoseStore, []);
    const [hasPose, setHasPose] = useState(false);

    useTopic<{ data: string }>(STATUS_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            setStatus(JSON.parse(msg.data) as LeaderStatus);
        } catch {
            setStatus(null);
        }
    }, true);

    useTopic<{ name: string[]; position: number[] }>(JOINTS_TOPIC, 'sensor_msgs/msg/JointState', open, (msg) => {
        const next = Object.fromEntries(msg.name.map((name, i) => [name, msg.position[i]]));
        poseStore.set(next);
        if (!hasPose) setHasPose(true);
        if (!following) {
            streamFrom.current = 0;
            return;
        }
        const now = performance.now();
        if (streamFrom.current === 0) {
            streamFrom.current = now + SOFT_START_MS;
            publishPose(next, SOFT_START_MS);
        } else if (now >= streamFrom.current) {
            publishPose(next, FOLLOW_STEP_MS);
        }
    });

    useEffect(() => setNodeEnabled(open), [open]);
    useEffect(() => () => setNodeEnabled(false), []);
    useEffect(() => {
        if (following && (!open || !isSending || !status?.reading)) setFollowing(false);
    }, [following, open, isSending, status?.reading]);


    return {
        railItem: railItem(status, open, () => setOpen((v) => !v)),
        window: (
            <MovableModal
                modalName={following ? 'LEADER: FOLLOWING' : 'LEADER'}
                header={(
                    <LeaderHeader
                        status={status}
                        isSending={isSending}
                        following={following}
                        onFollow={setFollowing}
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

const leaderTeleop: PanelModule = { useWindow };
export default leaderTeleop;
