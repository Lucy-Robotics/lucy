import { test } from 'node:test';
import assert from 'node:assert/strict';
import { act, render, waitFor } from './react-harness.ts';

const React = await import('react');
const { PanelHostSetting } = await import('../src/Components/PanelHostSetting.tsx');

function answer(reply: (init?: RequestInit) => Response) {
    globalThis.fetch = (async (_url: unknown, init?: RequestInit) => reply(init)) as typeof fetch;
}

test('the setting is hidden when the API does not answer', async () => {
    answer(() => new Response('', { status: 404 }));
    const view = await render(React.createElement(PanelHostSetting));
    assert.equal(view.container.textContent, '');
    await view.unmount();
});

test('a typed address is sent to the API and becomes the saved one', async () => {
    const sent: string[] = [];
    answer((init) => {
        if (init?.method !== 'PUT') return Response.json({ host: '127.0.0.1' });
        sent.push(String(init.body));
        return new Response(null, { status: 204 });
    });
    const view = await render(React.createElement(PanelHostSetting));
    assert.ok(await waitFor(() => view.container.querySelector('input') !== null));
    const input = view.container.querySelector('input') as HTMLInputElement;
    const button = view.container.querySelector('button') as HTMLButtonElement;
    assert.equal(input.value, '127.0.0.1');
    assert.ok(button.disabled);

    const setValue = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value')?.set;
    await act(async () => {
        setValue?.call(input, '0.0.0.0');
        input.dispatchEvent(new window.Event('input', { bubbles: true }));
    });
    assert.ok(!button.disabled);
    await act(async () => button.click());

    assert.deepEqual(sent, ['{"host":"0.0.0.0"}']);
    assert.ok(await waitFor(() => button.disabled));
    await view.unmount();
});
