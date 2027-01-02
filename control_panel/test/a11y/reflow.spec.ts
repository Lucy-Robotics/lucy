/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { expect, test, type Page } from '@playwright/test';
import { ownIssue, report, type Issue } from './results.ts';
import { DIALOG, openState, PAGE_STATES } from './states.ts';

/*
 * Content survives a narrow window (1.4.10), 200 % zoom (1.4.4) and wider text
 * spacing (1.4.12). Page scroll at 320 px is certain and fails; clipped text is
 * a heuristic and goes to review.
 */

/** The text spacing WCAG 1.4.12 asks content to survive. */
const TEXT_SPACING = `* { line-height: 1.5 !important; letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }
p { margin-bottom: 2em !important; }`;

/** Elements wider than the window that make the page itself scroll sideways (2D content such as the 3D view or tables excepted). */
const sidewaysOverflow = (page: Page) => page.evaluate(() => {
    const root = document.scrollingElement ?? document.documentElement;
    if (root.scrollWidth <= root.clientWidth + 1) return [];
    const exempt = 'canvas, table, pre, [role=grid], [role=img], .ant-table-wrapper';
    const scrollsOnItsOwn = (element: Element) => {
        for (let node = element.parentElement; node && node !== document.body; node = node.parentElement) {
            if (/(auto|scroll)/.test(getComputedStyle(node).overflowX)) return true;
        }
        return false;
    };
    const found: string[] = [];
    for (const element of document.body.querySelectorAll<HTMLElement>('*')) {
        if (element.closest(exempt) || !element.checkVisibility() || scrollsOnItsOwn(element)) continue;
        const { right, width } = element.getBoundingClientRect();
        if (right <= root.clientWidth + 1 || width === 0) continue;
        // Keep the outermost culprit only.
        if (element.parentElement && element.parentElement.getBoundingClientRect().right > root.clientWidth + 1) continue;
        const classes = [...element.classList].filter((name) => !name.startsWith('css-')).slice(0, 2).map((name) => `.${name}`).join('');
        found.push(`${element.tagName.toLowerCase()}${classes}`);
    }
    return found;
});

/** Text cut off by its own box: overflow hidden or clipped, or an ellipsis. */
const clippedText = (page: Page) => page.evaluate(() => {
    const found = new Set<string>();
    for (const element of document.body.querySelectorAll<HTMLElement>('*')) {
        const hasText = [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && node.textContent!.trim());
        if (!hasText || !element.checkVisibility()) continue;
        const style = getComputedStyle(element);
        const clips = /(hidden|clip)/.test(style.overflowX + style.overflowY) || style.textOverflow === 'ellipsis';
        if (!clips) continue;
        if (element.scrollWidth > element.clientWidth + 1 || element.scrollHeight > element.clientHeight + 1) {
            const classes = [...element.classList].filter((name) => !name.startsWith('css-')).slice(0, 2).map((name) => `.${name}`).join('');
            found.add(`${element.tagName.toLowerCase()}${classes}`);
        }
    }
    return [...found];
});

for (const state of PAGE_STATES) {
    test(`${state.id} reflows, zooms and takes wider text spacing`, async ({ page }, testInfo) => {
        const narrow = testInfo.project.name === 'reflow';
        if (!narrow) await page.setViewportSize({ width: 720, height: 450 }); // 1440x900 at 200 % zoom
        await openState(page, state);
        const issues: Issue[] = [];
        const toReview: Issue[] = [];
        const before = await clippedText(page);
        if (narrow) {
            issues.push(ownIssue('reflow-horizontal-scroll', '1.4.10', 'The page does not scroll sideways at 320 CSS px', await sidewaysOverflow(page)));
            toReview.push(ownIssue('reflow-clipped-text', '1.4.10', 'Text is not cut off at 320 CSS px', before));
        } else {
            toReview.push(ownIssue('reflow-zoom-clipped-text', '1.4.4', 'Text is not cut off at 200 % zoom', before));
            await page.addStyleTag({ content: TEXT_SPACING });
            const spaced = (await clippedText(page)).filter((target) => !before.includes(target));
            toReview.push(ownIssue('reflow-text-spacing', '1.4.12', 'Text is not cut off with wider letter, word and line spacing', spaced));
        }
        report(testInfo, {
            check: 'reflow', state: state.id, project: testInfo.project.name, url: page.url(),
            issues: issues.filter((issue) => issue.targets.length),
            toReview: toReview.filter((issue) => issue.targets.length),
            passed: [...issues, ...toReview].filter((issue) => !issue.targets.length).length,
        });
    });
}

test('a phone shows the whole command that adds modules', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await openState(page, { id: 'modules.phone.default', route: '/', connection: 'phone', theme: 'default' });
    await page.getByRole('button', { name: 'Manage addons' }).click();
    const dialog = page.locator(DIALOG);
    for (const addon of ['navigation', 'oak_camera', 'teleop_leader']) await dialog.getByText(addon, { exact: true }).click();
    const command = dialog.getByText('lucy add navigation oak_camera teleop_leader', { exact: true });
    await expect(command).toBeVisible();
    expect(await command.evaluate((code) => code.scrollWidth - code.clientWidth), 'px of the command cut off').toBeLessThanOrEqual(1);
});
