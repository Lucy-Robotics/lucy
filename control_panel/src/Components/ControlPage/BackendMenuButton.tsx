/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { LaunchMenuButton } from './LaunchMenuButton.tsx';
import { backendLabel, backendSwitchMenu } from '../../Utils/backendSwitchMenu.ts';

interface BackendMenuButtonProps {
    /** Empty while no backend is chosen. */
    backend: string;
    backends: string[];
    switchingTo: string | null;
    isLoading?: boolean;
    blockedReason: string | null;
    onSelect: (backend: string) => void;
    onManage?: () => void;
}

export const BackendMenuButton = ({ backend, backends, switchingTo, isLoading, blockedReason, onSelect, onManage }: BackendMenuButtonProps) => (
    <LaunchMenuButton
        kind="Backend"
        name={backendLabel(switchingTo ?? backend)}
        menu={backendSwitchMenu(backend, backends, onSelect, onManage)}
        isLoading={isLoading}
        blockedReason={blockedReason}
    />
);
