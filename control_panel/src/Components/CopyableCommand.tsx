/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { CopyButton } from './CopyButton';

export function CopyableCommand({ command }: { command: string }) {
    return (
        <div className="copyable-command">
            <code className="chamfer-box" title={command}>{command}</code>
            <CopyButton key={command} text={command} what={command} />
        </div>
    );
}
