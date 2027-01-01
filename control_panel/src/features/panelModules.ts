/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useState, type ComponentType, type ReactNode } from 'react';
import type { URDFRobot } from 'urdf-loader';
import type { RailItem } from '../Components/ControlPage/CommandRail.tsx';
import type { JointControlState } from '../Constants/robotTypes.ts';
import type { JointConstraint } from './jointConstraint.ts';

/** What the control page lends to a module's window. Joint limits and arbitration stay in the page. */
export interface ControlPage {
    /** Shows a warning above the 3D view for a while. */
    warn: (text: string) => void;
    /** Control Robot is ON: this client drives the robot. */
    isSending: boolean;
    /** The joints, with `currentValue`, `restValue` and the measured `actualValue` in joint radians. */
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
    /** The button comes before the others of its group, which follow the module names. */
    first?: boolean;
    /** The button moves the joints: it is locked while a module drives the robot. */
    movesJoints?: boolean;
    /** Mobile layout: a panel above the 3D viewer. */
    mobilePanel?: ReactNode;
    /** The 3D viewer shows the Hands ghost setting instead of the usual one. */
    handsOn?: boolean;
    /** Set while this module moves the robot: why the joint sliders are locked meanwhile. */
    drivingReason?: string;
    /**
     * Set while this module ties the joints together: each joint the user moves goes through it.
     * The other modules get a page whose Control Robot is OFF meanwhile. Keep the same object between renders.
     */
    jointConstraint?: JointConstraint;
    /** Drawn in the 3D viewer, in meters in the frame of the robot's root link. */
    scene?: ReactNode;
    /** The module has nothing to offer on this robot: no button. */
    hidden?: boolean;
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

/** What a robot's panel component gets: its `params` from the robot config and the control page. */
export interface RobotComponentProps {
    params: Record<string, unknown>;
    page: ControlPage;
}

export interface RobotComponent {
    type: string;
    params: Record<string, unknown>;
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
    /** Control components a robot lists under `panel_components`, by type. */
    components?: Record<string, ComponentType<RobotComponentProps>>;
}

// A missing module folder is simply not in the build. Core never imports a module any other way.
const BUILT = import.meta.glob<PanelModule>(
    '../../../modules/addons/*/panel/index.tsx',
    { eager: true, import: 'default' },
);

/** The panel of the packages holds every module and its page lists the installed ones. Vite builds only those. */
export function installedModules<T>(built: Record<string, T>, installed?: string[]): T[] {
    return Object.entries(built)
        .filter(([path]) => !installed || installed.includes(path.split('/').at(-3) ?? ''))
        .map(([, module]) => module);
}

const MODULES = installedModules(BUILT, (globalThis as { LUCY_MODULES?: string[] }).LUCY_MODULES);

/** Whether `html`, the page Lucy serves now, shows other addons than this one, or was built since. */
export function isAnotherPage(html: string): boolean {
    const installed = /LUCY_MODULES=(\[[^\]]*\])/.exec(html)?.[1];
    const served = installed ? installedModules(BUILT, JSON.parse(installed) as string[]) : MODULES;
    if (served.length !== MODULES.length || served.some((module, i) => module !== MODULES[i])) return true;
    const script = document.querySelector('script[src*="/assets/"]')?.getAttribute('src');
    return !!script && html.includes('/assets/') && !html.includes(script);
}

const WINDOW_MODULES = MODULES.filter((module): module is Required<Pick<PanelModule, 'useWindow'>> => !!module.useWindow);

export const MODULE_PAGES = MODULES.flatMap(({ page }) => page ?? []);

export function armLookBuilder(role: ArmLookRole) {
    return MODULES.find((module) => module.armLooks?.[role])?.armLooks?.[role];
}

const ignore = () => {};

/** The windows of `modules`. While one sets a `jointConstraint`, the others cannot move the joints. */
export function useWindowsOf(modules: Required<Pick<PanelModule, 'useWindow'>>[], page: ControlPage): ModuleWindow[] {
    const [holder, setHolder] = useState(-1);
    const lockedPage = { ...page, isSending: false, loadPose: ignore, publishPose: ignore, moveJointFraction: ignore };
    const windows = modules.map((module, i) => module.useWindow(holder === -1 || holder === i ? page : lockedPage));
    const nextHolder = windows.findIndex(({ jointConstraint }) => jointConstraint);
    if (nextHolder !== holder) setHolder(nextHolder);
    return windows;
}

export function useModuleWindows(page: ControlPage) {
    return useWindowsOf(WINDOW_MODULES, page);
}


export const JOINT_SLIDERS = 'joint_sliders';

export const COMPONENTS: Record<string, ComponentType<RobotComponentProps>> = {};
for (const { components } of MODULES) {
    for (const [type, component] of Object.entries(components ?? {})) {
        if (type in COMPONENTS || type === JOINT_SLIDERS) throw new Error(`Two panel modules provide the component ${type}`);
        COMPONENTS[type] = component;
    }
}

const isMap = (value: unknown): value is Record<string, unknown> =>
    typeof value === 'object' && value !== null && !Array.isArray(value);

/** The robot's `panel_components`, joint sliders when it lists none. */
export function robotComponents(doc: Record<string, unknown> | null): RobotComponent[] {
    const listed = doc?.panel_components;
    if (!Array.isArray(listed)) return [{ type: JOINT_SLIDERS, params: {} }];
    return listed.flatMap((entry) => (isMap(entry) && typeof entry.type === 'string' && entry.type.trim()
        ? [{ type: entry.type, params: isMap(entry.params) ? entry.params : {} }]
        : []));
}
