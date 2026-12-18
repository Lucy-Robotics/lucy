/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export const SERVICE_STARTUP_GRACE_MS = 20_000;
const FIRST_DELAY_MS = 250;
const MAX_DELAY_MS = 2_000;

export function isServiceMissing(error: unknown): boolean {
    const text = error instanceof Error ? error.message : String(error ?? '');
    return /Service \S+ does not exist/.test(text);
}

export type RetryOptions = {
    graceMs?: number;
    stillWanted?: () => boolean;
    sleep?: (ms: number) => Promise<void>;
    now?: () => number;
};

export async function retryWhileServiceMissing<T>(
    call: () => Promise<T>,
    {
        graceMs = SERVICE_STARTUP_GRACE_MS,
        stillWanted = () => true,
        sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms)),
        now = Date.now,
    }: RetryOptions = {},
): Promise<T> {
    const deadline = now() + graceMs;
    for (let delay = FIRST_DELAY_MS; ; delay = Math.min(delay * 2, MAX_DELAY_MS)) {
        try {
            return await call();
        } catch (error) {
            if (!isServiceMissing(error) || !stillWanted() || now() + delay > deadline) {
                throw error;
            }
        }
        await sleep(delay);
    }
}
