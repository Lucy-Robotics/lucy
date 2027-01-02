/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const NAMES_SINCE_ANTD_6: Record<string, string> = {
    'ant-alert-message': 'ant-alert-title',
    'ant-checkbox-inner': 'ant-checkbox',
    'ant-input-number-group-addon': 'ant-space-addon',
    'ant-input-number-handler': 'ant-input-number-action',
    'ant-input-number-handler-wrap': 'ant-input-number-actions',
    'ant-modal-content': 'ant-modal-container',
    'ant-popover-inner': 'ant-popover-container',
    'ant-select-arrow': 'ant-select-suffix',
    'ant-select-selection-item': 'ant-select-content, except in a multiple select',
    'ant-select-selection-placeholder': 'ant-select-placeholder',
    'ant-select-selector': 'ant-select',
    'ant-tabs-content-holder': 'ant-tabs-body-holder',
    'ant-tabs-tabpane': 'ant-tabs-content',
    'ant-tabs-tabpane-active': 'ant-tabs-content-active',
    'ant-tooltip-inner': 'ant-tooltip-container',
};

export function renamedAntdClasses(css: string): string[] {
    const used = new Set(css.match(/(?<=\.)ant-[\w-]+/g));
    return [...used].filter((name) => name in NAMES_SINCE_ANTD_6).map((name) => `.${name} is now .${NAMES_SINCE_ANTD_6[name]}`);
}
