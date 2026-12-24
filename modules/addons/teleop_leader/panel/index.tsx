/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useEffect, useMemo, useRef, useState } from 'react';
import { message } from 'antd';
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
const CONTROL_STATE_TOPIC = '/lucy_control/state';
const FAST_SERVICE = '/lucy_control/fast';
const DELEGATION = 'teleop_leader';
const DISPLAY_PERIOD_MS = 33;
const FOLLOW_STEP_MS = 20;
const REACHED_RAD = 0.3;


function setBool(name: string, data: boolean) {
    return callRosService<{ success: boolean; message: string }>(name, 'std_srvs/srv/SetBool', { data });
}

const setNodeEnabled = (enabled: boolean) => {
    setBool(ENABLE_SERVICE, enabled).catch(() => {});
};

function useWindow({ isSending, joints, publishPose }: ControlPage) {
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

    const [fast, setFast] = useState(false);
    const [switchingFast, setSwitchingFast] = useState(false);
    useTopic<{ data: string }>(CONTROL_STATE_TOPIC, 'std_msgs/msg/String', open, (msg) => {
        setFast(!!(JSON.parse(msg.data) as { fast?: boolean }).fast);
    }, { latched: true });
    const switchFast = (wanted: boolean) => {
        setSwitchingFast(true);
        setBool(FAST_SERVICE, wanted)
            .then((reply) => { if (!reply.success) throw new Error(reply.message); })
            .catch((error: Error) => message.error(`Fast not changed: ${error.message}`))
            .finally(() => setSwitchingFast(false));
    };

    const holdPose = useRef<(leader: Record<string, number>) => void>(() => {});
    holdPose.current = (leader) => {
        const measured = joints.flatMap(({ name, actualValue }) => (actualValue === undefined ? [] : [[name, actualValue] as const]));
        const reached = measured.every(([name, value]) => Math.abs((leader[name] ?? value) - value) < REACHED_RAD);
        publishPose(reached ? leader : Object.fromEntries(measured));
    };

    const reading = open && !!status?.reading;
    const following = reading && isSending;
    const [delegated, setDelegated] = useState(false);

    useTopic<{ name: string[]; position: number[] }>(JOINTS_TOPIC, 'sensor_msgs/msg/JointState', open, (msg) => {
        const pose = Object.fromEntries(msg.name.map((name, i) => [name, msg.position[i]]));
        poseStore.set(pose);
        setHasPose(true);
        if (delegated) publishPose(pose, FOLLOW_STEP_MS);
    }, { throttleMs: DISPLAY_PERIOD_MS });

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
            // Read now: an unplugged leader's pose is cleared before the reply.
            const lastPose = poseStore.get() ?? {};
            void stream.delegate(null).then(() => holdPose.current(lastPose));
        };
    }, [following, poseStore]);

    useEffect(() => {
        if (reading) return;
        poseStore.clear();
        setHasPose(false);
    }, [reading, poseStore]);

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
                        fast={fast}
                        switchingFast={switchingFast}
                        onFast={switchFast}
                    />
                )}
                isVisible={open}
                onClose={() => setOpen(false)}
                initialPosition={{ x: 24, y: 420 }}
                initialSize={{ w: 440, h: 300 }}
                contentPadding={0}
            >
                {open && <LeaderBody status={status} store={hasPose ? poseStore : null} />}
            </MovableModal>
        ),
    };
}

const leaderTeleop: PanelModule = { useWindow, armLooks: { leader: buildLeaderLook } };
export default leaderTeleop;
