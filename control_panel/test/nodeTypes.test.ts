import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (path: string) => readFileSync(new URL(path, import.meta.url), 'utf8');

test('the Node types are those of the Node that CI runs the panel with', () => {
    const { devDependencies } = JSON.parse(read('../package.json')) as { devDependencies: Record<string, string> };
    const ciVersions = [...read('../../.github/workflows/ci.yml').matchAll(/node-version: (\d+)/g)].map(([, major]) => major);
    assert.ok(ciVersions.length > 0);
    const typesMajor = devDependencies['@types/node'].match(/\d+/)?.[0];
    for (const major of ciVersions) assert.equal(typesMajor, major);
});
