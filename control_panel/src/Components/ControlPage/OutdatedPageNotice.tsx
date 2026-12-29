/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export function OutdatedPageNotice() {
    return (
        <div className="chamfer-box outdated-page wait-problem" role="status">
            <span className="wait-problem-text">Control Panel updated</span>
            <button type="button" onClick={() => window.location.reload()}>Reload</button>
        </div>
    );
}
