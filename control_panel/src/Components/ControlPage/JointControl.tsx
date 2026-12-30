/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useMemo, useCallback, useState, useEffect, useContext } from 'react';
import { Card, Slider, InputNumber, Typography, Space, Button, Tooltip } from 'antd';
import { ReloadOutlined } from '@ant-design/icons';
import type { JointControlState } from '../../Constants/robotTypes.ts';
import { CONTROL_OFF_HINT, ReadOnlyHint } from './ReadOnlyHint.tsx';
import { SliderHoverValue } from './SliderHoverValue.tsx';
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
  onRail?: boolean;
  open?: boolean;
}

const MARKER_HIT_SIZE = 12;
const SLIDER_RAIL_CENTER_PX = 6;

// Track marker (actual feedback / rest). Uses transform, not `left: %`, so updates skip layout.
// Memoized to avoid re-rendering on every slider drag.
const TrackMarker = React.memo(({ percent, top, color, label, valueText, description, onRail = false, open }: TrackMarkerProps) => (
  <Tooltip
    placement="bottom"
    open={open}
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
        ...(onRail ? { pointerEvents: 'none' } : { cursor: 'help' }),
        transform: `translateX(${percent}cqw)`,
        willChange: 'transform',
      }}
    >
      <div
        style={onRail ? {
          width: 2,
          height: 14,
          backgroundColor: color,
          borderRadius: 1,
          boxShadow: '0 0 0 1px var(--color-main)',
        } : {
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

  useEffect(() => {
    setLocalValue(joint.currentValue);
  }, [joint.currentValue]);

  const handleSliderChange = useCallback((value: number) => {
    setLocalValue(value);
    jointMove?.move(joint.name, value);
  }, [joint.name, jointMove]);

  const handleSliderAfterChange = useCallback((value: number) => {
    onValueChange(joint.name, value);
    jointMove?.release();
  }, [joint.name, onValueChange, jointMove]);

  const handleInputChange = useCallback((value: number | null) => {
    if (value !== null) {
      const clampedValue = Math.max(joint.minValue, Math.min(joint.maxValue, value));
      onValueChange(joint.name, clampedValue);
    }
  }, [joint.name, joint.minValue, joint.maxValue, onValueChange]);

  const handleReset = useCallback(() => {
    onReset?.(joint.name);
  }, [onReset, joint.name]);

  const actuatorValue = Boolean(joint.valueInActuatorDegrees);

  const displayValues = useMemo(() => {
    const getDisplayValue = (value: number): number => {
      if (actuatorValue) {
        const displayValue = showDegrees ? value : degreeToRadian(value);
        return Math.round(displayValue * (showDegrees ? 100 : 1000)) / (showDegrees ? 100 : 1000);
      }
      return showDegrees
        ? Math.round(radianToDegree(value) * 100) / 100
        : Math.round(value * 1000) / 1000;
    };

    const getDisplayRange = (): [number, number] => {
      if (actuatorValue) {
        if (!showDegrees) {
          return [
            Math.round(degreeToRadian(joint.minValue) * 1000) / 1000,
            Math.round(degreeToRadian(joint.maxValue) * 1000) / 1000,
          ];
        }
        return [
          Math.round(joint.minValue * 100) / 100,
          Math.round(joint.maxValue * 100) / 100,
        ];
      }
      if (showDegrees) {
        return [
          Math.round(radianToDegree(joint.minValue) * 100) / 100,
          Math.round(radianToDegree(joint.maxValue) * 100) / 100,
        ];
      }
      return [
        Math.round(joint.minValue * 1000) / 1000,
        Math.round(joint.maxValue * 1000) / 1000,
      ];
    };

    const [minDisplay, maxDisplay] = getDisplayRange();
    const currentDisplay = getDisplayValue(movingValue ?? localValue);

    return { minDisplay, maxDisplay, currentDisplay };
  }, [joint.minValue, joint.maxValue, localValue, movingValue, showDegrees, actuatorValue]);

  const convertInputValue = useCallback((displayValue: number): number => {
    if (actuatorValue) {
      return showDegrees ? displayValue : radianToDegree(displayValue);
    }
    return showDegrees ? degreeToRadian(displayValue) : displayValue;
  }, [showDegrees, actuatorValue]);

  const { minDisplay, maxDisplay, currentDisplay } = displayValues;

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

  const restBarPercent = useMemo(() => {
    if (joint.restValue === undefined) return undefined;
    const restDisplay = actuatorValue
      ? showDegrees
        ? Math.round(joint.restValue * 100) / 100
        : Math.round(degreeToRadian(joint.restValue) * 1000) / 1000
      : showDegrees
        ? Math.round(radianToDegree(joint.restValue) * 100) / 100
        : Math.round(joint.restValue * 1000) / 1000;
    const pct = ((restDisplay - minDisplay) / (maxDisplay - minDisplay)) * 100;
    return Math.max(0, Math.min(100, pct));
  }, [joint.restValue, minDisplay, maxDisplay, showDegrees, actuatorValue]);

  const formatDisplayValue = (value: number): string => {
    const digits = showDegrees ? 1 : 3;
    // Adding 0 turns -0 into 0, which would show as "-0.0".
    const rounded = (Number(value.toFixed(digits)) + 0).toFixed(digits);
    return `${rounded}${showDegrees ? '°' : ' rad'}`;
  };

  const formatMarkerValue = (value: number): string => {
    if (actuatorValue) return formatDisplayValue(showDegrees ? value : degreeToRadian(value));
    return formatDisplayValue(showDegrees ? radianToDegree(value) : value);
  };

  const [restMarkerHovered, setRestMarkerHovered] = useState(false);
  const [hoveredFraction, setHoveredFraction] = useState<number | null>(null);

  const clearTrackHover = useCallback(() => {
    setRestMarkerHovered(false);
    setHoveredFraction(null);
  }, []);

  const handleTrackMouseMove = useCallback((e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const half = MARKER_HIT_SIZE / 2;
    if (e.buttons !== 0 || Math.abs(e.clientY - rect.top - SLIDER_RAIL_CENTER_PX) > half) {
      clearTrackHover();
      return;
    }
    setRestMarkerHovered(restBarPercent !== undefined && Math.abs(x - (restBarPercent / 100) * rect.width) <= half);
    const isOnHandle = (e.target as Element).closest('.ant-slider-handle') !== null;
    setHoveredFraction(isOnHandle ? null : Math.max(0, Math.min(1, x / rect.width)));
  }, [restBarPercent, clearTrackHover]);

  const step = showDegrees ? 0.1 : 0.001;

  /** The value a click there sends. Like the Slider: whole steps from the minimum, or the maximum when it is nearer. */
  const sliderValueAt = (fraction: number): number => {
    const value = minDisplay + fraction * (maxDisplay - minDisplay);
    const stepped = minDisplay + Math.round((value - minDisplay) / step) * step;
    const snapped = maxDisplay - value <= Math.abs(stepped - value) ? maxDisplay : stepped;
    // The limits have at most this many digits: the rest is floating point noise, which could tip the display rounding.
    return Number(snapped.toFixed(showDegrees ? 2 : 3));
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
            onMouseLeave={clearTrackHover}
            onMouseDown={clearTrackHover}
          >
            <ReadOnlyHint reason={readOnlyReason} block>
              <Slider
                min={minDisplay}
                max={maxDisplay}
                step={step}
                value={currentDisplay}
                onChange={(value) => handleSliderChange(convertInputValue(value))}
                onChangeComplete={(value) => handleSliderAfterChange(convertInputValue(value))}
                disabled={disabled}
                className={movingValue === undefined ? undefined : 'joint-slider-moving'}
                style={{ margin: 0 }}
                tooltip={{
                  formatter: (value) => formatDisplayValue(value ?? 0),
                  placement: 'top'
                }}
              />
            </ReadOnlyHint>
            {!disabled && hoveredFraction !== null && (
              <SliderHoverValue from={(currentDisplay - minDisplay) / (maxDisplay - minDisplay)} to={hoveredFraction}>
                {formatDisplayValue(sliderValueAt(hoveredFraction))}
              </SliderHoverValue>
            )}
            {restBarPercent !== undefined && (
              <TrackMarker
                percent={restBarPercent}
                top={SLIDER_RAIL_CENTER_PX}
                onRail
                open={restMarkerHovered}
                color={UI_TEXT_SECONDARY_MUTED}
                label="Default"
                valueText={formatMarkerValue(joint.restValue!)}
                description="Rest position of this joint: where the reset button sends it back to."
              />
            )}
            {actualBarPercent !== undefined && (
              <TrackMarker
                percent={actualBarPercent}
                top={19}
                color={UI_ACCENT_BLUE}
                label="Actual"
                valueText={formatMarkerValue(joint.actualValue!)}
                description="Real position reported by the simulator: it may lag behind the value you command."
              />
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <ReadOnlyHint reason={readOnlyReason}>
            <InputNumber
              min={minDisplay}
              max={maxDisplay}
              step={step}
              value={currentDisplay}
              onChange={(value) => handleInputChange(convertInputValue(value || 0))}
              disabled={disabled}
              size="small"
              style={{ width: 100 }}
              addonAfter={showDegrees ? '°' : 'rad'}
            />
          </ReadOnlyHint>

          {onReset && (
            <ReadOnlyHint reason={readOnlyReason}>
              <Button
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
                title={disabled
                  ? undefined
                  : `Reset ${joint.displayName ?? joint.name} to its rest value`}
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
