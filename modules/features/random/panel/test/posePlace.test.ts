import { test } from 'node:test';
import assert from 'node:assert/strict';
import { posePlace } from '@panel/features/panelFeatures.ts';

const item = (key: string) => ({ key, icon: null, label: key, caption: key, onClick: () => {} });

test('RANDOM comes first, and STOP takes its place while set', () => {
    assert.deepEqual(posePlace([item('poses'), item('random')]).map(({ key }) => key), ['random', 'poses']);
    assert.deepEqual(posePlace([item('poses'), item('random')], item('stop')).map(({ key }) => key), ['stop', 'poses']);
    assert.deepEqual(posePlace([item('poses')], item('stop')).map(({ key }) => key), ['stop', 'poses']);
});
