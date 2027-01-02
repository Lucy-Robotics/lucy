/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { Tooltip } from 'antd';
import { CloseOutlined } from '@ant-design/icons';
import { CopyableCommand } from '../CopyableCommand.tsx';

const COMMAND = '$ ';

interface FailedStartNoticeProps {
    robotName: string;
    /** What the part that failed printed. With a `$ ` line, a command to run, the first line names the problem. */
    lines: string[];
    onDismiss: () => void;
}

export function FailedStartNotice({ robotName, lines, onDismiss }: FailedStartNoticeProps) {
    const command = lines.find((line) => line.startsWith(COMMAND))?.slice(COMMAND.length);
    const problem = command ? lines[0] : [`${robotName} did not start`, ...lines.slice(-1)].join(': ');
    return (
        <div className="chamfer-box control-error wait-problem" role="alert">
            <Tooltip title={<span style={{ whiteSpace: 'pre-line' }}>{lines.join('\n')}</span>}>
                <span className="wait-problem-text">{problem}</span>
            </Tooltip>
            {command && <CopyableCommand command={command} />}
            <button type="button" aria-label="Dismiss" onClick={onDismiss}><CloseOutlined /></button>
        </div>
    );
}
