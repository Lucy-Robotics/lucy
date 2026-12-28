import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addableModules, parseLucyModules } from '../src/Utils/lucyModules.ts';

test('the module list keeps the catalog entries and the installed ids', () => {
    const list = { modules: [{ id: 'poses', module_type: 'addon', description: '' }], installed: ['core'] };
    assert.deepEqual(parseLucyModules(JSON.stringify(list)), list);
});

test('the prebuilt Lucy offers the modules of its page, a clone its whole catalog', () => {
    const catalog = [{ id: 'gazebo' }, { id: 'inmoov_urdf' }];
    assert.deepEqual(addableModules(catalog, ['inmoov_urdf']), [{ id: 'inmoov_urdf' }]);
    assert.deepEqual(addableModules(catalog), catalog);
});

test('a malformed module list is dropped', () => {
    for (const data of ['{', '{"modules": [{"id": 1}], "installed": []}', '{"modules": [], "installed": [2]}', 3]) {
        assert.equal(parseLucyModules(data), null);
    }
});
