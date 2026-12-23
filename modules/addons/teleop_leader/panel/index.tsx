/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import ROSLIB from 'roslib';
import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';
import { MovableModal } from '@panel/Components/MovableModal.tsx';
import { RosService } from '@panel/Services/ros/ros.service.ts';
import { subscribeTopic } from '@panel/Services/ros/subscribeTopic.ts';
import { LeaderBody, LeaderHeader } from './LeaderWindow.tsx';
import { buildLeaderLook } from './leaderLook.ts';
import { createPoseStore, railItem, type LeaderStatus } from './railItem.tsx';
import { FOLLOW_STEP_MS, poseGap, softStartStepMs } from './softStart.ts';

const STATUS_TOPIC = '/lucy/teleop_leader/status';
const JOINTS_TOPIC = '/lucy/teleop_leader/joints';
const ENABLE_SERVICE = '/lucy/teleop_leader/enable';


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
    const ros = RosService.getInstance().rosConnection;
    if (!ros) return;
    new ROSLIB.Service({ ros, name: ENABLE_SERVICE, serviceType: 'std_srvs/srv/SetBool' })
        .callService(new ROSLIB.ServiceRequest({ data: enabled }), () => {}, () => {});
}

function useWindow({ isSending, joints, publishPose }: ControlPage) {
    const [status, setStatus] = useState<LeaderStatus | null>(null);
    const [open, setOpen] = useState(false);
    const streamFrom = useRef(0);
    const softStarting = useRef(true);
    const poseStore = useMemo(createPoseStore, []);
    const [hasPose, setHasPose] = useState(false);

    useTopic<{ data: string }>(STATUS_TOPIC, 'std_msgs/msg/String', true, (msg) => {
        try {
            setStatus(JSON.parse(msg.data) as LeaderStatus);
        } catch {
            setStatus(null);
        }
    }, true);

    const reading = open && !!status?.reading;
    const following = reading && isSending;

    useEffect(() => {
        if (reading) return;
        poseStore.clear();
        setHasPose(false);
    }, [reading, poseStore]);

    useTopic<{ name: string[]; position: number[] }>(JOINTS_TOPIC, 'sensor_msgs/msg/JointState', open, (msg) => {
        const next = Object.fromEntries(msg.name.map((name, i) => [name, msg.position[i]]));
        poseStore.set(next);
        setHasPose(true);
        if (!following) {
            streamFrom.current = 0;
            softStarting.current = true;
            return;
        }
        const now = performance.now();
        if (streamFrom.current === 0) streamFrom.current = now;
        if (softStarting.current) {
            // Aim at the leader's live pose at a capped speed, so a leader that moved meanwhile never makes a jump.
            const measured = Object.fromEntries(joints.map((j) => [j.name, j.actualValue]));
            const stepMs = softStartStepMs(now - streamFrom.current, poseGap(next, measured));
            softStarting.current = stepMs > FOLLOW_STEP_MS;
            publishPose(next, stepMs);
        } else {
            publishPose(next, FOLLOW_STEP_MS);
        }
    });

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
        drivingReason: following ? 'The leader arm is moving the robot: close Leader to use the sliders' : undefined,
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
