/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { message, notification } from 'antd';
import { fakeRosConnection } from './fakeRosConnection.ts';
import App from '../src/App.tsx';
import { ThemeProvider } from '../src/contexts/ThemeContext.tsx';
import { themeService } from '../src/Services/theme.service.ts';

Object.assign(globalThis, { Event: (window as unknown as { Event: typeof Event }).Event });
localStorage.setItem('gettingStartedCompleted', 'true');
Object.assign(window.HTMLCanvasElement.prototype, { getContext: () => ({ getExtension: () => null }) });

test('an open notice follows a theme change', async () => {
    const ros = fakeRosConnection();
    ros.bridge.connect = (async () => undefined) as typeof ros.bridge.connect;
    window.history.pushState(null, '', '/does-not-exist');
    const page = await render(React.createElement(ThemeProvider, null, React.createElement(App)));
    await act(async () => {
        notification.warning({ title: 'The robot needs calibration', duration: 0 });
        message.loading('Activating the preset', 0);
    });
    const notices = () => [...document.querySelectorAll('.ant-notification, .ant-message')];
    assert.ok(await waitFor(() => notices().length === 2));
    const backgrounds = () => notices().map((notice) => getComputedStyle(notice).getPropertyValue('--ant-color-bg-elevated'));
    const [before] = backgrounds();
    await act(async () => themeService.setActiveTheme('lucy-light'));
    const [after, ofMessage] = backgrounds();
    await act(async () => {
        notification.destroy();
        message.destroy();
        themeService.resetToDefault();
    });
    await page.unmount();
    assert.notEqual(after, before);
    assert.equal(ofMessage, after);
});
