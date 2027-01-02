/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const CONTROLLER_PATH = '/controller';
const LOOPBACK = /^(localhost|127\..*|\[::1\])$/;

export const phoneAddress = ({ hostname, origin }: Pick<Location, 'hostname' | 'origin'>) =>
    (LOOPBACK.test(hostname) ? null : `${origin}${CONTROLLER_PATH}`);
