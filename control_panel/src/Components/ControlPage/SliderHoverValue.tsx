/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';

/** Where a click would send the slider: the rail lit from the handle to the cursor, the value above. */
export const SliderHoverValue: React.FC<{ from: number; to: number; children: string }> = ({ from, to, children }) => (
  <div className="slider-hover-value" aria-hidden style={{ '--from': `${from * 100}cqw`, '--to': `${to * 100}cqw` } as React.CSSProperties}>
    <span className="ant-tooltip-inner">{children}</span>
  </div>
);
