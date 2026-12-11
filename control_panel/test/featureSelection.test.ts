import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync } from 'node:fs';
import { featureSelection, selectedFeatures } from '../vite.config.ts';

const PANEL_FEATURES = '/x/control_panel/src/features/panelFeatures.ts';
const SOURCE = "import.meta.glob('../../../modules/features/*/panel/index.tsx')";

function narrowed(ids: string[] | undefined) {
    const plugin = featureSelection(ids) as { transform: (code: string, id: string) => { code: string } | undefined };
    return plugin.transform.call({ error: (msg: string) => { throw new Error(msg); } }, SOURCE, PANEL_FEATURES)?.code;
}

test('LUCY_PANEL_FEATURES keeps the listed features that have a panel, sorted', () => {
    // CI also runs the tests with every feature folder removed.
    const present = ['poses', 'teleop'].filter((id) => existsSync(new URL(`../../modules/features/${id}/panel/index.tsx`, import.meta.url)));
    assert.deepEqual(selectedFeatures({ LUCY_PANEL_FEATURES: 'teleop, core,poses,nope' }), present);
    assert.deepEqual(selectedFeatures({ LUCY_PANEL_FEATURES: '' }), []);
});

test('the feature glob is narrowed to the selection, and left alone without one', () => {
    assert.equal(narrowed(['poses', 'teleop']), "import.meta.glob('../../../modules/features/{poses,teleop}/panel/index.tsx')");
    assert.equal(narrowed(['poses']), "import.meta.glob('../../../modules/features/poses/panel/index.tsx')");
    assert.equal(narrowed([]), "import.meta.glob('../../../modules/features/__none__/panel/index.tsx')");
    assert.equal(narrowed(undefined), undefined);
});
