/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState } from 'react';
import Icon from '@ant-design/icons';
import { useLocation, useNavigate } from 'react-router-dom';
import type { ControlPage, PanelModule } from '@panel/features/panelModules.ts';
import { MovableModal } from '@panel/Components/MovableModal.tsx';
import { ControllerPage, fillTheScreen } from './ControllerPage.tsx';
import { useDualSenseDevice } from './dualsense/index.ts';
import { GamepadSettings } from './GamepadSettings.tsx';
import { CONTROLLER_PATH } from './phoneAddress.ts';
import { usePauseDrive } from './settingsOpen.ts';
import { DRIVING_REASON, useJointDrive } from './useJointDrive.ts';
import { readBrowserGamepad } from './useBrowserGamepad.ts';
import { useGamepadStatus } from './useGamepadStatus.ts';
import { useMedia } from './useMedia.ts';
import { WheelDrive } from './WheelDrive.tsx';

const GamepadSvg = () => (
    <svg viewBox="0 0 24 24" width="1em" height="1em" fill="none" stroke="currentColor"
        strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d="M7 6h10a5 5 0 0 1 5 5l.6 5.4a2.3 2.3 0 0 1-4.1 1.6L16 15H8l-2.5 3a2.3 2.3 0 0 1-4.1-1.6L2 11a5 5 0 0 1 5-5z" />
        <path d="M6 10.5h4M8 8.5v4M15.5 9.5h.01M17.5 11.5h.01" />
    </svg>
);

function useWindow(page: ControlPage) {
    const status = useGamepadStatus();
    const [open, setOpen] = useState(false);
    const { pathname, state: from } = useLocation();
    const isController = pathname === CONTROLLER_PATH;
    const navigate = useNavigate();
    const isPhone = useMedia('(pointer: coarse)');
    const openController = () => {
        fillTheScreen().catch(() => {});
        setOpen(false);
        navigate(CONTROLLER_PATH, { state: 'window' });
    };

    usePauseDrive(open || isController);
    const { device } = useDualSenseDevice();
    const { driving, fine } = useJointDrive(page, status, open || isController);
    const pad = { joints: page.joints, isSending: page.isSending, fine };

    return {
        drivingReason: driving ? DRIVING_REASON : undefined,
        railItem: {
            key: 'gamepad',
            icon: <Icon component={GamepadSvg} />,
            label: 'Gamepad: buttons and live view',
            caption: 'GAMEPAD',
            onClick: () => (isPhone && !readBrowserGamepad() ? openController() : setOpen((shown) => !shown)),
            active: open,
            disabled: !status?.actions.length && !open,
            disabledReason: status ? 'This robot has no gamepad controls' : 'The gamepad node is not running: start Core',
        },
        window: (
            <>
                {device && <device.ControlLight device={device.hid} inControl={page.isSending} />}
                {isController && <ControllerPage {...pad} status={status} onClose={() => { setOpen(from === 'window'); navigate('/'); }} />}
                <MovableModal
                    modalName="GAMEPAD"
                    isVisible={open}
                    onClose={() => setOpen(false)}
                    initialSize={{ w: 1200, h: 600 }}
                    contentPadding={16}
                    centered
                >
                    {open && <GamepadSettings status={status} pad={pad} onPhone={isPhone ? openController : undefined} />}
                </MovableModal>
            </>
        ),
    };
}

export default { useWindow, controlPath: CONTROLLER_PATH, components: { wheel_drive: WheelDrive } } satisfies PanelModule;
