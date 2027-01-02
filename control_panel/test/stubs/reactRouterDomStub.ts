/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/**
 * Stands in for react-router-dom for static-rendering tests: the wizard only calls
 * useNavigate() to navigate away from event handlers, which this harness never
 * triggers (no real DOM events), so a no-op navigate function is enough. A test sets
 * `location.state` to open the wizard as a link would.
 */
export const location: { state: unknown } = { state: null };

export function useLocation() {
    return location;
}

export function useNavigate(): (path: string) => void {
    return () => {};
}
