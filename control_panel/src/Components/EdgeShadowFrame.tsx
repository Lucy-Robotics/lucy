/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useCallback, useContext, useEffect, useRef, useState } from 'react';
import { HeaderHeightContext } from '../contexts/HeaderHeightContext.ts';
import { hiddenEdges, sameEdges, scrollParent, viewSpan, viewTopOffset, type ScrollEdges } from './scrollEdges.ts';
import './EdgeShadowFrame.css';

const NO_EDGES: ScrollEdges = { top: false, bottom: false };

export const EdgeShadowFrame: React.FC<{ children: React.ReactNode }> = ({ children }) => {
    const frame = useRef<HTMLDivElement>(null);
    const headerHeight = useContext(HeaderHeightContext);
    const [edges, setEdges] = useState<ScrollEdges>(NO_EDGES);
    const [topOffset, setTopOffset] = useState(headerHeight);

    const measure = useCallback(() => {
        const element = frame.current;
        if (!element) return;
        const parent = scrollParent(element);
        const offset = viewTopOffset(parent !== null, headerHeight);
        const next = hiddenEdges(element.getBoundingClientRect(), viewSpan(parent, offset));
        setTopOffset((previous) => (previous === offset ? previous : offset));
        setEdges((previous) => (sameEdges(previous, next) ? previous : next));
    }, [headerHeight]);

    useEffect(() => {
        const element = frame.current;
        if (!element) return;
        measure();
        const target: EventTarget = scrollParent(element) ?? window;
        target.addEventListener('scroll', measure, { passive: true });
        window.addEventListener('resize', measure);
        const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(measure);
        observer?.observe(element);
        return () => {
            target.removeEventListener('scroll', measure);
            window.removeEventListener('resize', measure);
            observer?.disconnect();
        };
    }, [measure]);

    return (
        <div ref={frame} className="edge-shadow-frame" style={{ ['--edge-shadow-top' as string]: `${topOffset}px` }}>
            <div className="edge-shadow-frame__sticky edge-shadow-frame__sticky--top">
                <div className="edge-shadow-frame__shadow edge-shadow-frame__shadow--top" data-visible={edges.top} />
            </div>
            {children}
            <div className="edge-shadow-frame__sticky edge-shadow-frame__sticky--bottom">
                <div className="edge-shadow-frame__shadow edge-shadow-frame__shadow--bottom" data-visible={edges.bottom} />
            </div>
        </div>
    );
};
