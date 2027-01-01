/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renamedAntdClasses } from '../src/Utils/renamedAntdClasses.ts';

test('a theme written for antd 5 is told the new name of each class it uses, once', () => {
    assert.deepEqual(
        renamedAntdClasses('.ant-modal-content, .ant-modal-content:hover { color: red }\ndiv.ant-select-selector { top: 0 }'),
        ['.ant-modal-content is now .ant-modal-container', '.ant-select-selector is now .ant-select'],
    );
});

test('a theme that uses current names, or only looks like an old one, is told nothing', () => {
    assert.deepEqual(renamedAntdClasses(':root { --x: 1 } .ant-modal-container {} .ant-modal-contents {} .ant-btn {}'), []);
    assert.deepEqual(renamedAntdClasses(''), []);
});
