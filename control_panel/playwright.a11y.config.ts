/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import fs from 'node:fs';
import { defineConfig } from '@playwright/test';
import { AUTH_PORT, AUTH_USERNAME, PORT } from './test/a11y/servers.ts';

/*
 * Accessibility scan of the production build (WCAG 2.2 AA): axe, keyboard and
 * reflow checks. The tests fake every backend socket (test/a11y/fakeBackend.ts).
 */

// Every addon panel, whatever .lucy/installed.json says on this machine.
const MODULES = fs.readdirSync('../modules/addons')
    .filter((id) => fs.existsSync(`../modules/addons/${id}/panel/index.tsx`))
    .join(',');

const server = (outDir: string, port: number, env: Record<string, string> = {}) => ({
    command: `npx vite build --outDir ${outDir} --emptyOutDir --logLevel warn && npx vite preview --outDir ${outDir} --port ${port} --strictPort`,
    port,
    reuseExistingServer: false,
    timeout: 300_000,
    env: { LUCY_PANEL_MODULES: MODULES, VITE_LOCAL_USERNAME: '', VITE_LOCAL_PASSWORD: '', VITE_ENABLE_LOGS: '', ...env },
});

export default defineConfig({
    testDir: 'test/a11y',
    testMatch: '*.spec.ts',
    fullyParallel: true,
    forbidOnly: !!process.env.CI,
    retries: process.env.CI ? 1 : 0,
    reporter: [
        ['list'],
        ['./test/a11y/reporter.ts'],
        ...(process.env.CI ? [['html', { open: 'never' }] as const] : []),
    ],
    use: {
        baseURL: `http://localhost:${PORT}`,
        // Playwright's Chromium needs a glibc distribution: elsewhere (NixOS), point this at a system Chromium.
        launchOptions: process.env.A11Y_BROWSER_PATH ? { executablePath: process.env.A11Y_BROWSER_PATH } : {},
        reducedMotion: 'reduce',
        trace: 'retain-on-failure',
    },
    projects: [
        { name: 'desktop', use: { viewport: { width: 1440, height: 900 } } },
        // SC 1.4.10: 320 CSS px wide, a 1280 px window at 400 % zoom.
        { name: 'reflow', use: { viewport: { width: 320, height: 256 } } },
    ],
    webServer: [
        server('dist-a11y', PORT),
        // VITE_LOCAL_PASSWORD is the MD5 of "a11y".
        server('dist-a11y-auth', AUTH_PORT, { VITE_LOCAL_USERNAME: AUTH_USERNAME, VITE_LOCAL_PASSWORD: '56bba6dc4953bc7b52ae0d48d872d5c5' }),
    ],
});
