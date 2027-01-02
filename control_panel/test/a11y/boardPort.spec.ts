/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { expect, test, type Page } from '@playwright/test';
import { ROBOT_URDF, ROS_TOPICS } from '../fixtures/backendReplies.ts';
import { openState } from './states.ts';

test.skip(({ viewport }) => (viewport?.width ?? 0) < 1000, 'the mouse check runs on the desktop viewport');

const PORT = '/dev/cu.usbmodem5A7A0163721';
const ARM = { serial: '5A7A016372', port: PORT, open: true, role: 'follower', preset: 'active', state: 'match' };
/** The usual robot with a small servo board, narrower than its tag, for a head. */
const ROBOT = {
    urdf: ROBOT_URDF.replace('<box size="0.2 0.2 0.2"/></geometry>', '<box size="0.08 0.08 0.08"/></geometry><material name="board"><color rgba="0 0.5 0 1"/></material>'),
    topics: { ...ROS_TOPICS, '/lucy/calibration/status': { data: JSON.stringify({ phase: 'idle', arms: [ARM] }) } },
};

const tagOf = (page: Page) => page.locator('.board-port-tag');

/** Moves the mouse over the 3D view until it meets the board, and returns where it is. */
async function hoverBoard(page: Page) {
    const view = (await page.locator('canvas').first().boundingBox())!;
    for (let y = view.y + 10; y < view.y + view.height; y += 12) {
        for (let x = view.x + view.width * 0.35; x < view.x + view.width * 0.65; x += 12) {
            await page.mouse.move(x, y);
            if (await tagOf(page).count()) return { x, y };
        }
    }
    throw new Error('the mouse never met the board');
}

test('the mouse reaches the Copy button of the board port', async ({ page, context }) => {
    await context.grantPermissions(['clipboard-read', 'clipboard-write']);
    await openState(page, { id: 'board-port.connected.default', route: '/', connection: 'connected', theme: 'default', robot: ROBOT });
    const mouse = await hoverBoard(page);
    const label = (await tagOf(page).locator('.copy-label').boundingBox())!;
    const row = label.y + label.height / 2;
    // Over the board to the row of the tag, then along it.
    await page.mouse.move(mouse.x, row, { steps: 10 });
    await page.mouse.move(label.x + label.width / 2, row, { steps: 15 });
    await expect(tagOf(page)).toBeVisible();
    await page.mouse.down();
    await page.mouse.up();
    await expect(tagOf(page)).toContainText('Copied');
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(PORT);
    await page.mouse.move(1, 1);
    await expect(tagOf(page)).toHaveCount(0);
});
