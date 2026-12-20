/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { sameEdges, scrollEdges, type ScrollEdges } from './scrollEdges.ts';
import './ScrollShadowBox.css';

interface Props {
    maxHeight: string | number;
    className?: string;
    children: React.ReactNode;
}

const NO_EDGES: ScrollEdges = { top: false, bottom: false };

export const ScrollShadowBox: React.FC<Props> = ({ maxHeight, className, children }) => {
    const scroller = useRef<HTMLDivElement>(null);
    const [edges, setEdges] = useState<ScrollEdges>(NO_EDGES);

    const measure = useCallback(() => {
        const element = scroller.current;
        if (!element) return;
        const next = scrollEdges(element.scrollTop, element.clientHeight, element.scrollHeight);
        setEdges((previous) => (sameEdges(previous, next) ? previous : next));
    }, []);

    useEffect(() => {
        measure();
        const element = scroller.current;
        if (!element || typeof ResizeObserver === 'undefined') return;
        const observer = new ResizeObserver(measure);
        observer.observe(element);
        if (element.firstElementChild) observer.observe(element.firstElementChild);
        return () => observer.disconnect();
    }, [measure]);

    return (
        <div className={`scroll-shadow-box ${className ?? ''}`}>
            <div className="scroll-shadow-box__shadow scroll-shadow-box__shadow--top" data-visible={edges.top} />
            <div ref={scroller} className="scroll-shadow-box__scroller" style={{ maxHeight }} onScroll={measure}>
                {children}
            </div>
            <div className="scroll-shadow-box__shadow scroll-shadow-box__shadow--bottom" data-visible={edges.bottom} />
        </div>
    );
};
