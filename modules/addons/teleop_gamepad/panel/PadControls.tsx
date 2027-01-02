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
const OFF_FILL = { '--fill': 'var(--color-surface-1)' } as CSSProperties;
const ON_FILL = { '--fill': ACCENT } as CSSProperties;
const ROUND: CSSProperties = { borderRadius: '50%', border: '2px solid var(--color-line)', background: 'var(--fill)' };

interface PadControlProps {
    hint: string;
    action: string;
    handlers: PointerHandlers;
}

const Action = ({ text, fontSize = 11 }: { text: string; fontSize?: number }) =>
    text && <span style={{ fontSize, lineHeight: 1.1, textAlign: 'center', padding: '0 4px' }}>{text}</span>;

interface PadButtonProps extends PadControlProps {
    label: string;
    on: boolean;
    round: boolean;
    style: CSSProperties;
}

export function PadButton({ hint, action, handlers, label, on, round, style }: PadButtonProps) {
    const { token } = theme.useToken();
    return (
        <div
            {...handlers}
            role="img"
            aria-label={hint}
            data-on={on}
            className={round ? undefined : 'chamfer-box'}
            style={{ ...CENTERED, ...(on ? ON_FILL : OFF_FILL), ...(round && ROUND), minWidth: 0, color: on ? ON_ACCENT : token.colorText, ...style }}
        >
            <span style={{ fontSize: 14, lineHeight: 1.1 }}>{label}</span>
            <Action text={action} fontSize={round ? 10 : 11} />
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
    const filled = `inset(0 0 ${(1 - pulled) * 100}%)`;
    return (
        <div
            {...handlers}
            role="img"
            aria-label={hint}
            className="chamfer-box"
            style={{ ...CENTERED, ...OFF_FILL, minWidth: 0, color: token.colorText, ...style }}
        >
            {names}
            <div style={{ ...CENTERED, position: 'absolute', inset: 0, background: ACCENT, color: ON_ACCENT, clipPath: filled }}>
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
            <div style={{ position: 'absolute', inset: 'auto 16% 5%', textAlign: 'center', lineHeight: 1.1, pointerEvents: 'none' }}>
                <Action text={action} />
            </div>
        </div>
    );
}
