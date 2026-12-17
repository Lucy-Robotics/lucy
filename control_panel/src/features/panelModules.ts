/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { ComponentType, ReactNode } from 'react';
import type { URDFRobot } from 'urdf-loader';
import type { RailItem } from '../Components/ControlPage/CommandRail.tsx';
import type { JointControlState } from '../Constants/robotTypes.ts';

/** What the control page lends to a module's window. Joint limits and arbitration stay in the page. */
export interface ControlPage {
    /** Control Robot is ON: this client drives the robot. */
    isSending: boolean;
    /** The joints, with `currentValue` and the measured `actualValue` in joint radians. */
    joints: JointControlState[];
    /** Sets the sliders to a pose in joint radians, clamped to the servo travel; the page publishes them. */
    loadPose: (joints: Record<string, number>, categoryOrder?: string[]) => void;
    /** Publishes a pose in joint radians at once; does nothing while Control Robot is OFF. */
    publishPose: (joints: Record<string, number>, durationMs?: number) => void;
    /** Sets a joint to a fraction (0 to 1) of its range; does nothing while Control Robot is OFF. */
    moveJointFraction: (fraction: number, jointName: string) => void;
}

export interface ModuleWindow {
    railItem: RailItem;
    window: ReactNode;
    /** Rail group of the button: the window group unless 'pose'. */
    group?: 'pose';
    /** Mobile layout: a panel above the 3D viewer. */
    mobilePanel?: ReactNode;
    /** The 3D viewer shows the Hands ghost setting instead of the usual one. */
    handsOn?: boolean;
    /** Set while this module moves the robot: why the joint sliders are locked meanwhile. */
    drivingReason?: string;
}

/** A page of its own: a route and its header navigation button, after CONTROL. */
export interface ModulePage {
    path: string;
    label: string;
    icon: ReactNode;
    /** Lazy, so the page loads only when opened. */
    component: ComponentType;
    removeScrollbars: boolean;
    loadingLabel: string;
    loadingDetail: string;
}

export type ArmLookRole = 'leader';

export interface ArmLook {
    model: URDFRobot;
    triggerJoint: string | null;
}

/** Default export of `modules/addons/<name>/panel/index.tsx`. */
export interface PanelModule {
    /**
     * Hook for the control page: a command rail button and the window it toggles.
     * Runs on every render of the page, also while the robot is disconnected or loading.
     */
    useWindow?: (page: ControlPage) => ModuleWindow;
    page?: ModulePage;
    /** How an arm with this role looks: a copy of the robot model with its own parts. */
    armLooks?: Partial<Record<ArmLookRole, (robot: URDFRobot) => Promise<ArmLook | null>>>;
}

// A missing module folder is simply not in the build. Core never imports a module any other way.
const MODULES = Object.values(import.meta.glob<PanelModule>(
    '../../../modules/addons/*/panel/index.tsx',
    { eager: true, import: 'default' },
));

const WINDOW_MODULES = MODULES.filter((module): module is Required<Pick<PanelModule, 'useWindow'>> => !!module.useWindow);

export const MODULE_PAGES = MODULES.flatMap(({ page }) => page ?? []);

export function armLookBuilder(role: ArmLookRole) {
    return MODULES.find((module) => module.armLooks?.[role])?.armLooks?.[role];
}

export function useModuleWindows(page: ControlPage) {
    return WINDOW_MODULES.map((module) => module.useWindow(page));
}

