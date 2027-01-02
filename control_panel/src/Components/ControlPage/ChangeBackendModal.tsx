/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Button, Typography } from 'antd';
import { MovableModal } from '../MovableModal.tsx';
import { backendLabel, notRunningOn } from '../../Utils/backendSwitchMenu.ts';
import { UI_BORDER_SOFT, UI_COLOR_TRANSPARENT, UI_TEXT_ON_ACCENT, UI_TEXT_PRIMARY_ON_DARK } from '../../Constants/uiTheme.ts';

const ACCENT = 'var(--color-highlight-fill, var(--color-highlight))';

interface ChangeBackendModalProps {
    robotName: string;
    from: string;
    to: string;
    onAnswer: (isAccepted: boolean) => void;
}

export const ChangeBackendModal = ({ robotName, from, to, onAnswer }: ChangeBackendModalProps) => (
    <MovableModal
        modalName={`SWITCH TO ${robotName.toUpperCase()}?`}
        isVisible
        onClose={() => onAnswer(false)}
        centered
        initialSize={{ w: 440, h: 220 }}
        footer={[
            <Button key="switch" type="primary" onClick={() => onAnswer(true)} style={{ backgroundColor: ACCENT, borderColor: ACCENT, color: UI_TEXT_ON_ACCENT }}>
                Switch to {backendLabel(to)}
            </Button>,
            <Button key="cancel" onClick={() => onAnswer(false)} style={{ backgroundColor: UI_COLOR_TRANSPARENT, borderColor: UI_BORDER_SOFT, color: UI_TEXT_PRIMARY_ON_DARK }}>
                Cancel
            </Button>,
        ]}
    >
        <Typography.Text style={{ color: UI_TEXT_PRIMARY_ON_DARK }}>{notRunningOn(robotName, from)}.</Typography.Text>
    </MovableModal>
);
