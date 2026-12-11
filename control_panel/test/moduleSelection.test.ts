import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { moduleSelection, selectedModules } from '../vite.config.ts';

const PANEL_FEATURES = '/x/control_panel/src/features/panelModules.ts';
const SOURCE = "import.meta.glob('../../../modules/*/panel/index.tsx')";

function narrowed(ids: string[] | undefined) {
    const plugin = moduleSelection(ids) as { transform: (code: string, id: string) => { code: string } | undefined };
    return plugin.transform.call({ error: (msg: string) => { throw new Error(msg); } }, SOURCE, PANEL_FEATURES)?.code;
}

test('LUCY_PANEL_MODULES keeps the listed modules that have a panel, sorted', () => {
    // CI also runs the tests with every module panel removed.
    const present = ['poses', 'teleop'].filter((id) => existsSync(new URL(`../../modules/${id}/panel/index.tsx`, import.meta.url)));
    assert.deepEqual(selectedModules({ LUCY_PANEL_MODULES: 'teleop, core,poses,nope' }), present);
    assert.deepEqual(selectedModules({ LUCY_PANEL_MODULES: '' }), []);
});

test('the module glob is narrowed to the selection, and left alone without one', () => {
    assert.equal(narrowed(['poses', 'teleop']), "import.meta.glob('../../../modules/{poses,teleop}/panel/index.tsx')");
    assert.equal(narrowed(['poses']), "import.meta.glob('../../../modules/poses/panel/index.tsx')");
    assert.equal(narrowed([]), "import.meta.glob('../../../modules/__none__/panel/index.tsx')");
    assert.equal(narrowed(undefined), undefined);
});
