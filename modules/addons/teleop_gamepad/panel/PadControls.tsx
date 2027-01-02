/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { CSSProperties } from 'react';
import { theme } from 'antd';
import type { PointerHandlers } from './useTouches.ts';

const ACCENT = 'var(--color-highlight-fill, var(--color-highlight))';
const ON_ACCENT = 'var(--color-text-on-highlight)';
const CENTERED: CSSProperties = { display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' };
const LINE_PX = 3;
const OFF_FILL = { '--fill': 'var(--color-surface-1)' } as CSSProperties;
const ON_FILL = { '--fill': ACCENT } as CSSProperties;

interface PadControlProps {
    hint: string;
    action: string;
    handlers: PointerHandlers;
}

const Action = ({ text }: { text: string }) =>
    text && <span style={{ fontSize: 'clamp(9px, 7cqmin, 11px)', lineHeight: 1.05, textAlign: 'center', padding: '0 2px' }}>{text}</span>;

const Name = ({ label, action }: { label: string; action: string }) => (
    <>
        <span style={{ fontSize: action ? 'clamp(12px, 9cqmin, 16px)' : label.length > 2 ? 16 : 24, lineHeight: 1.1 }}>{label}</span>
        <Action text={action} />
    </>
);

interface PadButtonProps extends PadControlProps {
    label: string;
    on: boolean;
    style: CSSProperties;
}

export function PadButton({ hint, action, handlers, label, on, style }: PadButtonProps) {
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
            <Name label={label} action={action} />
        </div>
    );
}

interface PadTriggerProps extends PadControlProps {
    label: string;
    pulled: number;
    finger: number | null;
    style: CSSProperties;
}

export function PadTrigger({ hint, action, handlers, label, pulled, finger, style }: PadTriggerProps) {
    const { token } = theme.useToken();
    const names = <Name label={label} action={action} />;
    const filled = `inset(${(1 - pulled) * 100}% 0 0)`;
    return (
        <div
            {...handlers}
            role="img"
            aria-label={hint}
            data-pulled={pulled}
            className="chamfer-box"
            style={{ ...CENTERED, ...OFF_FILL, minWidth: 0, color: token.colorText, ...style }}
        >
            {names}
            <div style={{ ...CENTERED, position: 'absolute', inset: 0, background: ACCENT, color: ON_ACCENT, clipPath: filled }}>
                {names}
            </div>
            {finger !== null && (
                <div
                    data-finger
                    style={{ position: 'absolute', inset: `auto 0 calc(${finger * 100}% - ${finger * LINE_PX}px)`, height: LINE_PX, background: token.colorText, pointerEvents: 'none' }}
                />
            )}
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
