/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const LOOPBACK = /^(localhost|127\..*|\[::1\])$/;

export const phoneAddress = ({ hostname, origin }: Pick<Location, 'hostname' | 'origin'>) =>
    (LOOPBACK.test(hostname) ? null : origin);
