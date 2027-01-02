/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { expect, test, type Page } from '@playwright/test';
import { ROBOT_URDF, ROS_TOPICS } from '../fixtures/backendReplies.ts';
import { openState } from './states.ts';

test.skip(({ viewport }) => (viewport?.width ?? 0) < 1000, 'the mouse check runs on the desktop viewport');

/** The usual robot with the lower limit whose text is the longest. */
const ROBOT = { urdf: ROBOT_URDF.replace('lower="-1"', 'lower="-1.8132"'), topics: ROS_TOPICS };

/** Takes control of the robot, so that the slider of its first joint can be moved. */
async function openFirstJoint(page: Page, id: string) {
    await openState(page, { id, route: '/', connection: 'connected', theme: 'default', robot: ROBOT });
    await page.getByRole('button', { name: 'Control Robot' }).click();
    const card = page.locator('.joint-control-card').first();
    await expect(card.locator('.ant-slider-disabled')).toHaveCount(0);
    const rail = (await card.locator('.ant-slider-rail').boundingBox())!;
    return { card, rail };
}

for (const [unit, showDegrees, text] of [['degrees', 'true', '-103.9°'], ['radians', 'false', '-1.813 rad']]) {
    test(`the value over the left end of a joint slider is not cut off, in ${unit}`, async ({ page }) => {
        await page.addInitScript((value) => localStorage.setItem('showDegreesEnabled', value), showDegrees);
        const { card, rail } = await openFirstJoint(page, `slider-hover.${unit}`);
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

test('the value over a joint slider follows the cursor without delay', async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'no-preference' });
    const { card, rail } = await openFirstJoint(page, 'slider-hover.motion');
    // Give the page back the transitions that settle() stops, slow enough to see any of them.
    await page.evaluate(() => {
        const stops = [...document.querySelectorAll('style')].filter((style) => style.textContent?.includes('transition: none !important; caret-color'));
        if (stops.length === 0) throw new Error('the style of settle() was not found');
        stops.forEach((style) => style.remove());
        document.documentElement.style.setProperty('--motion-fast', '60s');
    });
    const value = card.locator('.slider-hover-value > span');
    const y = rail.y + rail.height / 2;
    await page.mouse.move(rail.x + rail.width * 0.4, y);
    const before = (await value.textContent())!;
    await page.mouse.move(rail.x + rail.width * 0.75, y);
    await expect(value).not.toHaveText(before);
    const box = (await value.boundingBox())!;
    expect(Math.abs(box.x + box.width / 2 - rail.x - rail.width * 0.75), 'px between the value and the cursor').toBeLessThan(1);
});

test('the Actual marker right under the handle opens its tooltip from its whole zone', async ({ page }) => {
    const { card } = await openFirstJoint(page, 'slider-hover.actual');
    const marker = (await card.getByRole('img', { name: /^Actual:/ }).boundingBox())!;
    const handle = (await card.locator('.ant-slider-handle').boundingBox())!;
    const x = marker.x + marker.width / 2;
    expect(Math.abs(handle.x + handle.width / 2 - x), 'px between the handle and the marker').toBeLessThan(1);
    const tooltip = page.locator('.ant-tooltip:not(.ant-tooltip-hidden)', { hasText: 'Actual:' });
    for (const y of [1, marker.height / 2, marker.height - 1]) {
        await page.mouse.move(x, handle.y - 60);
        await expect(tooltip).toHaveCount(0);
        await page.mouse.move(x, marker.y + y);
        await expect(tooltip, `${y} px below the top of the marker`).toHaveCount(1);
    }
});

test('arrow keys that come faster than the page never turn it black', async ({ page }) => {
    const { card, rail } = await openFirstJoint(page, 'slider-hover.fast-keys');
    await page.mouse.click(rail.x + rail.width * 0.3, rail.y + rail.height / 2);
    const box = card.locator('.ant-input-number-input');
    const before = Number(await box.inputValue());
    const keyboard = await page.context().newCDPSession(page);
    const arrow = { key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39, nativeVirtualKeyCode: 39 };
    await Promise.all(Array.from({ length: 300 }, () => ['rawKeyDown', 'keyUp'] as const).flat()
        .map((type) => keyboard.send('Input.dispatchKeyEvent', { type, ...arrow })));
    await expect(box).toHaveValue((before + 30).toFixed(1));
});
