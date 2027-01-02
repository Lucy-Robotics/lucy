/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { MenuProps } from 'antd';

type MenuItems = NonNullable<MenuProps['items']>;

export type BackendTags = Record<string, string[]>;

const group = (label: string, children: MenuItems) =>
    (children.length > 0 ? [{ type: 'group' as const, key: label, label, role: 'group', 'aria-label': label, children }] : []);

export function groupBackends(menu: MenuProps, tags?: BackendTags): MenuProps {
    if (!tags || !menu.items) return menu;
    const tagsOf = (item: MenuItems[number]) => tags[String(item?.key)];
    const backends = menu.items.filter(tagsOf);
    const simulated = backends.filter((item) => tagsOf(item).includes('simulation'));
    const items = [
        ...group('Simulation', simulated.map((item) => (tagsOf(item).includes('no-physics') ? { ...item, extra: '(no physics)' } as typeof item : item))),
        ...group('Real robot', backends.filter((item) => !simulated.includes(item))),
        ...menu.items.filter((item) => !backends.includes(item)),
    ];
    return { ...menu, items };
}
