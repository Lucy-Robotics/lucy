/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { act } from './react-harness.ts';

export async function chooseOption(container: Element, label: string, option: string) {
    const select = container.querySelector(`input[aria-label="${label}"]`)?.closest('.ant-select');
    assert.ok(select, `${label} is shown`);
    await act(async () => {
        select.querySelector('.ant-select-selector')?.dispatchEvent(new window.MouseEvent('mousedown', { bubbles: true }));
    });
    const item = [...document.querySelectorAll('.ant-select-item-option')].find((o) => o.textContent === option);
    assert.ok(item, `${option} is offered`);
    await act(async () => {
        item.dispatchEvent(new window.MouseEvent('click', { bubbles: true }));
    });
}
