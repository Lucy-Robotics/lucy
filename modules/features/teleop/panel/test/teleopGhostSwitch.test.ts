import { act, render, renderHook } from '../../../../../control_panel/test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { useTeleopGhostVisible } from '@panel/hooks/useTeleopGhostVisible.ts';
import { TeleopGhostSwitch } from '../TeleopGhostSwitch.tsx';

test('the Hands ghost is off by default and its switch turns it on without starting a modal drag', async () => {
    let parentMouseDowns = 0;
    const visible = await renderHook(() => useTeleopGhostVisible(), {});
    assert.equal(visible.result.current, false);
    const view = await render(React.createElement('div', { onMouseDown: () => { parentMouseDowns += 1; } }, React.createElement(TeleopGhostSwitch)));
    try {
        const on = [...view.container.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'ON')!;
        on.dispatchEvent(new window.MouseEvent('mousedown', { bubbles: true }));
        assert.equal(parentMouseDowns, 0, 'pressing the switch does not drag the window it sits in');
        await act(async () => on.click());
        assert.equal(visible.result.current, true);
        assert.equal(localStorage.getItem('teleopGhostVisible'), 'true');
    } finally {
        await view.unmount();
        await visible.unmount();
    }
});
