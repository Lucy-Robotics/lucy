/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { expect, test } from '@playwright/test';
import { ROBOT_URDF, ROS_TOPICS } from '../fixtures/backendReplies.ts';
import { openState } from './states.ts';

test.skip(({ viewport }) => (viewport?.width ?? 0) < 1000, 'the mouse check runs on the desktop viewport');

/** The usual robot with the lower limit whose text is the longest. */
const ROBOT = { urdf: ROBOT_URDF.replace('lower="-1"', 'lower="-1.8132"'), topics: ROS_TOPICS };

for (const [unit, showDegrees, text] of [['degrees', 'true', '-103.9°'], ['radians', 'false', '-1.813 rad']]) {
    test(`the value over the left end of a joint slider is not cut off, in ${unit}`, async ({ page }) => {
        await page.addInitScript((value) => localStorage.setItem('showDegreesEnabled', value), showDegrees);
        await openState(page, { id: `slider-hover.${unit}`, route: '/', connection: 'connected', theme: 'default', robot: ROBOT });
        await page.getByRole('button', { name: 'Control Robot' }).click();
        const card = page.locator('.joint-control-card').first();
        await expect(card.locator('.ant-slider-disabled')).toHaveCount(0);
        const rail = (await card.locator('.ant-slider-rail').boundingBox())!;
        await page.mouse.move(rail.x + 0.2, rail.y + rail.height / 2);
        const value = card.locator('.slider-hover-value > span');
        await expect(value).toHaveText(text);
        const [box, clip] = [(await value.boundingBox())!, (await card.boundingBox())!];
        expect(box.x, 'left edge of the value, inside the card that clips it').toBeGreaterThan(clip.x);
        await page.mouse.move(rail.x + rail.width * 0.75, rail.y + rail.height / 2);
        await expect.poll(async () => {
            const moved = (await value.boundingBox())!;
            return Math.abs(moved.x + moved.width / 2 - rail.x - rail.width * 0.75);
        }, 'px between the value and the cursor').toBeLessThan(1);
    });
}
