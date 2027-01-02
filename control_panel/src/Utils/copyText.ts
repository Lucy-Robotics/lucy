/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** The panel is often opened on http://<local address>, where the browser has no `navigator.clipboard`. */
function copyWithoutClipboardApi(text: string): boolean {
    let written = false;
    // Safari only copies when something is selected.
    const selected = document.body.appendChild(document.createElement('span'));
    selected.textContent = text;
    selected.ariaHidden = 'true';
    selected.style.cssText = 'position:fixed;top:0;clip-path:inset(50%);white-space:pre;user-select:text;-webkit-user-select:text';
    document.getSelection()?.selectAllChildren(selected);
    const write = (event: ClipboardEvent) => {
        event.preventDefault();
        event.stopImmediatePropagation();
        event.clipboardData?.setData('text/plain', text);
        written = Boolean(event.clipboardData);
    };
    document.addEventListener('copy', write, { capture: true, once: true });
    try {
        return document.execCommand('copy') && written;
    } catch {
        return false;
    } finally {
        document.removeEventListener('copy', write, { capture: true });
        document.getSelection()?.removeAllRanges();
        selected.remove();
    }
}

/** Puts `text` in the clipboard and tells whether the browser really took it. */
export async function copyText(text: string): Promise<boolean> {
    try {
        await navigator.clipboard.writeText(text);
        return true;
    } catch {
        return copyWithoutClipboardApi(text);
    }
}
