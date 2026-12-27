import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

test('the page loads nothing from the internet, a robot may have none', () => {
    const page = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
    assert.doesNotMatch(page, /https?:\/\//);
});

test('each font ships with its licence, as the Open Font License asks', () => {
    const { dependencies } = JSON.parse(readFileSync(new URL('../package.json', import.meta.url), 'utf8')) as { dependencies: Record<string, string> };
    const fonts = Object.keys(dependencies).filter((name) => name.startsWith('@fontsource/')).map((name) => name.split('/')[1]);
    assert.ok(fonts.length > 0);
    for (const font of fonts) {
        const licence = readFileSync(new URL(`../public/licenses/OFL-${font}.txt`, import.meta.url), 'utf8');
        assert.match(licence, /^Copyright .*SIL OPEN FONT LICENSE Version 1\.1/s);
    }
});
