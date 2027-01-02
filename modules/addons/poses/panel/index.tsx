/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import { message } from 'antd';
import { StopOutlined } from '@ant-design/icons';
import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';
import { CONTROL_OFF_HINT } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import { ManagePosesModal } from './ManagePosesModal.tsx';
import { PoseOutlined } from './PoseIcon.tsx';
import { SERVO_POSE_HINT } from './poses.ts';
import { isJointAnglePose } from './poseUnits.ts';
import { storageService, type SavedAnimation, type SavedPose } from './storage.service.ts';

const BASE_ANIMATION_INTERVAL = 1000;
export const PLAYING_REASON = 'An animation moves the robot: stop it to use the sliders';

function useWindow({ isSending, joints, loadPose, publishPose, drivingReasons }: ControlPage) {
    const [isVisible, setIsVisible] = useState(false);
    const [isAnimating, setIsAnimating] = useState(false);
    const animationTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

    const handleStopAnimation = useCallback(() => {
        if (animationTimeoutRef.current) {
            clearTimeout(animationTimeoutRef.current);
        }
        setIsAnimating(false);
        message.info('Animation stopped');
    }, []);

    // An animation must not outlive our control: the toggle can go OFF on its own
    // when another client takes over.
    useEffect(() => {
        if (!isSending && isAnimating) {
            handleStopAnimation();
        }
    }, [isSending, isAnimating, handleStopAnimation]);

    const handlePlayAnimation = async (animation: SavedAnimation) => {
        // Playback drives the sliders, which only reach the robot while we publish.
        if (!isSending) {
            message.info(CONTROL_OFF_HINT);
            return;
        }
        const busyReason = drivingReasons.find((reason) => reason !== PLAYING_REASON);
        if (busyReason) {
            message.info(busyReason);
            return;
        }
        if (isAnimating) {
            handleStopAnimation();
        }

        setIsAnimating(true);
        message.success(`Playing animation: "${animation.name}"`);

        const poses = (await Promise.all(
            animation.poseIds.map(id => storageService.loadPose(id))
        )).filter((p): p is SavedPose => p !== null);

        if (poses.length < animation.poseIds.length) {
            message.error('Some poses in the animation could not be found.');
            setIsAnimating(false);
            return;
        }
        if (!poses.every(isJointAnglePose)) {
            message.error(SERVO_POSE_HINT);
            setIsAnimating(false);
            return;
        }

        let currentIndex = 0;
        let completedLoops = 0;
        const playNextFrame = () => {
            const { joints: poseJoints } = poses[currentIndex];
            loadPose(poseJoints);
            // A slow render can delay the periodic publish past this pose's turn.
            publishPose(poseJoints);
            currentIndex++;

            if (currentIndex >= poses.length) {
                completedLoops++;
                const hasMoreLoops = animation.loop
                    && (animation.loopCount === 0 || completedLoops < animation.loopCount);
                if (hasMoreLoops) {
                    currentIndex = 0;
                } else {
                    setIsAnimating(false);
                    message.success('Animation finished');
                    return;
                }
            }

            animationTimeoutRef.current = setTimeout(
                playNextFrame,
                BASE_ANIMATION_INTERVAL / animation.speed
            );
        };

        playNextFrame();
    };

    return {
        group: 'pose' as const,
        drivingReason: isAnimating ? PLAYING_REASON : undefined,
        railItem: isAnimating ? {
            key: 'stop',
            icon: <StopOutlined />,
            label: 'Stop animation',
            caption: 'STOP',
            onClick: handleStopAnimation,
            danger: true,
        } : {
            key: 'poses',
            icon: <PoseOutlined />,
            label: 'Manage poses & animations',
            caption: 'POSES',
            onClick: () => setIsVisible(shown => !shown),
            active: isVisible,
        },
        window: (
            <ManagePosesModal
                joints={joints}
                controlEnabled={isSending}
                onLoadPose={loadPose}
                onPlayAnimation={handlePlayAnimation}
                isAnimating={isAnimating}
                onStopAnimation={handleStopAnimation}
                isVisible={isVisible}
                onVisibleChange={setIsVisible}
                showTrigger={false}
            />
        ),
    };
}

export default { useWindow } satisfies PanelModule;
