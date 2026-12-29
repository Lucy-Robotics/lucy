import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseLucyModules } from '../src/Utils/lucyModules.ts';

test('the module list keeps the catalog entries and the installed ids', () => {
    const list = { modules: [{ id: 'poses', module_type: 'addon', description: '' }], installed: ['core'] };
    assert.deepEqual(parseLucyModules(JSON.stringify(list)), list);
});

test('a malformed module list is dropped', () => {
    for (const data of ['{', '{"modules": [{"id": 1}], "installed": []}', '{"modules": [], "installed": [2]}', 3]) {
        assert.equal(parseLucyModules(data), null);
    }
});
