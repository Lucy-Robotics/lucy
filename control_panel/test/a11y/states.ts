/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { Page } from '@playwright/test';
import { INSTANCE_API_PORT } from '../fixtures/backendReplies.ts';
import { fakeBackend, type Connection, type FakeRobot } from './fakeBackend.ts';
import { AUTH_PORT } from './servers.ts';

/** What the scans open: a page, the backend it sees, a theme and maybe an open dialog. */
export interface State {
    /** Stable name, part of every baseline fingerprint: renaming one re-baselines it. */
    id: string;
    route: string;
    connection: Connection;
    /** Another robot than the usual emulated one. */
    robot?: FakeRobot;
    theme: string;
    /** Leaves the control tour open, as on a first visit. */
    firstVisit?: boolean;
    scope?: string;
    /** Opens the login build instead of the usual one. */
    login?: boolean;
    /** Brings the page to the state to scan, after it loaded. */
    open?: (page: Page) => Promise<void>;
}

/**
 * Every page of the header navigation. Addon pages belong here too: the
 * "every navigation target is scanned" test fails when one is missing.
 */
export const PAGES = ['/', '/robot-configuration', '/sensors', '/gamepad'];

const MAIN_THEMES = ['default', 'lucy-light'];
const CVD_THEMES = ['cvd-protanopia', 'cvd-deuteranopia', 'cvd-tritanopia', 'cvd-achromatopsia'];

const name = (route: string) => (route === '/' ? 'control' : route.slice(1));

/** The panel's windows: antd dialogs and its own movable windows (which carry no dialog role). */
export const DIALOG = '[role=dialog], .lucy-movable-modal';

export const settingsButton = (page: Page) => page.locator('button:has(.anticon-setting)').first();

const openSettings = async (page: Page) => {
    await settingsButton(page).click();
    await page.locator(DIALOG).first().waitFor();
};

const TOUR = '.control-tour';
const atTourStep = (title: string) => (page: Page) => page.locator(DIALOG).getByRole('heading', { name: title }).waitFor();

export const STATES: State[] = [
    ...PAGES.flatMap((route) => (['idle', 'connected'] as const).flatMap((connection) => MAIN_THEMES.map((theme) => (
        { id: `${name(route)}.${connection}.${theme}`, route, connection, theme }
    )))),
    ...CVD_THEMES.map((theme) => ({ id: `control.connected.${theme}`, route: '/', connection: 'connected' as const, theme })),
    { id: 'control.unreachable.default', route: '/', connection: 'unreachable', theme: 'default' },
    ...MAIN_THEMES.map((theme) => ({
        id: `closed.${theme}`, route: '/', connection: 'closing' as const, theme,
        open: (page: Page) => page.getByText('LUCY IS STOPPED').waitFor(),
    })),
    { id: 'not-found.idle.default', route: '/does-not-exist', connection: 'idle', theme: 'default' },
    {
        id: 'getting-started.connected.default', route: '/', connection: 'connected', theme: 'default',
        open: async (page) => {
            await page.evaluate(() => window.dispatchEvent(new Event('openGettingStarted')));
            await page.locator(DIALOG).first().waitFor();
        },
    },
    { id: 'tour-robot.idle.default', route: '/', connection: 'idle', theme: 'default', firstVisit: true, scope: TOUR, open: atTourStep('Choose a robot') },
    ...MAIN_THEMES.map((theme) => ({
        id: `tour-control.connected.${theme}`, route: '/', connection: 'connected' as const, theme, firstVisit: true, scope: TOUR, open: atTourStep('Take control'),
    })),
    {
        id: 'tour-move.connected.default', route: '/', connection: 'connected', theme: 'default', firstVisit: true, scope: TOUR,
        open: async (page) => {
            await page.locator('.control-toggle').press('Enter');
            await atTourStep('Move a joint')(page);
        },
    },
    { id: 'settings.connected.default', route: '/', connection: 'connected', theme: 'default', open: openSettings },
    {
        id: 'themes.connected.default', route: '/', connection: 'connected', theme: 'default',
        open: async (page) => {
            await openSettings(page);
            await page.getByRole('button', { name: /Configure Themes/i }).click();
            await page.locator(DIALOG).nth(1).waitFor();
        },
    },
    ...MAIN_THEMES.map((theme) => ({ id: `login.${theme}`, route: '/', connection: 'idle' as const, theme, login: true })),
];

/** The same states for the keyboard checks: dialogs are walked from the page that opens them. */
export const PAGE_STATES = STATES.filter((state) => !state.open && !state.firstVisit && state.theme === 'default');

/** Fakes the backend, seeds the stored settings, then opens and settles the state. */
export async function openState(page: Page, state: State) {
    let onInstanceBridge = () => {};
    const instanceBridge = new Promise<void>((resolve) => { onInstanceBridge = resolve; });
    await fakeBackend(page, state.connection, (line) => {
        if (line.startsWith(`/api-port/${INSTANCE_API_PORT}/ros >`)) onInstanceBridge();
    }, state.robot);
    await page.addInitScript(({ theme, firstVisit }) => {
        localStorage.setItem('lucy_active_theme_id', theme);
        localStorage.setItem('lucy_custom_theme_enabled', 'true');
        if (!firstVisit) localStorage.setItem('gettingStartedCompleted', 'true');
    }, { theme: state.theme, firstVisit: !!state.firstVisit });
    await page.goto(state.login ? `http://localhost:${AUTH_PORT}${state.route}` : state.route);
    // The header shows the ROS bridge client count once the bridge is up.
    if (state.connection === 'connected' && !state.login) {
        await instanceBridge;
        await page.locator('.header-status-box').filter({ hasText: /\d/ }).waitFor({ timeout: 15_000 });
    }
    await settle(page);
    if (state.open) {
        await state.open(page);
        await settle(page);
    }
}

/**
 * Waits for fonts, lazy pages and the backend round trips, and stops animations.
 * Without a backend the panel keeps probing and may keep its loader: both waits are bounded.
 */
export async function settle(page: Page) {
    await page.waitForLoadState('networkidle', { timeout: 5_000 }).catch(() => undefined);
    await page.evaluate(() => document.fonts.ready);
    await page.locator('.lucy-loader').first().waitFor({ state: 'detached', timeout: 5_000 }).catch(() => undefined);
    await page.addStyleTag({
        // The dotted page grid is decoration: axe would leave all text over it undecided.
        content: `*, *::before, *::after { animation-duration: 0s !important; animation-delay: 0s !important; transition: none !important; caret-color: transparent !important; }
            .lucy-grid-bg, .ant-layout.lucy-grid-bg { background-image: none !important; }`,
    });
    // Robot state, stack status and service answers arrive over the fake sockets: wait
    // until the page stops changing, so a loaded machine scans the same page as an idle one.
    await page.evaluate(() => new Promise<void>((resolve) => {
        const QUIET_MS = 400;
        const deadline = setTimeout(done, 10_000);
        let timer = setTimeout(done, QUIET_MS);
        const observer = new MutationObserver(() => {
            clearTimeout(timer);
            timer = setTimeout(done, QUIET_MS);
        });
        observer.observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
        function done() {
            observer.disconnect();
            clearTimeout(timer);
            clearTimeout(deadline);
            resolve();
        }
    }));
}
