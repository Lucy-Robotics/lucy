/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useRef } from 'react';
import { createPortal } from 'react-dom';
import { Button, Grid } from 'antd';
import { OPEN_GETTING_STARTED_EVENT } from '../../Components/GettingStartedModal.tsx';
import { backdropPath, dialogPosition } from './tourLayout.ts';
import { isSwitchStep, type StepContent, type TourStep } from './tourSteps.ts';
import { useTourGeometry } from './useTourGeometry.ts';
import { useTourKeyboard } from './useTourKeyboard.ts';
import './controlTour.css';

interface TourDialogProps {
    step: TourStep;
    content: StepContent;
    position: string | null;
    onNext: () => void;
    onClose: () => void;
}

export function TourDialog({ step, content, position, onNext, onClose }: TourDialogProps) {
    const dialogRef = useRef<HTMLDivElement>(null);
    const { rects, viewport } = useTourGeometry(step);
    const isPhone = !Grid.useBreakpoint().md;
    const openGuide = () => {
        onClose();
        window.dispatchEvent(new Event(OPEN_GETTING_STARTED_EVENT));
    };
    useTourKeyboard(dialogRef, step, onClose);

    return createPortal(
        <>
            <div className="control-tour-backdrop" style={{ clipPath: backdropPath(rects, viewport) }} />
            <div className="control-tour" style={dialogPosition(step, rects, viewport, isPhone)}>
                <div
                    ref={dialogRef}
                    className="chamfer-box control-tour-dialog"
                    role="dialog"
                    aria-labelledby="control-tour-title"
                    tabIndex={-1}
                >
                    <div aria-live="polite">
                        <div className="control-tour-heading">
                            <h2 id="control-tour-title">{content.title}</h2>
                            {position && <span>{position}</span>}
                        </div>
                        {content.text && <p>{content.text}</p>}
                    </div>
                    <div className="control-tour-actions">
                        {step === 'done' ? (
                            <>
                                <Button onClick={openGuide}>Read getting started</Button>
                                <Button type="primary" onClick={onClose}>Finish</Button>
                            </>
                        ) : (
                            <>
                                <Button onClick={onClose}>Skip tour</Button>
                                {isSwitchStep(step) && <Button type="primary" onClick={onNext}>Next</Button>}
                            </>
                        )}
                    </div>
                </div>
            </div>
        </>,
        document.body,
    );
}
