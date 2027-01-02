/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { ReloadOutlined } from '@ant-design/icons';
import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';
import { CONTROL_OFF_HINT } from '@panel/Components/ControlPage/ReadOnlyHint.tsx';

/** RESET: every joint back to its rest position. */
function useWindow({ isSending, joints, loadPose }: ControlPage) {
    return {
        group: 'pose' as const,
        first: true,
        movesJoints: true,
        railItem: {
            key: 'reset',
            icon: <ReloadOutlined />,
            label: 'Reset all joints',
            caption: 'RESET',
            onClick: () => loadPose(Object.fromEntries(joints.map(({ name, restValue }) => [name, restValue ?? 0]))),
            disabled: !isSending,
            disabledReason: CONTROL_OFF_HINT,
        },
        window: null,
    };
}

export default { useWindow } satisfies PanelModule;
