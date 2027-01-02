import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const PANEL = new URL('../', import.meta.url).href;

function loadedWith(file: string, seen = new Set<string>()) {
    if (seen.has(file)) return seen;
    seen.add(file);
    for (const [, from] of readFileSync(new URL(file), 'utf8').matchAll(/^(?:import|export|\})(?! type).*?from '(\.[^']+)';/gm)) {
        loadedWith(new URL(from, file).href, seen);
    }
    return seen;
}

test('the page of another gamepad loads only the entry of the DualSense folder', () => {
    const files = [...loadedWith(`${PANEL}index.tsx`)].map((file) => file.slice(PANEL.length));
    assert.ok(files.includes('GamepadSettings.tsx'));
    assert.deepEqual(files.filter((file) => file.startsWith('dualsense/')).sort(),
        ['dualsense/DualSensePanel.tsx', 'dualsense/dualSenseDevice.ts', 'dualsense/index.ts']);
});
