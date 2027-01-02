/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export type TourStep = 'robot' | 'control' | 'move' | 'release' | 'switch-backend' | 'switch-robot' | 'done';

export interface TourFacts {
    hasRobot: boolean;
    hasSliders: boolean;
    isControlling: boolean;
    hasControlled: boolean;
    hasMoved: boolean;
    hasReleased: boolean;
    hasTriedBackends: boolean;
    hasTriedRobots: boolean;
}

export const NUMBERED_STEPS: TourStep[] = ['robot', 'control', 'move', 'release', 'switch-backend', 'switch-robot'];

export const isSwitchStep = (step: TourStep) => step === 'switch-backend' || step === 'switch-robot';

export interface StepContent {
    title: string;
    text?: string;
}

export const TOUR_CONTENT: Record<TourStep, StepContent> = {
    robot: { title: 'Choose a robot', text: 'New here? Pick a simulated backend: nothing real moves.' },
    control: { title: 'Take control', text: 'One person drives the robot at a time.' },
    move: { title: 'Move a joint', text: 'Drag the slider: the robot follows.' },
    release: { title: 'Release control', text: 'The robot is free for someone else.' },
    'switch-backend': { title: 'Switch backend', text: 'Run the same robot in a simulator, or for real.' },
    'switch-robot': { title: 'Switch robot', text: 'Lucy restarts with the robot you pick.' },
    done: { title: 'You are ready' },
};

export const ONLY_CHOICE_TEXT: Partial<Record<TourStep, string>> = {
    'switch-backend': 'You have one backend: Manage backends, in this menu, adds others.',
    'switch-robot': 'You have one robot: Manage robots, in this menu, adds others.',
};

export function tourStep(facts: TourFacts): TourStep {
    const { hasRobot, hasSliders, isControlling, hasControlled, hasMoved } = facts;
    if (!hasRobot) return 'robot';
    const hasTriedJoints = hasMoved || !hasSliders;
    const hasReleased = facts.hasReleased || (!isControlling && hasControlled && hasTriedJoints);
    if (!hasReleased) {
        if (!isControlling) return 'control';
        return hasTriedJoints ? 'release' : 'move';
    }
    if (!facts.hasTriedBackends) return 'switch-backend';
    return facts.hasTriedRobots ? 'done' : 'switch-robot';
}
