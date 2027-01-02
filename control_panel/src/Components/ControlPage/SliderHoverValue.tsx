/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';

/** The bubble of a slider, and the rail lit from the handle to the place where a click would send it. */
export const SliderHoverValue: React.FC<{ from: number; to: number; children: string }> = ({ from, to, children }) => (
  <div className={to < from ? 'slider-hover-value slider-hover-back' : 'slider-hover-value'} aria-hidden style={{ '--from': `${from * 100}cqw`, '--to': `${to * 100}cqw` } as React.CSSProperties}>
    <span className="ant-tooltip-container value-bubble">{children}</span>
  </div>
);
