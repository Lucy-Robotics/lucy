/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const ANDROID_APP = 'LucyAndroid';

export const canAddModules = (): boolean => !navigator.userAgent.includes(ANDROID_APP);
