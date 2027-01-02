/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useState } from 'react';
import { completeTour, isTourCompleted, TOUR_REPLAY_EVENT } from './tourCompletion.ts';
import { isSwitchStep, NUMBERED_STEPS, ONLY_CHOICE_TEXT, TOUR_CONTENT, tourStep, type TourStep } from './tourSteps.ts';

const WATCH_ROBOT_MS = 1500;

export interface ControlTourState {
    hasRobot: boolean;
    hasSliders: boolean;
    isControlling: boolean;
    jointMoves: number;
    robot: string;
    backend: string;
    robotChoices: number;
    backendChoices: number;
    isPaused: boolean;
}

interface Progress {
    hasRobotStep: boolean;
    movesAtStart: number;
    hasControlled: boolean;
    hasReleased: boolean;
    switchedFrom: { step: TourStep; choice: string } | null;
    hasTriedBackends: boolean;
    hasTriedRobots: boolean;
    isDone: boolean;
}

const startAt = (movesAtStart: number, hasControlled: boolean): Progress => (
    { hasRobotStep: false, movesAtStart, hasControlled, hasReleased: false, switchedFrom: null, hasTriedBackends: false, hasTriedRobots: false, isDone: false }
);

const passSwitch = (progress: Progress, step: TourStep): Progress => (
    step === 'switch-backend' ? { ...progress, hasTriedBackends: true } : { ...progress, hasTriedRobots: true }
);

function followSwitch(previous: Progress, step: TourStep, choice: string): Progress {
    const progress = { ...previous, hasReleased: true, hasTriedBackends: step === 'switch-robot' };
    if (!choice) return progress;
    if (previous.switchedFrom?.step !== step) return { ...progress, switchedFrom: { step, choice } };
    return previous.switchedFrom.choice === choice ? progress : passSwitch(progress, step);
}

export function useControlTour(state: ControlTourState) {
    const { hasRobot, hasSliders, isControlling, jointMoves, robot, backend, robotChoices, backendChoices, isPaused } = state;
    const [isOpen, setIsOpen] = useState(() => !isTourCompleted());
    const [progress, setProgress] = useState(() => startAt(jointMoves, false));
    const [watchedMoves, setWatchedMoves] = useState(jointMoves);

    const reached = tourStep({
        hasRobot,
        hasSliders,
        isControlling,
        hasControlled: progress.hasControlled,
        hasMoved: jointMoves > progress.movesAtStart,
        hasReleased: progress.hasReleased,
        hasTriedBackends: progress.hasTriedBackends || backendChoices === 0,
        hasTriedRobots: progress.hasTriedRobots || robotChoices === 0,
    });
    const isWatchingRobot = reached === 'release' && watchedMoves !== jointMoves;
    const step: TourStep = progress.isDone ? 'done' : isWatchingRobot ? 'move' : reached;

    useEffect(() => {
        const timer = setTimeout(() => setWatchedMoves(jointMoves), WATCH_ROBOT_MS);
        return () => clearTimeout(timer);
    }, [jointMoves]);

    useEffect(() => {
        if (isOpen && isControlling) setProgress((previous) => ({ ...previous, hasControlled: true }));
    }, [isOpen, isControlling]);

    useEffect(() => {
        if (!isOpen || isPaused) return;
        if (step === 'robot') setProgress((previous) => ({ ...previous, hasRobotStep: true }));
        if (isSwitchStep(step)) {
            setProgress((previous) => followSwitch(previous, step, step === 'switch-backend' ? backend : robot));
        }
        if (step === 'done') setProgress((previous) => ({ ...previous, isDone: true }));
    }, [isOpen, isPaused, step, robot, backend]);

    useEffect(() => {
        const replay = () => {
            setProgress(startAt(jointMoves, isControlling));
            setIsOpen(true);
        };
        window.addEventListener(TOUR_REPLAY_EVENT, replay);
        return () => window.removeEventListener(TOUR_REPLAY_EVENT, replay);
    }, [jointMoves, isControlling]);

    const close = useCallback(() => {
        completeTour();
        setIsOpen(false);
    }, []);

    const next = useCallback(() => setProgress((previous) => passSwitch(previous, step)), [step]);

    const steps = NUMBERED_STEPS.filter((entry) => (
        (entry !== 'robot' || step === 'robot' || progress.hasRobotStep)
        && (entry !== 'switch-backend' || backendChoices > 0) && (entry !== 'switch-robot' || robotChoices > 0)
    ));
    const position = step === 'done' ? null : `${steps.indexOf(step) + 1}/${steps.length}`;

    const isOnlyChoice = (step === 'switch-backend' && backendChoices === 1) || (step === 'switch-robot' && robotChoices === 1);
    const { title, text } = TOUR_CONTENT[step];
    const content = { title, text: isOnlyChoice ? ONLY_CHOICE_TEXT[step] : text };

    return { isOpen, step, content, position, next, close };
}
