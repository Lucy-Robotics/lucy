/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** A tool center point the robot declares in its URDF: `<lucy_tcp name="gripper" link="tcp"/>` under `<robot>`. */
export interface RobotTcp {
    name: string;
    link: string;
}

const TCP_TAG = 'lucy_tcp';

export function robotTcps(robotNode: Element | null | undefined): RobotTcp[] {
    return Array.from(robotNode?.children ?? []).flatMap((child) => {
        const link = child.nodeName.toLowerCase() === TCP_TAG ? child.getAttribute('link') : null;
        return link ? [{ name: child.getAttribute('name') || link, link }] : [];
    });
}
