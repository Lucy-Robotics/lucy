import { test } from 'node:test';
import assert from 'node:assert/strict';
import { render } from './react-harness.ts';

const React = await import('react');
const { AndroidAppLinks } = await import('../src/Components/AndroidAppLinks.tsx');

async function linksSeenBy(userAgent: string): Promise<(string | null)[]> {
    Object.defineProperty(navigator, 'userAgent', { value: userAgent, configurable: true });
    const view = await render(React.createElement(AndroidAppLinks));
    const links = [...view.container.querySelectorAll('a')].map((link) => link.getAttribute('href'));
    await view.unmount();
    return links;
}

test('the Android app shows its privacy policy and its licenses', async () => {
    assert.deepEqual(await linksSeenBy('Mozilla/5.0 (Linux; Android 16; Pixel 7; wv) LucyAndroid'), [
        'https://lucy-robotics.com/privacy/android',
        '/licenses/',
    ]);
});

test('another browser shows neither', async () => {
    assert.deepEqual(await linksSeenBy('Mozilla/5.0 (X11; Linux x86_64)'), []);
});
