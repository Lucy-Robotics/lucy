/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const NAMES_SINCE_ANTD_6: Record<string, string> = {
    'ant-alert-action': 'ant-alert-actions',
    'ant-alert-content': 'ant-alert-section',
    'ant-alert-message': 'ant-alert-title',
    'ant-checkbox-inner': 'ant-checkbox',
    'ant-input-group-addon': 'ant-input-search-btn, in a search field',
    'ant-input-number-affix-wrapper': 'ant-input-number',
    'ant-input-number-group-addon': 'ant-space-addon',
    'ant-input-number-group-wrapper': 'ant-space-compact',
    'ant-input-number-handler': 'ant-input-number-action',
    'ant-input-number-handler-down': 'ant-input-number-action-down',
    'ant-input-number-handler-up': 'ant-input-number-action-up',
    'ant-input-number-handler-wrap': 'ant-input-number-actions',
    'ant-input-search-button': 'ant-input-search-btn',
    'ant-message-custom-content': 'ant-message-notice-wrapper',
    'ant-message-notice-content': 'ant-message-notice',
    'ant-modal-content': 'ant-modal-container',
    'ant-notification-notice-content': 'ant-notification-notice',
    'ant-notification-notice-message': 'ant-notification-notice-title',
    'ant-notification-notice-with-icon': 'ant-notification-notice-wrapper',
    'ant-popover-inner': 'ant-popover-container',
    'ant-popover-inner-content': 'ant-popover-content',
    'ant-progress-bg': 'ant-progress-track',
    'ant-progress-inner': 'ant-progress-rail, or .ant-progress-body in a circle',
    'ant-progress-outer': 'ant-progress-body',
    'ant-progress-text': 'ant-progress-indicator',
    'ant-radio-inner': 'ant-radio',
    'ant-select-arrow': 'ant-select-suffix',
    'ant-select-selection-item': 'ant-select-content, except in a multiple select',
    'ant-select-selection-overflow': 'ant-select-content',
    'ant-select-selection-overflow-item': 'ant-select-content-item',
    'ant-select-selection-placeholder': 'ant-select-placeholder',
    'ant-select-selection-search': 'ant-select-input',
    'ant-select-selection-search-input': 'ant-select-input',
    'ant-select-selection-wrap': 'ant-select-content',
    'ant-select-selector': 'ant-select',
    'ant-spin-nested-loading': 'ant-spin',
    'ant-steps-finish-icon': 'ant-steps-item-icon-finish',
    'ant-steps-icon': 'ant-steps-item-icon-number',
    'ant-steps-item-container': 'ant-steps-item-wrapper',
    'ant-steps-item-description': 'ant-steps-item-content',
    'ant-steps-item-tail': 'ant-steps-item-rail',
    'ant-table-cell-fix-left': 'ant-table-cell-fix-start',
    'ant-table-cell-fix-right': 'ant-table-cell-fix-end',
    'ant-tabs-content-holder': 'ant-tabs-body-holder',
    'ant-tabs-content-top': 'ant-tabs-body-top',
    'ant-tabs-tabpane': 'ant-tabs-content',
    'ant-tabs-tabpane-active': 'ant-tabs-content-active',
    'ant-tooltip-content': 'ant-tooltip-container',
    'ant-tooltip-inner': 'ant-tooltip-container',
};

export function renamedAntdClasses(css: string): string[] {
    const used = new Set(css.match(/(?<=\.)ant-[\w-]+/g));
    return [...used].filter((name) => name in NAMES_SINCE_ANTD_6).map((name) => `.${name} is now .${NAMES_SINCE_ANTD_6[name]}`);
}
