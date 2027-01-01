import { act, waitFor } from './react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { message } from 'antd';
import '../src/Utils/antdOnReact19.ts';

test('a message shows on the page', async () => {
    await act(async () => { message.warning('Control released: no power'); });
    assert.ok(await waitFor(() => document.body.textContent!.includes('Control released: no power')));
    await act(async () => message.destroy());
});
