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

test('a theme is told the new names of the parts of a select and of the open tab', () => {
    assert.deepEqual(
        renamedAntdClasses('.ant-select-selection-item {} .ant-select-selection-placeholder {} .ant-select-arrow {} .ant-tabs-tabpane-active {}'),
        [
            '.ant-select-selection-item is now .ant-select-content, except in a multiple select',
            '.ant-select-selection-placeholder is now .ant-select-placeholder',
            '.ant-select-arrow is now .ant-select-suffix',
            '.ant-tabs-tabpane-active is now .ant-tabs-content-active',
        ],
    );
});

test('a theme is told the new names of the parts of a notice, a search field, a popover, a progress bar and the steps', () => {
    assert.deepEqual(
        renamedAntdClasses('.ant-notification-notice-message {} .ant-input-group-addon {} .ant-popover-inner-content {} .ant-progress-inner .ant-progress-bg {} .ant-steps-item-tail {}'),
        [
            '.ant-notification-notice-message is now .ant-notification-notice-title',
            '.ant-input-group-addon is now .ant-input-search-btn, in a search field',
            '.ant-popover-inner-content is now .ant-popover-content',
            '.ant-progress-inner is now .ant-progress-rail, or .ant-progress-body in a circle',
            '.ant-progress-bg is now .ant-progress-track',
            '.ant-steps-item-tail is now .ant-steps-item-rail',
        ],
    );
});

test('a theme is told the new names of the fixed columns of a table, the vertical steps and the text of a progress bar', () => {
    assert.deepEqual(
        renamedAntdClasses(
            '.ant-table-cell-fix-left-last {} .ant-table-cell-fix-right-first {} .ant-table-has-fix-left {} .ant-table-has-fix-right {} .ant-table-ping-left {} .ant-table-ping-right {} ' +
                '.ant-steps-label-vertical {} .ant-progress-bg-outer {} .ant-progress-text-end {} .ant-progress-text-outer {}',
        ),
        [
            '.ant-table-cell-fix-left-last is now .ant-table-cell-fix-start-shadow',
            '.ant-table-cell-fix-right-first is now .ant-table-cell-fix-end-shadow',
            '.ant-table-has-fix-left is now .ant-table-has-fix-start',
            '.ant-table-has-fix-right is now .ant-table-has-fix-end',
            '.ant-table-ping-left is now .ant-table-fix-start-shadow-show',
            '.ant-table-ping-right is now .ant-table-fix-end-shadow-show',
            '.ant-steps-label-vertical is now .ant-steps-title-vertical',
            '.ant-progress-bg-outer is now .ant-progress-track',
            '.ant-progress-text-end is now .ant-progress-indicator-end',
            '.ant-progress-text-outer is now .ant-progress-indicator-outer',
        ],
    );
});

test('a theme that uses current names, or only looks like an old one, is told nothing', () => {
    assert.deepEqual(renamedAntdClasses(':root { --x: 1 } .ant-modal-container {} .ant-modal-contents {} .ant-btn {}'), []);
    assert.deepEqual(renamedAntdClasses(''), []);
});
