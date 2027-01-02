/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** jsdom has neither `navigator.clipboard` nor `execCommand`. Returns what the page copied. */
export function fakeClipboard({ api = false, refused = false } = {}): string[] {
    const copied: string[] = [];
    const writeText = async (text: string) => {
        if (refused) throw new Error('NotAllowedError');
        copied.push(text);
    };
    Object.defineProperty(navigator, 'clipboard', { value: api ? { writeText } : undefined, configurable: true });
    document.execCommand = () => {
        if (refused) return false;
        const clipboardData = { setData: (_type: string, text: string) => copied.push(text) };
        return !document.dispatchEvent(Object.assign(new window.Event('copy', { cancelable: true }), { clipboardData }));
    };
    return copied;
}
