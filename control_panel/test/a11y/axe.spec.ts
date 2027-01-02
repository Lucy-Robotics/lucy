/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';
import type { NodeResult, Result } from 'axe-core';
import { fakeBackend } from './fakeBackend.ts';
import { criteriaOf, report, stableTarget, type Issue } from './results.ts';
import { openState, PAGES, settle, STATES } from './states.ts';

/** WCAG 2.2 level A and AA, with what 2.0 and 2.1 added. */
const WCAG_TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'];

const target = (node: NodeResult) => stableTarget(node.target.map(String).join(' >> '));

const issueOf = (result: Result, nodes: NodeResult[]): Issue => ({
    rule: result.id,
    impact: result.impact ?? null,
    help: result.help,
    helpUrl: result.helpUrl,
    criteria: criteriaOf(result.tags),
    targets: [...new Set(nodes.map(target))],
});

/** Why axe could not decide a contrast, e.g. `pseudoContent` or `bgGradient`. */
const reason = (node: NodeResult) => (node.any[0]?.data as { messageKey?: string } | undefined)?.messageKey;

/** Whether the element sits over the 3D view: axe cannot read a WebGL background. */
async function overCanvas(page: Page, node: NodeResult): Promise<boolean> {
    const selector = node.target[node.target.length - 1];
    if (typeof selector !== 'string') return false;
    return page.evaluate((css) => {
        const element = document.querySelector(css);
        if (!element) return false;
        const { left, top, width, height } = element.getBoundingClientRect();
        return document.elementsFromPoint(left + width / 2, top + height / 2).some((below) => below.tagName === 'CANVAS');
    }, selector);
}

for (const state of STATES) {
    test(`${state.id} meets WCAG 2.2 AA (axe)`, async ({ page }, testInfo) => {
        await openState(page, state);
        const scan = new AxeBuilder({ page }).withTags(WCAG_TAGS);
        const { violations, incomplete, passes } = await (state.scope ? scan.include(state.scope) : scan).analyze();

        // An undecided contrast fails like a violation, unless the text is over the 3D view or
        // a pseudo-element (the chamfer decorations) hides the background: a person decides those.
        const issues = violations.map((result) => issueOf(result, result.nodes));
        const toReview: Issue[] = [];
        for (const result of incomplete) {
            if (result.id !== 'color-contrast') {
                toReview.push(issueOf(result, result.nodes));
                continue;
            }
            const canvas: NodeResult[] = [];
            const undecided: NodeResult[] = [];
            for (const node of result.nodes) (await overCanvas(page, node) || reason(node) === 'pseudoContent' ? canvas : undecided).push(node);
            if (canvas.length) toReview.push(issueOf(result, canvas));
            if (undecided.length) issues.push({ ...issueOf(result, undecided), rule: 'color-contrast-undecided' });
        }

        report(testInfo, {
            check: 'axe', state: state.id, project: testInfo.project.name, url: page.url(),
            issues, toReview, passed: passes.length,
        });
    });
}

test('every navigation target is scanned', async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== 'desktop', 'one viewport is enough');
    await fakeBackend(page, 'idle');
    await page.addInitScript(() => localStorage.setItem('gettingStartedCompleted', 'true'));
    await page.goto('/');
    await settle(page);
    const targets = await page.locator('nav a[href]').evaluateAll((links) => links.map((link) => new URL((link as HTMLAnchorElement).href).pathname));
    expect(targets.length).toBeGreaterThan(0);
    expect(targets.filter((path) => !PAGES.includes(path)), 'Add these pages to PAGES in test/a11y/states.ts').toEqual([]);
});
