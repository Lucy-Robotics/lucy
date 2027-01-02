/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { LaunchMenuButton } from './LaunchMenuButton.tsx';
import { groupBackends, type BackendTags } from '../../Utils/backendGroups.ts';
import { backendLabel, backendSwitchMenu, type RefusedBackends } from '../../Utils/backendSwitchMenu.ts';

interface BackendMenuButtonProps {
    /** Empty while no backend is chosen. */
    backend: string;
    backends: string[];
    tags?: BackendTags;
    switchingTo: string | null;
    isLoading?: boolean;
    blockedReason: string | null;
    onSelect: (backend: string) => void;
    onManage?: () => void;
    refused?: RefusedBackends;
    newBackends?: string[];
    onSeen?: (backend: string) => void;
}

export const BackendMenuButton = ({ backend, backends, switchingTo, isLoading, blockedReason, onSelect, onManage, refused, newBackends = [], onSeen, tags }: BackendMenuButtonProps) => (
    <LaunchMenuButton
        kind="Backend"
        name={backendLabel(switchingTo ?? backend)}
        menu={groupBackends(backendSwitchMenu(switchingTo ?? backend, backends, onSelect, onManage, refused, newBackends, onSeen), tags)}
        hasNew={newBackends.length > 0}
        isLoading={isLoading}
        blockedReason={blockedReason}
    />
);
