/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/// <reference types="vite/client" />

declare module 'virtual:lucy-catalog' {
    const modules: { id: string; name: string; module_type: string; description: string }[];
    export default modules;
}
