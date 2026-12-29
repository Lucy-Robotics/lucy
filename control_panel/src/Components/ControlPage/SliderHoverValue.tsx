/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';

/** Where a click would send the slider: a line under the cursor, its value above. */
export const SliderHoverValue: React.FC<{ fraction: number; children: string }> = ({ fraction, children }) => (
  <div className="slider-hover-value" aria-hidden style={{ '--at': `${fraction * 100}%` } as React.CSSProperties}>
    <span>{children}</span>
  </div>
);
