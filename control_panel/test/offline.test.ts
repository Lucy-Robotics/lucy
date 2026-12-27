import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('the page loads nothing from the internet, a robot may have none', () => {
    const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
    assert.doesNotMatch(page, /https?:\/\//);
});
