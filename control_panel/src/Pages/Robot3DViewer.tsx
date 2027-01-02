/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, { useRef, useState, useEffect, useLayoutEffect, useMemo, useCallback, useContext } from 'react';
import { Canvas, useThree, useFrame } from '@react-three/fiber';
import { OrbitControls, Grid, PerspectiveCamera, OrthographicCamera } from '@react-three/drei';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import * as THREE from 'three';
import type { URDFRobot } from 'urdf-loader';
import { MoreOutlined } from '@ant-design/icons';
import { Grid as AntGrid, Slider, Tooltip, Typography } from 'antd';
import { RobotFKModel } from '../Components/RobotFKModel';
import { JointDrag } from '../Components/JointDrag';
import { JointRotationGizmo } from '../Components/JointRotationGizmo';
import { JointEffortGauges } from '../Components/JointEffortGauges';
import { JointTemperatureReadout } from '../Components/JointTemperatureReadout';
import { JointEffortDebug } from '../Components/JointEffortDebug';
import { overheatMock } from '../Services/overheatMock';
import { JointReadingsLine } from '../Components/JointReadingsLine';
import { RobotGhost } from '../Components/RobotGhost';
import { useGhostRobot } from '../hooks/useGhostRobot';
import { setGhostVisible, useGhostVisible } from '../hooks/useGhostVisible';
import { useTeleopGhostVisible } from '../hooks/useTeleopGhostVisible';
import { useGhostOpacity } from '../hooks/useGhostOpacity';
import { GhostOpacitySlider } from '../Components/GhostOpacitySlider';
import { LoadingBar } from '../Components/LoadingBar';
import { useTargetPose } from '../hooks/useTargetPose';
import { useIsJointMoving } from '../hooks/useJointMove';
import { useGizmoJoint } from '../hooks/useGizmoJoint';
import { ViewCube } from '../Components/ViewCube';
import { ViewSettingsButton } from '../Components/ViewSettingsButton';
import { CameraViewTween, type ViewRequest } from '../Components/CameraViewTween';
import { RenderOnChange } from '../Components/RenderOnChange';
import { MeshQualitySelect } from '../Components/MeshQualitySelect';
import { usePersistentBoolean } from '../hooks/usePersistentBoolean';
import { useThemeColors3D } from '../hooks/useThemeColors3D';
import { OVERHEATED_COLOR } from '../Constants/theme';
import { targetsOverheatedJoint } from '../Utils/targetPose';
import { MotorOverheatContext } from '../contexts/MotorOverheatContext';
import {
    findJointForLink,
    getActuatedJointNames,
    getLinkBoundingBox,
    isURDFVisual,
    resolveActuatedLinkName,
    urdfNameOf,
} from '../Utils/robotModel.utils';
import {
    CAMERA_FOV,
    DEFAULT_CAMERA,
    DEFAULT_VIEW_DIRECTION,
    MAX_CAMERA_DISTANCE,
    type Vec3,
    MIN_CAMERA_DISTANCE,
    distanceForZoom,
    followBase,
    getRobotBoundingBox,
    zoomForDistance,
} from '../Utils/camera.utils';
import { StreamSwitch } from '../Components/StreamSwitch';
import { useRobotModel } from '../hooks/useRobotModel';
import { useRosConnection } from '../hooks/useRosConnection.hook';
import { useThrottledJointAngles } from '../hooks/useThrottledJointAngles';
import { useHeld } from '../hooks/useSwitchHold';
import { useChangedJointReadings, useThrottledReadings } from '../hooks/useThrottledJointReadings';
import { subscribeToEffortReporting, subscribeToJointLoads } from '../Services/ros/handlers/DynamicJointState.handler';
import { createEffortHeatMap } from '../Utils/effortHeatMap';
import { canHover } from '../Utils/canHover';
import { hasEffortFeedback, isMobileBase } from '../Utils/robotCapabilities';
import { LOAD_NOISE } from '../Utils/servoNoise';
import { ControlModeHandler } from '../Services/ros/handlers/ControlMode.handler';
import { useFollowerArm } from '../features/hardwareConfiguration/calibration/useFollowerArm';
import type { JointControlState } from '../Constants/robotTypes';
import {
    UI_TEXT_PRIMARY_ON_DARK,
    UI_TEXT_SECONDARY_MUTED,
} from '../Constants/uiTheme.ts';

const { Text } = Typography;

const STORAGE_KEY_UNSELECTED_OPACITY = 'lucy_3d_unselected_opacity';
const STORAGE_KEY_ORTHOGRAPHIC = 'lucy_3d_orthographic';
const STORAGE_KEY_GIZMO = 'lucy_3d_gizmo';

const getInitialUnselectedOpacity = (): number => {
    try {
        const saved = localStorage.getItem(STORAGE_KEY_UNSELECTED_OPACITY);
        if (saved !== null) {
            const parsed = parseFloat(saved);
            if (!isNaN(parsed) && parsed >= 0 && parsed <= 1) {
                return parsed;
            }
        }
    } catch {
        // Fallback to default
    }
    return 0.25;
};

const OVERLAY_MARGIN_PX = 10;
const SETTINGS_BOX_WIDTH = 165;
const ICON_BOX_WIDTH = 44;
const VIEW_CUBE_GAP_PX = 6;
const FOCUS_COLOR = 'var(--color-highlight)';
const MOUSE_HINTS = [
    'L-drag · rotate',
    'scroll · zoom',
    'R-drag · pan',
    'dbl-click part · focus & follow',
    'dbl-click space · unfocus',
    'click cube · snap view',
];
const GRAB_HINTS = ['drag part · move its joint (control on)'];
const GIZMO_HINTS = [
    'click part · joint gizmo (control on)',
    'click space · hide gizmo',
    'drag ring · set joint target',
];

const savedCamera: { position: Vec3; target: Vec3; zoom?: number } = {
    position: [...DEFAULT_CAMERA.position],
    target: [...DEFAULT_CAMERA.target],
};
let framedRobot: URDFRobot | null = null;

const isEditableTarget = (target: EventTarget | null): boolean =>
    target instanceof HTMLElement
    && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName));

/** Shared chrome for the floating overlay panels (each adds its own position). */
const OVERLAY_BOX: React.CSSProperties = {
    position: 'absolute',
    bottom: OVERLAY_MARGIN_PX,
    left: OVERLAY_MARGIN_PX,
    fontFamily: 'monospace',
    fontSize: 11,
    color: UI_TEXT_PRIMARY_ON_DARK,
    display: 'flex',
    flexDirection: 'column-reverse',
};

const SWITCH_ROW: React.CSSProperties = {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6,
};

const SwitchRow: React.FC<{
    label: string;
    /** What the switch does: the label alone is a terse all-caps keyword. */
    tooltip: string;
    choices?: [string, string];
    value: boolean;
    onChange: (value: boolean) => void;
}> = ({ label, tooltip, choices, value, onChange }) => (
    <Tooltip title={canHover ? tooltip : undefined} placement="left">
        <div style={SWITCH_ROW}>
            <span style={{ color: UI_TEXT_SECONDARY_MUTED }}>{label}</span>
            <StreamSwitch labelA={choices?.[0]} labelB={choices?.[1]} value={value} onChange={onChange} />
        </div>
    </Tooltip>
);

/** Matches the `.collapsible-body` transition in index.css. */
const COLLAPSE_DURATION_MS = 250;

const CollapsibleOverlay: React.FC<{
    title: string;
    /** Stands for the title while collapsed. */
    icon?: React.ReactNode;
    style?: React.CSSProperties;
    gap?: number;
    children: React.ReactNode;
}> = ({ title, icon, style, gap = 4, children }) => {
    const [expanded, setExpanded] = useState(false);
    const [narrow, setNarrow] = useState(true);
    const narrowTimerRef = useRef<number | undefined>(undefined);
    useEffect(() => () => window.clearTimeout(narrowTimerRef.current), []);

    const toggle = () => {
        window.clearTimeout(narrowTimerRef.current);
        if (expanded) {
            setExpanded(false);
            narrowTimerRef.current = window.setTimeout(() => setNarrow(true), COLLAPSE_DURATION_MS);
        } else {
            setNarrow(false);
            setExpanded(true);
        }
    };

    const isIconOnly = !!icon && narrow;

    return (
        <div
            className={`chamfer-box viewer-overlay-box collapsible${expanded ? ' expanded' : ''}${narrow ? ' narrow' : ''}`}
            style={{ ...OVERLAY_BOX, ...style, ...(isIconOnly && { width: ICON_BOX_WIDTH }) }}
            onClick={expanded ? undefined : toggle}
        >
            <div
                role="button"
                tabIndex={0}
                aria-expanded={expanded}
                aria-label={isIconOnly ? title : undefined}
                className="collapsible-header"
                onClick={e => {
                    e.stopPropagation();
                    toggle();
                }}
                onKeyDown={e => {
                    if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        toggle();
                    }
                }}
                title={expanded ? `Collapse ${title.toLowerCase()}` : `Expand ${title.toLowerCase()}`}
            >
                {isIconOnly ? <span className="collapsible-icon">{icon}</span> : (
                    <>
                        <span className="collapsible-chevron" aria-hidden>
                            <svg viewBox="0 0 10 10"><path d="M1.5 0L10 5L1.5 10Z" fill="currentColor" /></svg>
                        </span>
                        <span className="collapsible-title">{title}</span>
                    </>
                )}
            </div>
            <div className="collapsible-body">
                <div className="collapsible-body-inner" style={{ gap }}>
                    {children}
                </div>
            </div>
        </div>
    );
};

const ViewSettings: React.FC<{
    isMobile: boolean;
    children: React.ReactNode;
}> = ({ isMobile, children }) => (isMobile ? <ViewSettingsButton>{children}</ViewSettingsButton> : (
    <CollapsibleOverlay
        title="VIEW SETTINGS"
        icon={<MoreOutlined />}
        style={{ left: 'auto', right: OVERLAY_MARGIN_PX, width: SETTINGS_BOX_WIDTH }}
        gap={6}
    >
        {children}
    </CollapsibleOverlay>
));

const LOADING_BAR: React.CSSProperties = { position: 'absolute', top: 0, left: 0, right: 0, zIndex: 3 };
const BADGE_ROW: React.CSSProperties = { display: 'flex', alignItems: 'center', gap: 10, whiteSpace: 'nowrap' };

const InfoBadge: React.FC<{
    label: string;
    partName: string;
    jointName?: string;
    onUnfocus?: () => void;
    children?: React.ReactNode;
    details?: React.ReactNode;
}> = ({ label, partName, jointName, onUnfocus, children, details }) => (
    <div
        className="chamfer-box viewer-overlay-box"
        style={{
            position: 'absolute',
            bottom: 56,
            left: '50%',
            transform: 'translateX(-50%)',
            padding: '6px 14px',
            fontFamily: 'monospace',
            fontSize: 11,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 4,
            zIndex: 10,
            pointerEvents: 'none',
            // chamfer-box draws its border from this variable
            '--frame': FOCUS_COLOR,
        } as React.CSSProperties}
    >
        <div style={BADGE_ROW}>
        <span style={{ color: UI_TEXT_SECONDARY_MUTED, fontSize: 10 }}>{label}</span>
        <span style={{ color: FOCUS_COLOR, fontWeight: 'bold' }}>{partName}</span>
        {jointName && (
            <>
                <span style={{ color: UI_TEXT_SECONDARY_MUTED, fontSize: 10, marginLeft: 6 }}>JOINT:</span>
                <span style={{ color: UI_TEXT_PRIMARY_ON_DARK, fontWeight: 'bold' }}>{jointName}</span>
            </>
        )}
        {children}
        {onUnfocus && (
            <button
                onClick={onUnfocus}
                style={{
                    marginLeft: 6,
                    padding: '1px 6px',
                    background: 'transparent',
                    border: `1px solid ${FOCUS_COLOR}`,
                    color: FOCUS_COLOR,
                    cursor: 'pointer',
                    fontSize: 10,
                    fontFamily: 'monospace',
                    borderRadius: 2,
                    pointerEvents: 'auto',
                }}
                title="Stop following this part"
            >
                UNFOCUS
            </button>
        )}
        </div>
        {details && <div style={BADGE_ROW}>{details}</div>}
    </div>
);

interface CameraFollowControllerProps {
    robot: URDFRobot | null;
    selectedPartName: string | null;
    controlsRef: React.RefObject<OrbitControlsImpl | null>;
}

const CameraFollowController: React.FC<CameraFollowControllerProps> = ({
    robot,
    selectedPartName,
    controlsRef,
}) => {
    const get = useThree(s => s.get);
    const orbitControls = useThree(s => s.controls);
    const viewportHeight = useThree(s => s.size.height);
    const startZoomRef = useRef<number>(1);
    const targetZoomRef = useRef<number | null>(null);
    const localCenterRef = useRef<THREE.Vector3>(new THREE.Vector3());
    const lastWorldCenterRef = useRef<THREE.Vector3>(new THREE.Vector3());
    const isTransitioningRef = useRef<boolean>(false);
    const transitionProgressRef = useRef<number>(0);
    const startCamPosRef = useRef<THREE.Vector3>(new THREE.Vector3());
    const startTargetRef = useRef<THREE.Vector3>(new THREE.Vector3());
    const desiredOffsetRef = useRef<THREE.Vector3>(new THREE.Vector3());

    const framedPartRef = useRef<{ robotName: string | null; partName: string } | null>(null);

    const isUserInteractingRef = useRef<boolean>(false);

    useEffect(() => {
        const controls = controlsRef.current;
        if (!controls) return;

        const handleStart = () => {
            isUserInteractingRef.current = true;
        };
        const handleEnd = () => {
            isUserInteractingRef.current = false;
        };

        controls.addEventListener('start', handleStart);
        controls.addEventListener('end', handleEnd);
        return () => {
            controls.removeEventListener('start', handleStart);
            controls.removeEventListener('end', handleEnd);
        };
    }, [controlsRef, orbitControls]);

    useEffect(() => {
        if (!robot || !selectedPartName) {
            isTransitioningRef.current = false;
            framedPartRef.current = null;
            return;
        }

        const link = robot.links[selectedPartName];
        if (!link) return;

        // The same robot on another backend is a new model: the user keeps the zoom they chose.
        const framed = framedPartRef.current;
        if (framed?.robotName === robot.robotName && framed.partName === selectedPartName) return;
        framedPartRef.current = { robotName: robot.robotName, partName: selectedPartName };

        robot.updateMatrixWorld(true);
        link.updateWorldMatrix(true, false);

        const box = getLinkBoundingBox(link);
        const worldCenter = box.getCenter(new THREE.Vector3());
        localCenterRef.current = link.worldToLocal(worldCenter.clone());
        lastWorldCenterRef.current.copy(worldCenter);

        const controls = controlsRef.current;
        const camera = get().camera;
        if (controls) {
            startTargetRef.current.copy(controls.target);
            startCamPosRef.current.copy(camera.position);

            const size = box.getSize(new THREE.Vector3());
            const radius = Math.max(size.x, size.y, size.z, 0.05) / 2;
            const framingDist = THREE.MathUtils.clamp(radius * 3.5, 0.35, 3.0);

            const rawDir = camera.position.clone().sub(controls.target);
            const dir = rawDir.lengthSq() < 0.0001
                ? new THREE.Vector3(0, 0.5, 1).normalize()
                : rawDir.normalize();

            desiredOffsetRef.current.copy(dir.multiplyScalar(framingDist));
            // Ortho size doesn't depend on distance, so frame the part through zoom
            if (camera instanceof THREE.OrthographicCamera) {
                startZoomRef.current = camera.zoom;
                targetZoomRef.current = zoomForDistance(framingDist, viewportHeight);
            } else {
                targetZoomRef.current = null;
            }
            isTransitioningRef.current = true;
            transitionProgressRef.current = 0;
        }
        // Resizing must not re-trigger the framing transition
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [robot, selectedPartName, get, controlsRef]);

    useFrame(({ camera, invalidate }, delta) => {
        const controls = controlsRef.current;
        if (!controls || !selectedPartName || !robot) return;

        const link = robot.links[selectedPartName];
        if (!link) return;

        link.updateWorldMatrix(true, false);
        const currentWorldCenter = link.localToWorld(localCenterRef.current.clone());

        if (isTransitioningRef.current) {
            const DURATION = 0.45;
            transitionProgressRef.current += delta / DURATION;
            const rawT = Math.min(1, transitionProgressRef.current);
            const ease = 1 - Math.pow(1 - rawT, 3);

            const targetCamPos = currentWorldCenter.clone().add(desiredOffsetRef.current);
            controls.target.lerpVectors(startTargetRef.current, currentWorldCenter, ease);
            camera.position.lerpVectors(startCamPosRef.current, targetCamPos, ease);
            if (targetZoomRef.current !== null && camera instanceof THREE.OrthographicCamera) {
                camera.zoom = THREE.MathUtils.lerp(startZoomRef.current, targetZoomRef.current, ease);
                camera.updateProjectionMatrix();
            }
            controls.update();
            invalidate();

            if (rawT >= 1) {
                isTransitioningRef.current = false;
                lastWorldCenterRef.current.copy(currentWorldCenter);
            }
        } else {
            if (isUserInteractingRef.current) {
                lastWorldCenterRef.current.copy(currentWorldCenter);
                return;
            }

            const displacement = currentWorldCenter.clone().sub(lastWorldCenterRef.current);
            if (displacement.lengthSq() > 0.000001) {
                controls.target.copy(currentWorldCenter);
                camera.position.add(displacement);
                controls.update();
            }
            lastWorldCenterRef.current.copy(currentWorldCenter);
        }
    });

    return null;
};

const BaseFollowController: React.FC<{
    robot: URDFRobot;
    controlsRef: React.RefObject<OrbitControlsImpl | null>;
}> = ({ robot, controlsRef }) => {
    const lastRef = useRef<THREE.Vector3 | null>(null);

    useFrame(({ camera, invalidate }) => {
        const controls = controlsRef.current;
        if (!controls) return;
        robot.updateWorldMatrix(true, false);
        const current = robot.getWorldPosition(new THREE.Vector3());
        if (lastRef.current && followBase(camera.position, controls.target, lastRef.current, current)) {
            controls.update();
            invalidate();
        }
        lastRef.current = current;
    });

    return null;
};

const CAMERA_BUTTON: React.CSSProperties = {
    flex: 1,
    whiteSpace: 'nowrap',
    padding: '3px 6px',
    background: 'transparent',
    border: '1px solid var(--color-line)',
    color: UI_TEXT_SECONDARY_MUTED,
    cursor: 'pointer',
    fontSize: 10,
    fontFamily: 'monospace',
    borderRadius: 2,
    textAlign: 'center',
};

const ProjectionSync: React.FC<{ controlsRef: React.RefObject<OrbitControlsImpl | null> }> = ({ controlsRef }) => {
    const camera = useThree(s => s.camera);
    const viewportHeight = useThree(s => s.size.height);
    const prevCameraRef = useRef<THREE.Camera | null>(null);
    const lastTargetRef = useRef(new THREE.Vector3(...savedCamera.target));

    useFrame(() => {
        const controls = controlsRef.current;
        if (controls) lastTargetRef.current.copy(controls.target);
    });

    useLayoutEffect(() => {
        const prev = prevCameraRef.current;
        prevCameraRef.current = camera;
        if (prev === camera) return;

        const target = lastTargetRef.current.clone();
        const fromPosition = prev ? prev.position.clone() : new THREE.Vector3(...savedCamera.position);
        const offset = fromPosition.clone().sub(target);
        const distance = Math.max(offset.length(), MIN_CAMERA_DISTANCE);
        const dir = offset.lengthSq() > 1e-12 ? offset.normalize() : new THREE.Vector3(0, 0, 1);

        if (camera instanceof THREE.OrthographicCamera) {
            camera.zoom = !prev && savedCamera.zoom !== undefined
                ? savedCamera.zoom
                : zoomForDistance(distance, viewportHeight);
            camera.position.copy(target).addScaledVector(dir, distance);
        } else {
            const perspectiveDistance = prev instanceof THREE.OrthographicCamera
                ? THREE.MathUtils.clamp(distanceForZoom(prev.zoom, viewportHeight), MIN_CAMERA_DISTANCE, MAX_CAMERA_DISTANCE)
                : distance;
            camera.position.copy(target).addScaledVector(dir, perspectiveDistance);
        }
        camera.lookAt(target);
        if (camera instanceof THREE.OrthographicCamera || camera instanceof THREE.PerspectiveCamera) {
            camera.updateProjectionMatrix();
        }

        const controls = controlsRef.current;
        if (controls) {
            controls.target.copy(target);
            controls.update();
        }
    }, [camera, controlsRef, viewportHeight]);

    useEffect(() => {
        const controls = controlsRef.current;
        if (!controls) return;
        controls.minZoom = zoomForDistance(MAX_CAMERA_DISTANCE, viewportHeight);
        controls.maxZoom = zoomForDistance(MIN_CAMERA_DISTANCE, viewportHeight);
    }, [camera, controlsRef, viewportHeight]);

    return null;
};

export interface Robot3DViewerProps {
    isControlOn?: boolean;
    joints?: JointControlState[];
    onJointValueChange?: (name: string, value: number) => void;
    isHandsOn?: boolean;
    noRobot?: boolean;
    isStarting?: boolean;
    /** The model still described is the one of the stack that goes away. */
    isStale?: boolean;
    /** Another robot or backend is starting: the view stays as it is until it is there. */
    isHeld?: boolean;
    /** Whether the model of the running robot is loaded, or failed to: tells when the hold may end. */
    onModelSettled?: (isSettled: boolean) => void;
}

const Robot3DViewer: React.FC<Robot3DViewerProps> = ({
    isControlOn: isControlOnProp,
    joints: liveJoints,
    onJointValueChange,
    isHandsOn = false,
    noRobot = false,
    isStarting = false,
    isStale = false,
    isHeld = false,
    onModelSettled,
}) => {
    const model = useRobotModel(!noRobot && !isStarting && !isHeld, isHeld);
    const isModelSettled = model.isDescribed && !model.loading;
    useEffect(() => onModelSettled?.(isModelSettled), [isModelSettled, onModelSettled]);
    const { progress, reload } = model;
    const robot = useHeld(noRobot || isStale || !model.isDescribed ? null : model.robot, isHeld);
    const loading = !noRobot && !isHeld && model.loading;
    const error = noRobot || isHeld ? null : model.error;
    const joints = useHeld(liveJoints, isHeld);
    const { arm: followerArm, missing: isFollowerMissing } = useHeld(useFollowerArm(), isHeld);
    const { isConnected } = useRosConnection();
    const connectedArm = useHeld(isConnected ? followerArm : undefined, isHeld);
    const isEffortReported = useHeld(useThrottledReadings(subscribeToEffortReporting, isConnected, false), isHeld);
    const jointAngles = useHeld(useThrottledJointAngles(isConnected), isHeld);
    const themeColors = useThemeColors3D();
    const motorOverheat = useHeld(useContext(MotorOverheatContext), isHeld);
    const isAiming = useIsJointMoving();
    const targetPose = useHeld(useTargetPose(isConnected), isHeld);
    const overheatedJoints = motorOverheat?.trippedJoints;
    const isGhostOverheated = useHeld(targetsOverheatedJoint(targetPose, jointAngles, overheatedJoints), targetPose === null);
    const ghost = useGhostRobot(loading ? null : robot, isGhostOverheated ? OVERHEATED_COLOR : isAiming ? themeColors.ghost : themeColors.accent);
    const ghostOpacity = useGhostOpacity();
    const isGhostVisible = useGhostVisible();
    const isTeleopGhostVisible = useTeleopGhostVisible();
    const [isDraggingPart, setIsDraggingPart] = useState(false);
    const showGhost = isDraggingPart || (isHandsOn ? isTeleopGhostVisible : isGhostVisible);
    const isMobile = !AntGrid.useBreakpoint().md;

    const [hasRosControl, setHasRosControl] = useState<boolean>(() => {
        const handler = ControlModeHandler.getInstance();
        return handler.currentControllerId !== '' && handler.currentControllerId === handler.clientId;
    });
    const [anyoneHasControl, setAnyoneHasControl] = useState<boolean>(() => ControlModeHandler.getInstance().currentControllerId !== '');

    useEffect(() => {
        const handler = ControlModeHandler.getInstance();
        return handler.onControllerChanged((activeClientId) => {
            setHasRosControl(activeClientId !== '' && activeClientId === handler.clientId);
            setAnyoneHasControl(activeClientId !== '');
        });
    }, []);

    const effectiveControlOn = isControlOnProp !== undefined ? isControlOnProp : hasRosControl;

    const [showGrid, setShowGrid] = useState(true);
    const [wireframe, setWireframe] = useState(false);
    const [showHeatMap, setShowHeatMap] = useState(true);
    const [showArrows, setShowArrows] = useState(false);
    const [debugMode, setDebugMode] = useState(false);
    const effortSupported = useMemo(() => hasEffortFeedback(robot?.urdfRobotNode), [robot]);
    const mobileBase = useMemo(() => isMobileBase(robot?.urdfRobotNode), [robot]);
    const [followRobot, setFollowRobot] = useState(true);
    const heatMapOn = showHeatMap && effortSupported && !loading && isEffortReported;
    const arrowsOn = showArrows && effortSupported;
    const showEffort = heatMapOn || arrowsOn;
    const readEfforts = arrowsOn || (heatMapOn && anyoneHasControl);
    const efforts = useHeld(useChangedJointReadings(subscribeToJointLoads, isConnected && readEfforts, 10, LOAD_NOISE), isHeld);
    const heatMap = useMemo(createEffortHeatMap, []);
    useEffect(() => () => heatMap.material.dispose(), [heatMap]);
    const unfoundMaterial = useMemo(() => new THREE.MeshStandardMaterial({ color: 0xf2f2f2, roughness: 0.7, metalness: 0 }), []);
    useEffect(() => () => unfoundMaterial.dispose(), [unfoundMaterial]);
    const showUnfound = !loading && isFollowerMissing;
    const [orthographic, setOrthographic] = usePersistentBoolean(STORAGE_KEY_ORTHOGRAPHIC);
    const [isGizmoOn, setIsGizmoOn] = usePersistentBoolean(STORAGE_KEY_GIZMO);
    const [viewRequest, setViewRequest] = useState<ViewRequest | null>(null);

    const handleSelectView = useCallback((direction: THREE.Vector3, instant = false) => {
        setViewRequest(prev => ({ id: (prev?.id ?? 0) + 1, direction, instant }));
    }, []);
    const [selectedPartName, setSelectedPartName] = useState<string | null>(null);

    const getFramingBox = useCallback((): THREE.Box3 | null => {
        if (!robot) return null;
        const link = selectedPartName ? robot.links[selectedPartName] : undefined;
        if (!link) return getRobotBoundingBox(robot);
        link.updateWorldMatrix(true, true);
        return getLinkBoundingBox(link);
    }, [robot, selectedPartName]);

    const loadedOnMountRef = useRef(robot !== null && !loading);
    const userMovedCameraRef = useRef(false);
    const viewedRobotRef = useRef<URDFRobot | null>(null);
    // The same robot on another backend keeps the view; must run before the framing below.
    useEffect(() => {
        const previous = viewedRobotRef.current;
        viewedRobotRef.current = robot;
        if (!previous) return;
        if (robot?.robotName === previous.robotName) {
            if (framedRobot === previous) framedRobot = robot;
            return;
        }
        userMovedCameraRef.current = false;
        setSelectedPartName(null);
        setHoveredPartName(null);
    }, [robot]);
    useEffect(() => {
        if (!robot || loading || framedRobot === robot) return;
        framedRobot = robot;
        if (userMovedCameraRef.current) return;
        handleSelectView(DEFAULT_VIEW_DIRECTION.clone(), loadedOnMountRef.current);
    }, [robot, loading, handleSelectView]);

    const [unselectedOpacity, setUnselectedOpacity] = useState<number>(getInitialUnselectedOpacity);

    const handleUnselectedOpacityChange = (val: number) => {
        setUnselectedOpacity(val);
        try {
            localStorage.setItem(STORAGE_KEY_UNSELECTED_OPACITY, String(val));
        } catch {
            // Ignore localStorage errors
        }
    };

    const controlsRef = useRef<OrbitControlsImpl | null>(null);

    const [hoveredPartName, setHoveredPartName] = useState<string | null>(null);

    const initialCamera = useRef({
        position: [...savedCamera.position] as Vec3,
        target: [...savedCamera.target] as Vec3,
    }).current;

    const actuatedJointNames = useMemo(() => getActuatedJointNames(joints), [joints]);

    const { gizmoJoint, toggleGizmo, hideGizmo } = useGizmoJoint(robot, actuatedJointNames, isGizmoOn && effectiveControlOn);

    const availableParts = useMemo(() => {
        if (!robot) return [];
        return Object.keys(robot.links).filter(linkName => {
            const link = robot.links[linkName];
            return link && link.children.some(isURDFVisual);
        });
    }, [robot]);

    const focusedJoint = useMemo(() => {
        if (!robot || !selectedPartName) return null;
        const link = robot.links[selectedPartName];
        if (!link) return null;
        return findJointForLink(link, robot, actuatedJointNames);
    }, [robot, selectedPartName, actuatedJointNames]);

    const hoveredJoint = useMemo(() => {
        if (!robot || !hoveredPartName) return null;
        const link = robot.links[hoveredPartName];
        if (!link) return null;
        return findJointForLink(link, robot, actuatedJointNames);
    }, [robot, hoveredPartName, actuatedJointNames]);

    const isPointerInsideRef = useRef(false);
    useEffect(() => {
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape' && isPointerInsideRef.current && !isEditableTarget(e.target)) {
                setSelectedPartName(null);
            }
        };
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, []);

    const handleControlsChange = () => {
        const controls = controlsRef.current;
        if (!controls) { return; }
        savedCamera.position = controls.object.position.toArray() as Vec3;
        savedCamera.target = controls.target.toArray() as Vec3;
        savedCamera.zoom = controls.object instanceof THREE.OrthographicCamera ? controls.object.zoom : undefined;
    };

    const handlePartSelect = (linkName: string) => {
        const link = linkName && robot ? robot.links[linkName] : undefined;
        setSelectedPartName(link && robot ? resolveActuatedLinkName(link, robot, actuatedJointNames) : linkName || null);
    };

    const handlePartDoubleClick = (partName: string) => {
        setSelectedPartName(prev => (prev === partName ? null : partName));
    };

    const handlePointerMissed = (e: MouseEvent) => {
        if (e.type === 'dblclick') setSelectedPartName(null);
        else if (e.type === 'click' && e.detail <= 1) hideGizmo();
    };

    const handleFollowToggle = () => {
        const controls = controlsRef.current;
        if (!followRobot && controls) handleSelectView(controls.object.position.clone().sub(controls.target));
        setFollowRobot(on => !on);
    };

    const handleResetCamera = () => {
        setSelectedPartName(null);
        handleSelectView(DEFAULT_VIEW_DIRECTION.clone());
    };

    const jointDragOptions = { isControlOn: effectiveControlOn, joints, onJointValueChange, onDraggingChange: setIsDraggingPart };

    return (
        <div
            style={{ width: '100%', height: '100%', position: 'relative', border: '1px solid var(--color-line)' }}
            onPointerEnter={() => { isPointerInsideRef.current = true; }}
            onPointerLeave={() => { isPointerInsideRef.current = false; }}
        >
            {loading && (robot || !isStarting) && <div style={LOADING_BAR}><LoadingBar progress={progress} /></div>}
            <Canvas
                frameloop="demand"
                style={{ width: '100%', height: '100%', background: 'var(--color-main)', flex: 1 }}
                onPointerMissed={handlePointerMissed}
            >
                {orthographic ? (
                    <OrthographicCamera makeDefault position={initialCamera.position} near={-50} far={500} />
                ) : (
                    <PerspectiveCamera makeDefault position={initialCamera.position} fov={CAMERA_FOV} near={0.1} far={500} />
                )}
                <ambientLight intensity={0.6} />
                <directionalLight position={[10, 10, 5]} intensity={1} castShadow shadow-mapSize={[2048, 2048]} />
                <pointLight position={[-10, -10, -5]} intensity={0.5} color={themeColors.accent} />

                {showGrid && robot && (
                    <Grid
                        args={[30, 30]}
                        cellSize={1}
                        cellThickness={0}
                        sectionSize={2}
                        sectionThickness={1}
                        sectionColor={themeColors.text}
                        fadeDistance={mobileBase ? 30 : 20}
                        fadeStrength={mobileBase ? 3 : 1}
                        infiniteGrid={mobileBase}
                        followCamera={mobileBase}
                    />
                )}

                {robot && (
                    <JointDrag {...jointDragOptions} isControlOn={effectiveControlOn && !isGizmoOn} robot={robot} ghost={ghost} actuatedJointNames={actuatedJointNames}>
                        <RobotFKModel
                            key={robot.uuid}
                            robot={robot}
                            jointAngles={jointAngles}
                            arm={connectedArm}
                            wireframe={wireframe}
                            selectedPartName={selectedPartName}
                            unselectedOpacity={unselectedOpacity}
                            focusColor={themeColors.accent}
                            onPartClick={toggleGizmo}
                            onPartDoubleClick={handlePartDoubleClick}
                            onPartHover={setHoveredPartName}
                            hoveredPartName={hoveredPartName}
                            partCursor={!effectiveControlOn ? 'auto' : isGizmoOn ? 'pointer' : 'grab'}
                            actuatedJointNames={actuatedJointNames}
                            overheatedJointNames={overheatedJoints}
                            heatMaterial={heatMapOn ? heatMap.material : showUnfound ? unfoundMaterial : undefined}
                            motorTemperatures={heatMapOn ? motorOverheat?.temperatures : undefined}
                        >
                            {ghost && showGhost && <RobotGhost ghost={ghost} robot={robot} pose={targetPose} opacity={ghostOpacity} isDragged={isDraggingPart} />}
                        </RobotFKModel>
                    </JointDrag>
                )}
                {isGizmoOn && (
                    <JointRotationGizmo
                        {...jointDragOptions}
                        joint={gizmoJoint}
                        colors={gizmoJoint && overheatedJoints?.has(urdfNameOf(gizmoJoint))
                            ? { ...themeColors, accent: OVERHEATED_COLOR, active: OVERHEATED_COLOR, ghost: OVERHEATED_COLOR }
                            : themeColors}
                    />
                )}

                {robot && showEffort && <JointEffortGauges robot={robot} efforts={efforts} heatSources={heatMap.sources} showArrows={arrowsOn} />}

                <CameraFollowController
                    robot={robot}
                    selectedPartName={selectedPartName}
                    controlsRef={controlsRef}
                />
                {robot && mobileBase && followRobot && !selectedPartName && (
                    <BaseFollowController robot={robot} controlsRef={controlsRef} />
                )}

                <OrbitControls
                    ref={controlsRef}
                    makeDefault
                    target={initialCamera.target}
                    onChange={handleControlsChange}
                    onStart={() => { userMovedCameraRef.current = true; }}
                    enablePan
                    enableZoom
                    enableRotate
                    dampingFactor={0.1}
                    minDistance={MIN_CAMERA_DISTANCE}
                    maxDistance={MAX_CAMERA_DISTANCE}
                />

                <ProjectionSync controlsRef={controlsRef} />
                <RenderOnChange />
                <CameraViewTween
                    request={viewRequest}
                    controlsRef={controlsRef}
                    getFramingBox={getFramingBox}
                    anchor={robot && mobileBase && followRobot && !selectedPartName ? robot : null}
                />
                {!isMobile && robot && (
                    <ViewCube
                        colors={themeColors}
                        onSelectView={handleSelectView}
                        rightInset={OVERLAY_MARGIN_PX + ICON_BOX_WIDTH + VIEW_CUBE_GAP_PX}
                        bottomInset={OVERLAY_MARGIN_PX}
                    />
                )}
            </Canvas>

            {error && (
                <div
                    className="chamfer-box viewer-overlay-box"
                    role="alert"
                    style={{
                        position: 'absolute',
                        bottom: OVERLAY_MARGIN_PX,
                        left: '50%',
                        transform: 'translateX(-50%)',
                        maxWidth: '50%',
                        padding: '6px 14px',
                        fontFamily: 'monospace',
                        fontSize: 11,
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        gap: 4,
                        zIndex: 11,
                        '--frame': 'var(--color-status-error)',
                    } as React.CSSProperties}
                >
                    {error.split('\n').map((line, i) => (
                        <Text key={i} style={{ color: UI_TEXT_PRIMARY_ON_DARK, fontSize: 11, textAlign: 'center' }}>
                            {line}
                        </Text>
                    ))}
                    <button onClick={reload} style={{ fontFamily: 'monospace', cursor: 'pointer' }}>Retry</button>
                </div>
            )}

            {/* Controls hint — bottom-left */}
            {!isMobile && robot && (
                <CollapsibleOverlay title="HELP" style={{ userSelect: 'none' }}>
                    <div style={{ color: UI_TEXT_SECONDARY_MUTED, fontSize: 10, lineHeight: 1.6 }}>
                        {[...MOUSE_HINTS, ...(isGizmoOn ? GIZMO_HINTS : GRAB_HINTS)].map(hint => <div key={hint}>• {hint}</div>)}
                    </div>
                </CollapsibleOverlay>
            )}

            <MotorOverheatContext.Provider value={motorOverheat}>
                {debugMode && <JointEffortDebug isConnected={isConnected} />}

                {/* Hovered joint / followed part badge — bottom-center */}
                {hoveredPartName && hoveredJoint ? (
                    <InfoBadge label="HOVER:" partName={hoveredPartName} jointName={urdfNameOf(hoveredJoint)}>
                        <JointTemperatureReadout jointName={urdfNameOf(hoveredJoint)} />
                    </InfoBadge>
                ) : selectedPartName && (
                    <InfoBadge
                        label="FOLLOWING:"
                        partName={selectedPartName}
                        jointName={focusedJoint ? urdfNameOf(focusedJoint) : undefined}
                        onUnfocus={() => setSelectedPartName(null)}
                        details={focusedJoint && <JointReadingsLine jointName={urdfNameOf(focusedJoint)} isConnected={isConnected} />}
                    />
                )}
            </MotorOverheatContext.Provider>

            {/* Settings, bottom-right, beside the view cube */}
            {robot && <ViewSettings isMobile={isMobile}>
                {/* Part selector & transparency of unselected parts */}
                {availableParts.length > 0 && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                            <span style={{ color: UI_TEXT_SECONDARY_MUTED, fontSize: 10 }}>PART FOCUS</span>
                            <select
                                value={selectedPartName || ''}
                                onChange={e => handlePartSelect(e.target.value)}
                                style={{
                                    width: '100%',
                                    background: 'var(--color-main)',
                                    border: '1px solid var(--color-line)',
                                    color: selectedPartName ? FOCUS_COLOR : UI_TEXT_PRIMARY_ON_DARK,
                                    fontFamily: 'monospace',
                                    fontSize: 10,
                                    padding: '2px 4px',
                                    borderRadius: 2,
                                    cursor: 'pointer',
                                }}
                            >
                                <option value="">(None - Free view)</option>
                                {availableParts.map(name => (
                                    <option key={name} value={name}>{name}</option>
                                ))}
                            </select>
                        </div>

                        {/* Transparency of unselected parts slider */}
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                                <span style={{ color: selectedPartName ? 'var(--color-highlight)' : UI_TEXT_SECONDARY_MUTED, fontSize: 10 }}>
                                    OTHER OPACITY
                                </span>
                                <span style={{ color: selectedPartName ? 'var(--color-highlight)' : UI_TEXT_SECONDARY_MUTED, fontSize: 10 }}>
                                    {Math.round(unselectedOpacity * 100)}%
                                </span>
                            </div>
                            <Slider
                                min={0}
                                max={1}
                                step={0.05}
                                value={unselectedOpacity}
                                onChange={handleUnselectedOpacityChange}
                                style={{ margin: 0 }}
                                tooltip={{ open: false }}
                            />
                        </div>
                    </div>
                )}

                <SwitchRow
                    label="MOVE"
                    tooltip="Grab: drag a part. Gizmo: click a part, then drag its ring."
                    choices={['GRAB', 'GIZMO']}
                    value={isGizmoOn}
                    onChange={setIsGizmoOn}
                />
                <SwitchRow label="GHOST" tooltip="Show where the robot is heading" value={isGhostVisible} onChange={setGhostVisible} />
                <GhostOpacitySlider enabled={isGhostVisible} />
                <SwitchRow label="WIRE" tooltip="Show the robot as a wireframe" value={wireframe} onChange={setWireframe} />
                <SwitchRow label="GRID" tooltip="Show the floor grid" value={showGrid} onChange={setShowGrid} />
                <SwitchRow label="ORTHO" tooltip="Orthographic camera: no perspective, sizes stay true at any depth" value={orthographic} onChange={setOrthographic} />
                {effortSupported && (
                    <>
                        <SwitchRow label="HEATMAP" tooltip="Colour each part by the effort its servos produce" value={showHeatMap} onChange={setShowHeatMap} />
                        <SwitchRow label="ARROWS" tooltip="Show an arrow on each joint for the effort its servo produces" value={showArrows} onChange={setShowArrows} />
                    </>
                )}
                <SwitchRow label="DEBUG" tooltip="Show the raw joint readings, and buttons to simulate an overheated motor" value={debugMode} onChange={(on) => { setDebugMode(on); if (!on) overheatMock.clear(); }} />
                <MeshQualitySelect />

                <div style={{ display: 'flex', gap: 4, marginTop: 2 }}>
                    {mobileBase && (
                        <button
                            className="viewer-camera-btn"
                        onClick={handleFollowToggle}
                            aria-pressed={followRobot}
                            style={followRobot
                                ? { ...CAMERA_BUTTON, flex: 'none', borderColor: FOCUS_COLOR, color: FOCUS_COLOR }
                                : { ...CAMERA_BUTTON, flex: 'none' }}
                            title="Keep the camera on the robot as it drives"
                        >
                            FOLLOW
                        </button>
                    )}
                    <button
                        className="viewer-camera-btn"
                        onClick={handleResetCamera}
                        style={CAMERA_BUTTON}
                        title="Reset camera to default position"
                    >
                        RESET CAMERA
                    </button>
                </div>
            </ViewSettings>}
        </div>
    );
};

export default Robot3DViewer;
