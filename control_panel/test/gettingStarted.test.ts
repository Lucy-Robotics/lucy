import './withoutMessageChannel.ts';
import { act, render, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { fakeRosConnection } from './fakeRosConnection.ts';
import { gettingStartedCompleted, GettingStartedModal } from '../src/Components/GettingStartedModal.tsx';

test('the guide opens once connected, stays closed after a skip, and Redo opens it again', async () => {
    const ros = fakeRosConnection();
    await ros.setConnection('disconnected');
    const page = await render(React.createElement(GettingStartedModal));
    const skip = () => [...document.querySelectorAll('button')].find(({ textContent }) => /skip/i.test(textContent!));
    assert.equal(skip(), undefined);
    await ros.setConnection('connected');
    assert.ok(await waitFor(() => !!skip()));
    await act(async () => skip()!.click());
    assert.ok(await waitFor(() => !skip()));
    assert.equal(localStorage.getItem('gettingStartedCompleted'), 'true');
    await act(async () => gettingStartedCompleted.set(false));
    assert.ok(await waitFor(() => !!skip()));
    await page.unmount();
    await ros.setConnection('disconnected');
});
