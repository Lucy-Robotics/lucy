/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { test, type Locator, type Page } from '@playwright/test';
import { ownIssue, report, stableTarget, type Issue } from './results.ts';
import { DIALOG, openState, PAGE_STATES, settingsButton, settle, STATES } from './states.ts';

/*
 * Keyboard operation, which axe cannot see: every control is reached with Tab
 * (2.1.1), focus never gets stuck (2.1.2), shows (2.4.7) and is not hidden
 * (2.4.11), dialogs take and give back focus (2.4.3), and the composite widgets
 * answer the arrow keys (2.1.1).
 */

test.skip(({ viewport }) => (viewport?.width ?? 0) < 1000, 'keyboard checks run on the desktop viewport');
// Each control is focused and photographed twice: the control page has many.
test.describe.configure({ timeout: 120_000 });

/** Marks every element that should take keyboard focus with data-a11y-focus, and returns their selectors. */
async function markFocusable(page: Page, scope = 'body'): Promise<Record<string, string>> {
    return page.evaluate((root) => {
        const FOCUSABLE = 'a[href], button, input:not([type=hidden]), select, textarea, summary, [tabindex], [contenteditable=""], [contenteditable=true]';
        const selectorOf = (element: Element): string => {
            const parts: string[] = [];
            for (let node: Element | null = element; node && node !== document.body; node = node.parentElement) {
                if (node.id && !/\d{3,}|^:r|^rc[_-]/.test(node.id)) {
                    parts.unshift(`#${CSS.escape(node.id)}`);
                    break;
                }
                const siblings = node.parentElement ? [...node.parentElement.children].filter((other) => other.tagName === node!.tagName) : [];
                const label = node.getAttribute('aria-label');
                const tag = node.tagName.toLowerCase();
                parts.unshift(label ? `${tag}[aria-label="${label}"]` : siblings.length > 1 ? `${tag}:nth-of-type(${siblings.indexOf(node) + 1})` : tag);
            }
            return parts.join(' > ');
        };
        const found: Record<string, string> = {};
        let index = 0;
        for (const element of document.querySelector(root)!.querySelectorAll<HTMLElement>(FOCUSABLE)) {
            const disabled = (element as HTMLButtonElement).disabled || element.closest('[inert], [aria-hidden=true], fieldset[disabled]');
            const skipped = element.tabIndex < 0 || element.getAttribute('tabindex') === '-1';
            const shown = element.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
            const { width, height } = element.getBoundingClientRect();
            if (disabled || skipped || !shown || width * height === 0) continue;
            // A control inside an interactive wrapper (a link around a button) counts once.
            if (element.parentElement?.closest(FOCUSABLE) && element.parentElement.closest(FOCUSABLE)!.matches('a[href], button')) continue;
            const id = String(index++);
            element.dataset.a11yFocus = id;
            found[id] = selectorOf(element);
        }
        return found;
    }, scope);
}

const activeId = (page: Page) => page.evaluate(() => {
    let element = document.activeElement;
    while (element?.shadowRoot?.activeElement) element = element.shadowRoot.activeElement;
    const marked = element?.closest<HTMLElement>('[data-a11y-focus]');
    if (marked) return marked.dataset.a11yFocus!;
    return !element || element === document.body ? 'body' : `other:${element.tagName.toLowerCase()}`;
});

/** Whether focusing the element changes how it looks: compares it focused and blurred. */
async function focusShows(page: Page, element: Locator): Promise<boolean> {
    const box = await element.boundingBox();
    if (!box) return true;
    const margin = 6;
    const clip = { x: Math.max(0, box.x - margin), y: Math.max(0, box.y - margin), width: box.width + 2 * margin, height: box.height + 2 * margin };
    const focused = await page.screenshot({ clip, animations: 'disabled' });
    await element.evaluate((node) => (node as HTMLElement).blur());
    const blurred = await page.screenshot({ clip, animations: 'disabled' });
    await element.evaluate((node) => (node as HTMLElement).focus({ focusVisible: true } as FocusOptions));
    return !focused.equals(blurred);
}

/** Whether the focused element is at least partly in view and not entirely covered by something else. */
const focusSeen = (element: Locator) => element.evaluate((node) => {
    const rect = node.getBoundingClientRect();
    const points = [[0.5, 0.5], [0.1, 0.1], [0.9, 0.1], [0.1, 0.9], [0.9, 0.9]]
        .map(([fx, fy]) => [rect.left + rect.width * fx, rect.top + rect.height * fy])
        .filter(([x, y]) => x >= 0 && y >= 0 && x < innerWidth && y < innerHeight);
    return points.some(([x, y]) => {
        const top = document.elementFromPoint(x, y);
        return !!top && (node.contains(top) || top.contains(node));
    });
});

interface Walk {
    order: string[];
    trapped: string[];
}

/** Presses Tab until focus comes back to the first element it reached; records the order. */
async function tabThrough(page: Page, limit: number): Promise<Walk> {
    const order: string[] = [];
    for (let press = 0; press < limit; press++) {
        await page.keyboard.press('Tab');
        // The very element focused first, not its marked ancestor: a link around a button takes two stops.
        const wrapped = await page.evaluate((first) => {
            const element = document.activeElement as HTMLElement | null;
            if (first) element?.setAttribute('data-a11y-first', '');
            return !first && !!element?.hasAttribute('data-a11y-first');
        }, press === 0);
        const id = await activeId(page);
        if (wrapped || (id === 'body' && order.length)) return { order, trapped: [] };
        order.push(id);
    }
    // Never wrapped: focus cycles inside a part of the page.
    return { order, trapped: order.slice(-5) };
}

async function checkPage(page: Page): Promise<{ issues: Issue[]; toReview: Issue[]; passed: number }> {
    const focusable = await markFocusable(page);
    const ids = Object.keys(focusable);
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    const walk = await tabThrough(page, ids.length * 2 + 20);
    const reached = new Set(walk.order);

    const hidden: string[] = [];
    const covered: string[] = [];
    const backwards: string[] = [];
    let previous: { top: number; left: number } | null = null;
    for (const id of [...reached].filter((entry) => entry in focusable)) {
        const element = page.locator(`[data-a11y-focus="${id}"]`);
        await element.focus();
        if (!(await focusShows(page, element))) hidden.push(focusable[id]);
        if (!(await focusSeen(element))) covered.push(focusable[id]);
        const box = await element.boundingBox();
        // Loose reading order: focus should not jump back up more than a row.
        if (box && previous && box.y < previous.top - 48) backwards.push(focusable[id]);
        if (box) previous = { top: box.y, left: box.x };
    }

    const unreachable = ids.filter((id) => !reached.has(id)).map((id) => focusable[id]);
    const issues = [
        ownIssue('kbd-unreachable', '2.1.1', 'Every control can be reached with the Tab key', unreachable),
        ownIssue('kbd-trap', '2.1.2', 'Tab moves focus out of every part of the page', walk.trapped.map((id) => focusable[id] ?? id)),
        ownIssue('kbd-focus-invisible', '2.4.7', 'The focused control shows a visible focus indicator', hidden),
        ownIssue('kbd-focus-obscured', '2.4.11', 'The focused control is not hidden by other content', covered),
    ].filter((issue) => issue.targets.length);
    const toReview = [
        ownIssue('kbd-focus-order', '2.4.3', 'Focus order follows the reading order (focus jumped back up)', backwards),
        ...await pointerOnly(page),
    ].filter((issue) => issue.targets.length);
    return { issues, toReview, passed: 4 - issues.length };
}

/** Clickable-looking elements no key reaches: divs with a pointer cursor and no focusable part. */
async function pointerOnly(page: Page): Promise<Issue[]> {
    const targets = await page.evaluate(() => {
        const FOCUSABLE = 'a[href], button, input, select, textarea, summary, [tabindex]:not([tabindex="-1"]), label';
        const found: string[] = [];
        for (const element of document.body.querySelectorAll<HTMLElement>('*')) {
            if (getComputedStyle(element).cursor !== 'pointer' || element.matches(FOCUSABLE) || element.closest(FOCUSABLE)) continue;
            if (element.querySelector(FOCUSABLE) || element.tagName === 'CANVAS' || !element.checkVisibility()) continue;
            if (element.parentElement && getComputedStyle(element.parentElement).cursor === 'pointer') continue;
            const classes = [...element.classList].filter((name) => !name.startsWith('css-')).slice(0, 2).map((name) => `.${name}`).join('');
            found.push(`${element.tagName.toLowerCase()}${classes}`);
        }
        return found;
    });
    return [ownIssue('kbd-pointer-only', '2.1.1', 'Looks clickable (pointer cursor) but no key reaches it', targets)];
}

/** Opens the dialog with the keyboard, then checks focus moves in, stays in, Escape closes and focus returns. */
async function checkDialog(page: Page, trigger: Locator, name: string): Promise<Issue[]> {
    await trigger.focus();
    await page.keyboard.press('Enter');
    const dialog = page.locator(DIALOG).last();
    if (!(await dialog.waitFor({ timeout: 5_000 }).then(() => true, () => false))) {
        return [ownIssue('kbd-dialog-open', '2.1.1', 'Enter on the control opens its dialog', [name])];
    }
    await settle(page);
    const inside = () => dialog.evaluate((node) => node.contains(document.activeElement));
    const problems: Issue[] = [];
    if (!(await inside())) problems.push(ownIssue('kbd-dialog-focus', '2.4.3', 'Opening a dialog moves focus into it', [name]));
    let escaped = false;
    for (let press = 0; press < 40 && !escaped; press++) {
        await page.keyboard.press('Tab');
        escaped = !(await inside());
    }
    if (escaped) problems.push(ownIssue('kbd-dialog-escapes', '2.4.3', 'Tab stays inside an open modal dialog', [name]));
    await page.keyboard.press('Escape');
    const closed = await dialog.waitFor({ state: 'hidden', timeout: 2000 }).then(() => true, () => false);
    if (!closed) problems.push(ownIssue('kbd-dialog-escape', '2.1.2', 'Escape closes a dialog', [name]));
    else if (!(await trigger.evaluate((node) => node === document.activeElement || node.contains(document.activeElement)))) {
        problems.push(ownIssue('kbd-dialog-return', '2.4.3', 'Closing a dialog gives focus back to what opened it', [name]));
    }
    return problems;
}

/** Sliders, tab lists and radio groups move with the arrow keys. */
async function checkWidgets(page: Page): Promise<{ issues: Issue[]; checked: number }> {
    const failing: string[] = [];
    const widgets = await page.locator('[role=slider]:not([aria-disabled=true]), [role=tab][aria-selected=true], [role=radio][aria-checked=true]').all();
    for (const widget of widgets.slice(0, 12)) {
        if (!(await widget.isVisible())) continue;
        const describe = () => widget.evaluate((node) => ({
            value: node.getAttribute('aria-valuenow'), focused: node === document.activeElement, role: node.getAttribute('role'),
        }));
        await widget.focus();
        const before = await describe();
        if (!before.focused) {
            failing.push(stableTarget(await widget.evaluate((node) => node.outerHTML.slice(0, 80))));
            continue;
        }
        // A slider moves once the key events are over.
        const press = async (key: string) => { await page.keyboard.press(key); await page.waitForTimeout(50); };
        await press('ArrowRight');
        let after = await describe();
        if (before.role === 'slider' && after.value === before.value) {
            await press('ArrowLeft');
            after = await describe();
        }
        const moved = before.role === 'slider' ? after.value !== before.value : !after.focused;
        if (!moved) failing.push(stableTarget(await widget.evaluate((node) => node.getAttribute('aria-label') ?? node.outerHTML.slice(0, 80))));
    }
    return {
        issues: [ownIssue('kbd-widget-arrows', '2.1.1', 'Sliders, tabs and radio groups answer the arrow keys', failing)].filter((issue) => issue.targets.length),
        checked: widgets.length,
    };
}

for (const state of PAGE_STATES) {
    test(`${state.id} works with the keyboard`, async ({ page }, testInfo) => {
        await openState(page, state);
        const { issues, toReview, passed } = await checkPage(page);
        const widgets = await checkWidgets(page);
        report(testInfo, {
            check: 'keyboard', state: state.id, project: testInfo.project.name, url: page.url(),
            issues: [...issues, ...widgets.issues], toReview, passed: passed + (widgets.issues.length ? 0 : 1),
        });
    });
}

const DIALOGS = STATES.filter((state) => state.id.startsWith('settings.') || state.id.startsWith('themes.'));

for (const state of DIALOGS) {
    test(`${state.id} dialog works with the keyboard`, async ({ page }, testInfo) => {
        // Opened from the page with the keyboard, not by the state's mouse clicks.
        await openState(page, { ...state, open: undefined });
        const settings = settingsButton(page);
        let issues: Issue[];
        if (state.id.startsWith('settings.')) {
            issues = await checkDialog(page, settings, 'settings dialog');
        } else {
            await settings.click();
            await page.locator(DIALOG).first().waitFor();
            issues = await checkDialog(page, page.getByRole('button', { name: /Configure Themes/i }), 'themes dialog');
        }
        report(testInfo, {
            check: 'keyboard', state: state.id, project: testInfo.project.name, url: page.url(),
            issues, toReview: [], passed: 4 - issues.length,
        });
    });
}

test('getting-started.connected.default dialog works with the keyboard', async ({ page }, testInfo) => {
    const state = STATES.find((entry) => entry.id === 'getting-started.connected.default')!;
    await openState(page, state);
    const dialog = page.locator(DIALOG).first();
    await dialog.waitFor();
    const issues: Issue[] = [];
    if (!(await dialog.evaluate((node) => node.contains(document.activeElement)))) {
        issues.push(ownIssue('kbd-dialog-focus', '2.4.3', 'Opening a dialog moves focus into it', ['getting started dialog']));
    }
    await page.keyboard.press('Escape');
    if (!(await dialog.waitFor({ state: 'hidden', timeout: 2000 }).then(() => true, () => false))) {
        issues.push(ownIssue('kbd-dialog-escape', '2.1.2', 'Escape closes a dialog', ['getting started dialog']));
    }
    report(testInfo, {
        check: 'keyboard', state: state.id, project: testInfo.project.name, url: page.url(),
        issues, toReview: [], passed: 2 - issues.length,
    });
});

test('the control tour works with the keyboard', async ({ page }, testInfo) => {
    const state = STATES.find((entry) => entry.id === 'tour-control.connected.default')!;
    await openState(page, state);
    const dialog = page.locator(DIALOG).first();
    const issues: Issue[] = [];
    if (!(await dialog.evaluate((node) => node.contains(document.activeElement)))) {
        issues.push(ownIssue('kbd-dialog-focus', '2.4.3', 'Opening a dialog moves focus into it', ['control tour']));
    }
    const reached = new Set<string>();
    for (let press = 0; press < 4; press++) {
        await page.keyboard.press('Tab');
        reached.add(await page.evaluate(() => document.activeElement?.getAttribute('aria-label') ?? document.activeElement?.textContent ?? ''));
    }
    if ([...reached].sort().join() !== 'Control Robot,Skip tour') {
        issues.push(ownIssue('kbd-tour-reach', '2.1.1', 'Tab reaches the control of the step and the tour, not the blurred page', [...reached]));
    }
    await page.keyboard.press('Escape');
    if (!(await dialog.waitFor({ state: 'hidden', timeout: 2000 }).then(() => true, () => false))) {
        issues.push(ownIssue('kbd-dialog-escape', '2.1.2', 'Escape closes a dialog', ['control tour']));
    }
    report(testInfo, {
        check: 'keyboard', state: state.id, project: testInfo.project.name, url: page.url(),
        issues, toReview: [], passed: 3 - issues.length,
    });
});
