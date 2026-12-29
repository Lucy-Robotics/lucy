/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const canHover = typeof window !== 'undefined' && window.matchMedia?.('(hover: hover)').matches !== false;
