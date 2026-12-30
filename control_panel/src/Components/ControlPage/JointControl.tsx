/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useMemo, useCallback, useState, useEffect, useContext, useRef } from 'react';
import { Card, Slider, InputNumber, Typography, Space, Button, Tooltip } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import type { JointControlState } from '../../Constants/robotTypes.ts';
import { CONTROL_OFF_HINT, ReadOnlyHint } from './ReadOnlyHint.tsx';
import { SliderHoverValue } from './SliderHoverValue.tsx';
import { useHeldArrow } from '../../hooks/useHeldArrow.ts';
import { JointMoveContext, useMovingValue } from '../../hooks/useJointMove.ts';

import { radianToDegree, degreeToRadian } from "../../Utils/math.utils.ts";
import {
  UI_ACCENT_BLUE,
  UI_BORDER_SOFT,
  UI_COLOR_TRANSPARENT,
  UI_TEXT_PRIMARY_ON_DARK,
  UI_TEXT_SECONDARY_MUTED,
} from '../../Constants/uiTheme.ts';

const { Text } = Typography;

interface JointControlProps {
  joint: JointControlState;
  onValueChange: (name: string, value: number) => void;
  onReset?: (name: string) => void;
  showDegrees?: boolean;
  disabled?: boolean;
  disabledReason?: string;
}

interface TrackMarkerProps {
  percent: number;
  top: number;
  color: string;
  label: string;
  valueText: string;
  description: string;
}

const MARKER_HIT_SIZE = 12;

// Track marker (actual feedback). Uses transform, not `left: %`, so updates skip layout.
// Memoized to avoid re-rendering on every slider drag.
const TrackMarker = React.memo(({ percent, top, color, label, valueText, description }: TrackMarkerProps) => (
  <Tooltip
    placement="bottom"
    mouseLeaveDelay={0}
    title={
      <span style={{ fontSize: '11px' }}>
        <strong style={{ color }}>{label}: {valueText}</strong>
        <br />
        {description}
      </span>
    }
  >
    <div
      role="img"
      aria-label={`${label}: ${valueText}. ${description}`}
      style={{
        position: 'absolute',
        left: 0,
        top,
        width: MARKER_HIT_SIZE,
        height: MARKER_HIT_SIZE,
        marginLeft: -MARKER_HIT_SIZE / 2,
        marginTop: -MARKER_HIT_SIZE / 2,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        cursor: 'help',
        transform: `translateX(${percent}cqw)`,
        willChange: 'transform',
      }}
    >
      <div
        style={{
          width: 4,
          height: 4,
          backgroundColor: color,
          borderRadius: 2,
          pointerEvents: 'none',
        }}
      />
    </div>
  </Tooltip>
));
TrackMarker.displayName = 'TrackMarker';

export const JointControl: React.FC<JointControlProps> = React.memo(({
  joint,
  onValueChange,
  onReset,
  showDegrees = true,
  disabled = false,
  disabledReason = CONTROL_OFF_HINT,
}) => {
  const [localValue, setLocalValue] = useState(joint.currentValue);
  const movingValue = useMovingValue(joint.name);
  const jointMove = useContext(JointMoveContext);
  const restSnapDistance = useRef(0);
  const [isSliderHeld, setIsSliderHeld] = useState(false);

  useEffect(() => {
    setLocalValue(joint.currentValue);
  }, [joint.currentValue]);

  const handleSliderChange = useCallback((value: number) => {
    setLocalValue(value);
    setIsSliderHeld(true);
    jointMove?.move(joint.name, value);
  }, [joint.name, jointMove]);

  const handleSliderAfterChange = useCallback((value: number) => {
    onValueChange(joint.name, value);
    jointMove?.release();
    setIsSliderHeld(false);
    restSnapDistance.current = 0;
  }, [joint.name, onValueChange, jointMove]);

  const handleReset = useCallback(() => {
    onReset?.(joint.name);
  }, [onReset, joint.name]);

  const actuatorValue = Boolean(joint.valueInActuatorDegrees);

  const toDisplayValue = useCallback((value: number): number => {
    if (showDegrees) {
      return Math.round((actuatorValue ? value : radianToDegree(value)) * 10) / 10;
    }
    return Math.round((actuatorValue ? degreeToRadian(value) : value) * 1000) / 1000;
  }, [showDegrees, actuatorValue]);

  const minDisplay = toDisplayValue(joint.minValue);
  const maxDisplay = toDisplayValue(joint.maxValue);
  const currentDisplay = toDisplayValue(movingValue ?? localValue);

  const convertInputValue = useCallback((displayValue: number): number => {
    if (actuatorValue) {
      return showDegrees ? displayValue : radianToDegree(displayValue);
    }
    return showDegrees ? degreeToRadian(displayValue) : displayValue;
  }, [showDegrees, actuatorValue]);

  const actualBarPercent = useMemo(() => {
    if (joint.actualValue === undefined) return undefined;
    const actualDisplay = actuatorValue
      ? showDegrees
        ? Math.round(joint.actualValue * 100) / 100
        : Math.round(degreeToRadian(joint.actualValue) * 1000) / 1000
      : showDegrees
        ? Math.round(radianToDegree(joint.actualValue) * 100) / 100
        : Math.round(joint.actualValue * 1000) / 1000;
    const pct = ((actualDisplay - minDisplay) / (maxDisplay - minDisplay)) * 100;
    return Math.max(0, Math.min(100, pct));
  }, [joint.actualValue, minDisplay, maxDisplay, showDegrees, actuatorValue]);

  const restValue = Math.max(joint.minValue, Math.min(joint.maxValue, joint.restValue ?? 0));
  const restDisplay = toDisplayValue(restValue);
  const restFraction = joint.restValue === undefined
    ? undefined
    : (restDisplay - minDisplay) / (maxDisplay - minDisplay);

  const [hovered, setHovered] = useState<'handle' | number | null>(null);

  const targetAt = (e: React.MouseEvent<HTMLDivElement>): 'handle' | number | null => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const target = e.target as Element;
    if (target.closest('.ant-slider-handle')) return 'handle';
    if (!target.closest('.ant-slider')) return null;
    if (restFraction !== undefined && Math.abs(x - restFraction * rect.width) <= MARKER_HIT_SIZE / 2) return restFraction;
    return Math.max(0, Math.min(1, x / rect.width));
  };

  const handleTrackMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (e.buttons === 0) setHovered(targetAt(e));
  };

  const handleTrackMouseDown = (e: React.MouseEvent<HTMLDivElement>) => {
    const markFraction = MARKER_HIT_SIZE / 2 / e.currentTarget.getBoundingClientRect().width;
    const target = targetAt(e);
    const isOnRest = !disabled && target === restFraction;
    restSnapDistance.current = isOnRest ? markFraction * (maxDisplay - minDisplay) : 0;
    // The press brings the handle under the mouse.
    if (target !== null) setHovered('handle');
  };

  // Limits, rest and current value are rarely multiples of the step: their displayed number stands for the exact value.
  const toJointValue = (displayValue: number) => {
    const shown = toDisplayValue(convertInputValue(displayValue));
    if (Math.abs(shown - restDisplay) <= restSnapDistance.current) return restValue;
    if (shown === toDisplayValue(joint.currentValue)) return joint.currentValue;
    if (shown <= minDisplay) return joint.minValue;
    if (shown >= maxDisplay) return joint.maxValue;
    return convertInputValue(shown);
  };

  const step = showDegrees ? 0.1 : 0.001;

  const heldArrow = useHeldArrow({ shown: currentDisplay, step, toDisplayValue, toJointValue, onMove: handleSliderChange });
  const { forget: forgetHeldArrow } = heldArrow;

  const cancelHold = useCallback(() => {
    forgetHeldArrow();
    jointMove?.release();
    setLocalValue(joint.currentValue);
    setIsSliderHeld(false);
  }, [joint.currentValue, jointMove, forgetHeldArrow]);

  useEffect(() => {
    if (disabled && isSliderHeld) cancelHold();
  }, [disabled, isSliderHeld, cancelHold]);

  const formatSliderValue = (value: number) => {
    const digits = showDegrees ? 1 : 3;
    // Adding 0 turns -0 into 0, which would show as "-0.0".
    const rounded = (Number(value.toFixed(digits)) + 0).toFixed(digits);
    return `${rounded}${showDegrees ? '°' : ' rad'}`;
  };

  const restText = formatSliderValue(restDisplay);
  const defaultText = `Default: ${restText}`;

  const handleFraction = (currentDisplay - minDisplay) / (maxDisplay - minDisplay);
  // One bubble for the rail, the handle and the drag: it never closes between two of them.
  const bubbleAt = isSliderHeld || hovered === 'handle' ? handleFraction : hovered;
  const bubbleText = (fraction: number) => {
    if (fraction === handleFraction) return formatSliderValue(currentDisplay);
    if (fraction === restFraction) return defaultText;
    return formatSliderValue(minDisplay + fraction * (maxDisplay - minDisplay));
  };

  const readOnlyReason = disabled ? disabledReason : undefined;

  return (
    <Card
      size="small"
      className="joint-control-card"
      style={{
        marginBottom: 8,
      }}
      styles={{ body: { padding: 12 } }}
    >
      <Space direction="vertical" style={{ width: '100%' }} size="small">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <Text strong style={{ color: UI_TEXT_PRIMARY_ON_DARK, fontSize: '12px' }}>
            {joint.displayName ?? joint.name}
          </Text>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'minmax(0, 1fr) auto', columnGap: 8, rowGap: 8, alignItems: 'center' }}>
          <div
            style={{ position: 'relative', containerType: 'inline-size' }}
            onMouseMove={handleTrackMouseMove}
            onMouseLeave={() => setHovered(null)}
            // An arrow let go at a limit does not end its hold, which would answer for the pointer.
            onPointerDownCapture={heldArrow.forget}
            onMouseDownCapture={handleTrackMouseDown}
            onKeyDownCapture={heldArrow.handleKeyDown}
            // The slider sends its value for any arrow key let go, moved or not.
            onKeyUpCapture={(e) => { if (!isSliderHeld && e.key.startsWith('Arrow')) e.stopPropagation(); }}
            onBlur={() => heldArrow.isHeld() && cancelHold()}
          >
            <ReadOnlyHint reason={readOnlyReason} block>
              <Slider
                min={minDisplay}
                max={maxDisplay}
                step={step}
                value={currentDisplay}
                onChange={(value) => handleSliderChange(heldArrow.firstStep(value) ?? toJointValue(value))}
                onChangeComplete={(value) => {
                  handleSliderAfterChange(heldArrow.lastValue() ?? toJointValue(value));
                  heldArrow.forget();
                }}
                disabled={disabled}
                className={movingValue === undefined ? undefined : 'joint-slider-moving'}
                style={{ margin: 0 }}
                tooltip={{ formatter: null }}
              />
            </ReadOnlyHint>
            {!disabled && bubbleAt !== null && (
              <SliderHoverValue from={handleFraction} to={bubbleAt}>{bubbleText(bubbleAt)}</SliderHoverValue>
            )}
            {restFraction !== undefined && (
              <>
                <div
                  role="img"
                  aria-label={defaultText}
                  className="joint-rest-mark"
                  style={{ left: `${restFraction * 100}%` }}
                />
                {bubbleAt === null && (
                  <div className="joint-rest-value">
                    <SliderHoverValue from={restFraction} to={restFraction}>{defaultText}</SliderHoverValue>
                  </div>
                )}
              </>
            )}
            {actualBarPercent !== undefined && (
              <TrackMarker
                percent={actualBarPercent}
                top={19}
                color={UI_ACCENT_BLUE}
                label="Actual"
                valueText={formatSliderValue(toDisplayValue(joint.actualValue!))}
                description="Real position reported by the simulator: it may lag behind the value you command."
              />
            )}
          </div>

          <div
            // Above the zone of a handle at the end of the rail.
            style={{ display: 'flex', alignItems: 'center', gap: 8, position: 'relative', zIndex: 3 }}
          >
          <ReadOnlyHint reason={readOnlyReason}>
            <InputNumber
              min={minDisplay}
              max={maxDisplay}
              step={step}
              value={currentDisplay}
              onChange={(value) => onValueChange(joint.name, toJointValue(value || 0))}
              disabled={disabled}
              size="small"
              style={{ width: 100 }}
              addonAfter={showDegrees ? '°' : 'rad'}
            />
          </ReadOnlyHint>

          {onReset && (
            <ReadOnlyHint reason={readOnlyReason}>
              <Button
                className="joint-reset"
                aria-label={`Reset ${joint.displayName ?? joint.name} to default: ${restText}`}
                size="small"
                icon={<ReloadOutlined />}
                disabled={disabled}
                onClick={(e) => {
                  e.stopPropagation();
                  handleReset();
                }}
                style={{
                  backgroundColor: UI_COLOR_TRANSPARENT,
                  borderColor: UI_BORDER_SOFT,
                  color: UI_TEXT_PRIMARY_ON_DARK
                }}
              />
            </ReadOnlyHint>
          )}
          </div>

          <div style={{ gridColumn: 1, display: 'flex', justifyContent: 'space-between', fontSize: '10px', color: UI_TEXT_SECONDARY_MUTED }}>
            <Text type="secondary" style={{ fontSize: '10px' }}>
              {minDisplay}{showDegrees ? '°' : 'rad'}
            </Text>
            <Text type="secondary" style={{ fontSize: '10px' }}>
              {maxDisplay}{showDegrees ? '°' : 'rad'}
            </Text>
          </div>
        </div>
      </Space>
    </Card>
  );
});
