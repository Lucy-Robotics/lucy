/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const PANEL_HOST_URL = '/api/panel/host';

export async function readPanelHost(): Promise<string | null> {
    try {
        const response = await fetch(PANEL_HOST_URL);
        if (!response.ok) return null;
        return ((await response.json()) as { host: string }).host;
    } catch {
        return null;
    }
}

export async function savePanelHost(host: string): Promise<void> {
    const response = await fetch(PANEL_HOST_URL, {
        method: 'PUT',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ host }),
    });
    if (response.status === 422) throw new Error(`"${host}" is not an IPv4 address`);
    if (!response.ok) throw new Error(await response.text());
}
