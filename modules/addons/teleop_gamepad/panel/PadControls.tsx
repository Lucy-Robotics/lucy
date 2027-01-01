/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CSSProperties } from 'react';
import { theme } from 'antd';
import type { PointerHandlers } from './useTouches.ts';

const ACCENT = 'var(--color-highlight-fill, var(--color-highlight))';
const ON_ACCENT = 'var(--color-text-on-highlight)';
const CENTERED: CSSProperties = { display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' };
const FROM_THE_TOP: CSSProperties = { ...CENTERED, justifyContent: 'flex-start', paddingTop: 10 };
const OFF_FILL = { '--fill': 'var(--color-surface-1)' } as CSSProperties;
const ON_FILL = { '--fill': ACCENT } as CSSProperties;

interface PadControlProps {
    hint: string;
    action: string;
    handlers: PointerHandlers;
}

const Action = ({ text }: { text: string }) =>
    text && <span style={{ fontSize: 11, lineHeight: 1.1, textAlign: 'center', padding: '0 4px' }}>{text}</span>;

interface PadButtonProps extends PadControlProps {
    label: string;
    on: boolean;
    fontSize?: number;
    style: CSSProperties;
}

export function PadButton({ hint, action, handlers, label, on, fontSize = 14, style }: PadButtonProps) {
    const { token } = theme.useToken();
    return (
        <div
            {...handlers}
            role="img"
            aria-label={hint}
            data-on={on}
            className="chamfer-box"
            style={{ ...CENTERED, ...(on ? ON_FILL : OFF_FILL), minWidth: 0, color: on ? ON_ACCENT : token.colorText, ...style }}
        >
            <span style={{ fontSize, lineHeight: 1.1 }}>{label}</span>
            <Action text={action} />
        </div>
    );
}

interface PadTriggerProps extends PadControlProps {
    label: string;
    pulled: number;
    style: CSSProperties;
}

export function PadTrigger({ hint, action, handlers, label, pulled, style }: PadTriggerProps) {
    const { token } = theme.useToken();
    const names = <><span>{label}</span><Action text={action} /></>;
    const filled = `inset(${(1 - pulled) * 100}% 0 0)`;
    return (
        <div
            {...handlers}
            role="img"
            aria-label={hint}
            className="chamfer-box"
            style={{ ...FROM_THE_TOP, ...OFF_FILL, minWidth: 0, color: token.colorText, ...style }}
        >
            {names}
            <div style={{ ...FROM_THE_TOP, position: 'absolute', inset: 0, background: ACCENT, color: ON_ACCENT, clipPath: filled }}>
                {names}
            </div>
        </div>
    );
}

interface PadStickProps extends PadControlProps {
    held: boolean;
    x: number;
    y: number;
}

export function PadStick({ hint, action, handlers, held, x, y }: PadStickProps) {
    const { token } = theme.useToken();
    return (
        <div
            {...handlers}
            role="img"
            aria-label={hint}
            style={{
                position: 'relative',
                height: '100%',
                boxSizing: 'border-box',
                borderRadius: '50%',
                border: `2px solid ${held ? ACCENT : token.colorBorder}`,
                background: token.colorFillQuaternary,
            }}
        >
            <div
                style={{
                    position: 'absolute',
                    width: '44%',
                    height: '44%',
                    left: `${28 - x * 28}%`,
                    top: `${28 - y * 28}%`,
                    borderRadius: '50%',
                    background: held ? ACCENT : token.colorTextTertiary,
                }}
            />
            <div style={{ position: 'absolute', inset: 'auto 0 6%', textAlign: 'center', pointerEvents: 'none' }}>
                <Action text={action} />
            </div>
        </div>
    );
}
