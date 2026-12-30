import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('the page has the background of the panel before its stylesheet comes', () => {
    const read = (file: string) => readFileSync(new URL(file, import.meta.url), 'utf8');
    const colour = /--color-bg: (#\w+);/.exec(read('../src/index.css'))![1];
    assert.ok(read('../index.html').includes(`background-color: var(--color-bg, ${colour})`));
});
