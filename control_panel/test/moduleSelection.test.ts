import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { installedModules } from '../src/features/panelModules.ts';
import { moduleSelection, selectedModules } from '../vite.config.ts';

const PANEL_FEATURES = '/x/control_panel/src/features/panelModules.ts';
const SOURCE = "import.meta.glob('../../../modules/addons/*/panel/index.tsx')";

function narrowed(ids: string[] | undefined) {
    const plugin = moduleSelection(ids) as { transform: (code: string, id: string) => { code: string } | undefined };
    return plugin.transform.call({ error: (msg: string) => { throw new Error(msg); } }, SOURCE, PANEL_FEATURES)?.code;
}

test('LUCY_PANEL_MODULES keeps the listed modules that have a panel, sorted', () => {
    // CI also runs the tests with every module panel removed.
    const present = ['poses', 'teleop_hand'].filter((id) => existsSync(new URL(`../../modules/addons/${id}/panel/index.tsx`, import.meta.url)));
    assert.deepEqual(selectedModules({ LUCY_PANEL_MODULES: 'teleop_hand, core,poses,nope' }), present);
    assert.deepEqual(selectedModules({ LUCY_PANEL_MODULES: '' }), []);
});

test('the module glob is narrowed to the selection, and left alone without one', () => {
    assert.equal(narrowed(['poses', 'teleop_hand']), "import.meta.glob('../../../modules/addons/{poses,teleop_hand}/panel/index.tsx')");
    assert.equal(narrowed(['poses']), "import.meta.glob('../../../modules/addons/poses/panel/index.tsx')");
    assert.equal(narrowed([]), "import.meta.glob('../../../modules/addons/__none__/panel/index.tsx')");
    assert.equal(narrowed(undefined), undefined);
});

test('the panel of the packages shows the modules its page lists, Vite shows all it built', () => {
    const built = { '../../../modules/addons/poses/panel/index.tsx': 'poses', '../../../modules/addons/teleop_leader/panel/index.tsx': 'leader' };
    assert.deepEqual(installedModules(built, ['core', 'poses']), ['poses']);
    assert.deepEqual(installedModules(built), ['poses', 'leader']);
});
