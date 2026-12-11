/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ControlPage, PanelFeature } from '@panel/features/panelFeatures.ts';
import { CONTROL_OFF_HINT } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';
import { ShuffleOutlined } from './ShuffleIcon.tsx';

/** RANDOM: every joint to a random point of its range. */
function useWindow({ isSending, joints, moveJointFraction }: ControlPage) {
    return {
        group: 'pose' as const,
        railItem: {
            key: 'random',
            icon: <ShuffleOutlined />,
            label: 'Random pose',
            caption: 'RANDOM',
            onClick: () => joints.forEach(({ name }) => moveJointFraction(Math.random(), name)),
            disabled: !isSending,
            disabledReason: CONTROL_OFF_HINT,
        },
        window: null,
    };
}

const random: PanelFeature = { useWindow };
export default random;
