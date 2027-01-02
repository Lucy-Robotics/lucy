/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

// antd leaves MessagePorts open, which keeps Node alive after the tests: deliver on a timer instead
globalThis.MessageChannel = class {
    port1: { onmessage?: (event: { data: unknown }) => void } = {};
    port2 = { postMessage: (data: unknown) => { setTimeout(() => this.port1.onmessage?.({ data })); } };
} as unknown as typeof MessageChannel;
