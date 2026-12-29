/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React, {
    useState,
    useRef,
    useEffect,
    useCallback,
    useContext,
    useMemo,
    useSyncExternalStore,
} from 'react';
import { FollowerCalibrationBadge } from '../features/hardwareConfiguration/calibration/FollowerCalibrationBadge.tsx';
import { armUnreachable, controlUnavailableReason } from '../features/hardwareConfiguration/calibration/calibrationGate.ts';
import { useCalibrationIdentity } from '../features/hardwareConfiguration/calibration/useFollowerArm.ts';
import { Typography, Space, Button, Card, Grid, Tooltip, message } from 'antd';
import { ExtensionsIcon } from '../Components/ExtensionsIcon.tsx';

import { JointStateHandler } from "../Services/ros/handlers/JointState.handler";
import { JointMoveContext, createJointMoveStore } from '../hooks/useJointMove';
import { ControlModeHandler } from "../Services/ros/handlers/ControlMode.handler";
import { RosService } from '../Services/ros/ros.service.ts';

import { useRosConnection } from "../hooks/useRosConnection.hook";
import { robotComponents, useModuleWindows, type ControlPage } from '../features/panelModules.ts';
import { RobotComponentStack } from '../Components/ControlPage/RobotComponentStack.tsx';
import { useCloseOnRosDisconnect } from '../hooks/useCloseOnRosDisconnect.ts';
import { useRobotSelection } from '../hooks/useRobotSelection.ts';
import { useLucyModules } from '../hooks/useLucyModules.ts';
import { useLucydRobotSelection } from '../hooks/useLucydRobotSelection.ts';
import { backendModule } from '../Services/lucyd/launch.ts';
import { useStackStatus } from '../hooks/useStackStatus.ts';
import { useRobotWait } from '../hooks/useRobotWait.ts';
import { useHeld, useSwitchHold } from '../hooks/useSwitchHold.ts';
import { usePublishTargetPose } from '../hooks/usePublishTargetPose.ts';
import { useActiveHardwareRos } from '../contexts/ActiveHardwareRosContext';
import { useRobotInstancesContext } from '../contexts/RobotInstancesContext.tsx';
import { useShareSwitchHold } from '../contexts/SwitchHoldContext.tsx';

import type { JointControlState } from '../Constants/robotTypes';
import {
    DEFAULT_ACTUATOR_MAPPING,
    clampServoRad,
    jointRadToServoRad,
    servoRadToJointRad,
    type ActuatorMapping,
} from '../Utils/actuatorJointMapping';
import { describeClient } from '../Utils/clientIdentity';
import {
    DEFAULT_JOINT_SLIDER_BOUNDS_RAD,
    DEFAULT_JOINT_SLIDER_VALUE_RAD,
} from '../Constants/hardwareConfigDefaults';

import { MotorOverheatAlert } from "../Components/MotorOverheatAlert";
import { PowerDrawBadge } from "../Components/PowerDrawBadge";
import { MotorOverheatContext } from "../contexts/MotorOverheatContext";
import { useMotorOverheatGuard } from "../hooks/useMotorOverheatGuard";
import { takeControlFromCurrentPose } from "../Services/ros/takeControlFromCurrentPose";
import { withJointsEncoderFeedback } from "../Utils/jointFeedback.utils";
import { MovableModal } from '../Components/MovableModal';
import { isAutoConnectEnabled, isShowDegreesEnabled } from '../Components/SettingsModal';
import type { ControllerJointConfig } from '../Constants/rosConfig';
import {
    UI_ACCENT_GREEN,
    UI_BORDER_SOFT,
    UI_COLOR_TRANSPARENT,
    UI_TEXT_ON_ACCENT,
    UI_TEXT_PRIMARY_ON_DARK,
    UI_TEXT_SUBTLE,
    UI_WARNING,
} from '../Constants/uiTheme.ts';
import { getScreenPadding } from '../Constants/theme.ts';
import { HeaderHeightContext } from '../contexts/HeaderHeightContext.ts';
import PaginatedJointCategories from '../Components/ControlPage/PaginatedJointCategories.tsx';
import { CONTROL_OFF_HINT } from '../Components/ControlPage/ReadOnlyHint.tsx';
import Robot3DViewer from './Robot3DViewer.tsx';
import ResizablePanels from '../Components/ControlPage/ResizablePanels.tsx';
import { JoystickOutlined } from '../Components/ControlPage/JoystickIcon.tsx';
import { ControlToggleButton } from '../Components/ControlPage/ControlToggleButton.tsx';
import { FailedStartNotice } from '../Components/ControlPage/FailedStartNotice.tsx';
import { LaunchToolbar } from '../Components/ControlPage/LaunchToolbar.tsx';
import { UsbArmNotice } from '../Components/ControlPage/UsbArmNotice.tsx';
import { switchBlockedReason } from '../Utils/robotSwitchRules.ts';
import { robotLabel } from '../Utils/robotPackages.ts';
import { ChangeBackendModal } from '../Components/ControlPage/ChangeBackendModal.tsx';
import { ManageModulesModal } from '../Components/ControlPage/ManageModulesModal.tsx';
import { addonModules, backendModules, robotModules } from '../Utils/manageModules.ts';
import { backendLabel, HARDWARE_BACKEND } from '../Utils/backendSwitchMenu.ts';
import { JointPanelSkeleton } from '../Components/ControlPage/JointPanelSkeleton.tsx';
import { RobotWaitNotice } from '../Components/ControlPage/RobotWaitNotice.tsx';
import { useMeasuredHeight } from '../hooks/useMeasuredHeight';
import { ANGLE_NOISE_RAD, withinNoise } from '../Utils/servoNoise.ts';
import { CommandRail, COMMAND_RAIL_WIDTH } from '../Components/ControlPage/CommandRail.tsx';
import type { RailGroup } from '../Components/ControlPage/CommandRail.tsx';

const { Text } = Typography;
const { useBreakpoint } = Grid;

const REFRESH_RATE = 300;
const STREAM_QUIET_MS = 500;
const SLIDER_RENDER_MS = 100;
const TAKE_CONTROL_TIMEOUT_MS = 3000;

const withJointValue = (joints: JointControlState[], name: string, value: number): JointControlState[] =>
    joints.map((joint) => (joint.name === name ? { ...joint, currentValue: value, targetValue: value } : joint));

interface ControlTakenModalProps {
    isVisible: boolean;
    fighting: boolean;
    onClose: () => void;
    onRetake: () => void;
}

const ControlTakenModal: React.FC<ControlTakenModalProps> = ({
    isVisible,
    fighting,
    onClose,
    onRetake,
}) => (
    <MovableModal
        modalName={fighting ? 'STOP FIGHTING' : 'CONTROL TAKEN'}
        isVisible={isVisible}
        onClose={onClose}
        centered
        initialSize={{ w: 560, h: 280 }}
        header={<JoystickOutlined style={{ color: UI_WARNING }} />}
        footer={
            <>
                <Button
                    type="primary"
                    icon={<JoystickOutlined />}
                    onClick={onRetake}
                    style={{
                        backgroundColor: 'var(--color-highlight-fill, var(--color-highlight))',
                        borderColor: 'var(--color-highlight-fill, var(--color-highlight))',
                        color: UI_TEXT_ON_ACCENT,
                    }}
                >
                    {fighting ? 'I WILL WIN THIS BATTLE' : 'Retake Control'}
                </Button>
                <Button
                    onClick={onClose}
                    style={{
                        backgroundColor: UI_COLOR_TRANSPARENT,
                        borderColor: UI_BORDER_SOFT,
                        color: UI_TEXT_PRIMARY_ON_DARK,
                    }}
                >
                    {fighting ? "Let's calm down" : 'Close'}
                </Button>
            </>
        }
    >
        <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <Text style={{ color: UI_TEXT_PRIMARY_ON_DARK }}>
                {fighting
                    ? 'You and another client keep taking control from each other. Maybe… talk it out?'
                    : 'Another connected client took control of the robot.'
                }
            </Text>
            <Text style={{ color: UI_TEXT_SUBTLE }}>
                {fighting
                    ? 'The robot is confused. You should be too.'
                    : <>Your control was released. Use <Text style={{ color: UI_ACCENT_GREEN }}>Retake Control</Text> to reclaim it.</>
                }
            </Text>
        </Space>
    </MovableModal>
);

function subscribeAutoConnect(onChange: () => void) {
    window.addEventListener('autoConnectChanged', onChange);
    return () => window.removeEventListener('autoConnectChanged', onChange);
}

function warnControlReleased(reason: string) {
    message.warning({ content: `Control released: ${reason}`, key: 'control-released' });
}

export const RobotControlPanel: React.FC = () => {
    const { isConnected, isDisconnected, connect } = useRosConnection();
    const isAutoConnectOn = useSyncExternalStore(subscribeAutoConnect, isAutoConnectEnabled);
    const launcherStatus = useStackStatus(isConnected);
    const launcher = useRobotSelection(isConnected, launcherStatus);
    const lucyd = useLucydRobotSelection(isConnected);
    const { isAsking: isAskingLucyd } = useRobotInstancesContext();
    const stackStatus = lucyd ? lucyd.stackStatus : launcherStatus;
    const noRobot = lucyd?.noRobot ?? false;
    const { robots, switchingTo, switchingBackend, switchTimedOut, selectRobot, selectBackend, dismissSwitch } = lucyd ?? launcher;
    const launcherModules = useLucyModules(isConnected);
    const [managing, setManaging] = useState<'robot' | 'addon' | 'backend' | null>(null);

    const {
        controllerConfigsFromActive,
        productionMode,
        activeHardwareLoading,
        activeHardwareError,
        refetchActiveHardware,
        serverRobotPackage,
        activeHardwareDoc,
    } = useActiveHardwareRos();

    const actuatorMappingByJointRef = useRef<Map<string, ActuatorMapping>>(new Map());
    const slidersProductionModeRef = useRef(productionMode);

    const [joints, setJoints] = useState<JointControlState[]>([]);
    const [jointMoveStore] = useState(createJointMoveStore);
    const jointsRef = useRef<JointControlState[]>(joints);
    const actualPositionsRef = useRef<Map<string, number>>(new Map());
    const [showDegrees, setShowDegrees] = useState(isShowDegreesEnabled);
    const [categoryOrder, setCategoryOrder] = useState<string[]>([]);
    const [activeControllerId, setActiveControllerId] = useState(
        () => ControlModeHandler.getInstance().currentControllerId
    );
    const isSending = activeControllerId === ControlModeHandler.getInstance().clientId;
    const [blockedReason, setBlockedReason] = useState(
        () => ControlModeHandler.getInstance().blockedReason
    );
    const calibrationIdentity = useCalibrationIdentity();
    const stackNotReady = stackStatus && (stackStatus.status !== 'running' || !stackStatus.ready)
        ? `Lucy is not ready (${stackStatus.label || stackStatus.status})`
        : '';
    const unavailableReason = stackNotReady || controlUnavailableReason(blockedReason, calibrationIdentity);
    const isSwitching = switchingTo !== null || switchingBackend !== null;
    const wait = useRobotWait({
        isAskingLucyd,
        isConnected,
        needsConnect: isDisconnected && !isAutoConnectOn,
        noRobot,
        isSwitching,
        switchTimedOut,
        status: stackStatus,
        robotName: robotLabel(switchingTo ?? stackStatus?.robot ?? '', robots?.names) || 'Lucy',
        hasConfig: controllerConfigsFromActive !== null,
        isConfigLoading: activeHardwareLoading,
        configError: activeHardwareError,
    });
    const [isModelSettled, setIsModelSettled] = useState(false);
    const isHeld = useSwitchHold({
        isSwitching,
        hasProblem: wait.problem !== null,
        isWaiting: wait.reason !== '',
        isSettled: wait.reason === '' && (noRobot || (isModelSettled && (joints.length > 0 || controllerConfigsFromActive?.length === 0))),
    });
    useShareSwitchHold(isHeld);
    const isWaiting = !isHeld && wait.reason !== '';
    const lucyModules = useHeld(lucyd ? lucyd.lucyModules : launcherModules, isHeld);
    const menus = useHeld({
        robotPackage: lucyd ? lucyd.robotPackage : serverRobotPackage || null,
        robots,
        backend: lucyd ? lucyd.stackStatus.backend : stackStatus?.backend || undefined,
        backends: stackStatus?.backends,
    }, isHeld);
    // The switch ends before the page can draw the new robot: the button clicked keeps its name until then.
    const pickedRobot = useHeld(switchingTo, isHeld && !isSwitching);
    const pickedBackend = useHeld(switchingBackend, isHeld && !isSwitching);
    const switchReason = pickedBackend !== null
        ? `Switching to ${backendLabel(pickedBackend)}`
        : `Starting ${robotLabel(pickedRobot ?? '', menus.robots?.names)}`;
    const hudBlockedReason = serverRobotPackage && armUnreachable(calibrationIdentity) ? '' : blockedReason;
    const motorOverheat = useMotorOverheatGuard(isConnected, isSending, controllerConfigsFromActive);
    const trippedJointsRef = useRef(motorOverheat.trippedJoints);
    trippedJointsRef.current = motorOverheat.trippedJoints;
    const isSendingRef = useRef(false);
    const cancelPendingTakeControlRef = useRef<() => void>(() => { });
    const [isTakingControl, setIsTakingControl] = useState(false);
    const [controlError, setControlError] = useState('');
    const [showControlTakenModal, setShowControlTakenModal] = useState(false);
    const retakeCountRef = useRef(0);
    const [controllerToPreempt, setControllerToPreempt] = useState('');
    const [showConfirmTakeControlModal, setShowConfirmTakeControlModal] = useState(false);

    const screens = useBreakpoint();
    const isMobile = !screens.md;
    const screenPadding = getScreenPadding(screens);

    const headerHeight = useContext(HeaderHeightContext);

    const [railRef, railHeight] = useMeasuredHeight<HTMLDivElement>();

    useEffect(() => {
        const root = document.documentElement;
        if (isMobile && railHeight > 0) {
            root.style.setProperty('--mobile-nav-height', `${railHeight}px`);
        } else {
            root.style.removeProperty('--mobile-nav-height');
        }
        return () => { root.style.removeProperty('--mobile-nav-height'); };
    }, [isMobile, railHeight]);

    useCloseOnRosDisconnect(showControlTakenModal, () => {
        retakeCountRef.current = 0;
        setShowControlTakenModal(false);
    });
    useCloseOnRosDisconnect(showConfirmTakeControlModal, () => {
        setControllerToPreempt('');
        setShowConfirmTakeControlModal(false);
    });

    useEffect(() => {
        const handleShowDegreesChange = () => setShowDegrees(isShowDegreesEnabled());
        window.addEventListener('showDegreesChanged', handleShowDegreesChange);
        return () => window.removeEventListener('showDegreesChanged', handleShowDegreesChange);
    }, []);

    const buildJointsFromControllerConfig = useCallback((
        configs: ControllerJointConfig[],
    ): JointControlState[] => {
        const joints: JointControlState[] = [];
        for (const c of configs) {
            for (const name of c.joints) {
                const lim = c.jointLimits?.[name];
                let minValue = DEFAULT_JOINT_SLIDER_BOUNDS_RAD.min;
                let maxValue = DEFAULT_JOINT_SLIDER_BOUNDS_RAD.max;
                let restValue: number | undefined;
                let inverted = false;
                if (lim) {
                    minValue = lim.minRad;
                    maxValue = lim.maxRad;
                    restValue = lim.defaultRad;
                    // Joint angles (production mode) carry an identity mapping, so never inverted there.
                    inverted = lim.mapping.direction * lim.mapping.scale < 0;
                }
                joints.push({
                    name,
                    displayName: c.jointDisplayNames?.[name] ?? name,
                    currentValue: restValue ?? DEFAULT_JOINT_SLIDER_VALUE_RAD,
                    targetValue: restValue ?? DEFAULT_JOINT_SLIDER_VALUE_RAD,
                    minValue,
                    maxValue,
                    type: 'revolute',
                    category: c.defaultCategory,
                    inverted,
                    ...(restValue !== undefined && { restValue }),
                });
            }
        }
        return joints;
    }, []);

    useEffect(() => {
        if (!isConnected) {
            JointStateHandler.getInstance([]);
            setJoints([]);
            setCategoryOrder([]);
            return;
        }

        if (activeHardwareLoading || activeHardwareError) return;

        const ctrls = controllerConfigsFromActive;
        if (!ctrls || ctrls.length === 0) {
            JointStateHandler.getInstance([]);
            setJoints([]);
            setCategoryOrder([]);
            return;
        }

        JointStateHandler.getInstance(ctrls);
        const mapByJoint = new Map<string, ActuatorMapping>();
        for (const c of ctrls) {
            for (const name of c.joints) {
                const lim = c.jointLimits?.[name];
                mapByJoint.set(name, lim?.mapping ?? DEFAULT_ACTUATOR_MAPPING);
            }
        }
        // Switching between servo and joint sliders: carry each value over through both mappings
        // so the servo stays where it is (keeping the raw number would move it, e.g. 170 deg -> 2.97 rad).
        const prevMapByJoint = actuatorMappingByJointRef.current;
        const modeSwitched = slidersProductionModeRef.current !== productionMode;
        slidersProductionModeRef.current = productionMode;
        const carry = (name: string, value: number) =>
            modeSwitched
                ? jointRadToServoRad(
                    servoRadToJointRad(value, prevMapByJoint.get(name) ?? DEFAULT_ACTUATOR_MAPPING),
                    mapByJoint.get(name) ?? DEFAULT_ACTUATOR_MAPPING,
                )
                : value;
        actuatorMappingByJointRef.current = mapByJoint;
        if (modeSwitched) actualPositionsRef.current.clear();
        const byName = new Map(jointsRef.current.map((j) => [j.name, j]));
        const nextJoints = buildJointsFromControllerConfig(ctrls).map((j) => {
            const existing = byName.get(j.name);
            return existing
                ? {
                    ...j,
                    currentValue: carry(j.name, existing.currentValue),
                    targetValue: carry(j.name, existing.targetValue),
                }
                : j;
        });
        jointsRef.current = nextJoints;
        setJoints(nextJoints);
        setCategoryOrder((prevOrder) => {
            const nextCats = [...new Set(ctrls.map((c) => c.defaultCategory))];
            const preserved = prevOrder.filter((c) => nextCats.includes(c));
            const extras = nextCats.filter((c) => !preserved.includes(c));
            return [...preserved, ...extras];
        });
    }, [
        isConnected,
        activeHardwareLoading,
        activeHardwareError,
        controllerConfigsFromActive,
        productionMode,
        buildJointsFromControllerConfig,
    ]);

    useEffect(() => {
        jointsRef.current = joints;
    }, [joints]);
    const lastStreamedRef = useRef(0);
    const lastSliderRenderRef = useRef(0);
    const renderedJointsRef = useRef<JointControlState[]>([]);

    useEffect(() => {
        isSendingRef.current = isSending;
    }, [isSending]);


    useEffect(() => {
        const handler = ControlModeHandler.getInstance();
        return handler.onControllerChanged((controllerId) => {
            if (isSendingRef.current && controllerId !== '' && controllerId !== handler.clientId) {
                setShowControlTakenModal(true);
            }
            if (isSendingRef.current && controllerId === '' && handler.blockedReason !== '') {
                warnControlReleased(handler.blockedReason);
            }
            if (controllerId === handler.clientId) setControlError('');
            setActiveControllerId(controllerId);
            setIsTakingControl(false);
        });
    }, []);

    useEffect(() => ControlModeHandler.getInstance().onControlRefused((reason) => {
        setIsTakingControl(false);
        setControlError(reason.includes('calibration')
            ? 'the follower needs calibration (Robot Configuration → Calibrate)'
            : reason);
    }), []);

    useEffect(() => ControlModeHandler.getInstance().onBlockedChanged((reason) => {
        setBlockedReason(reason);
        if (reason !== '' && isSendingRef.current) {
            warnControlReleased(reason);
        }
    }), []);

    useEffect(() => {
        if (!isTakingControl) return;
        const timer = setTimeout(() => {
            setIsTakingControl(false);
            setControlError(`Lucy did not answer within ${TAKE_CONTROL_TIMEOUT_MS / 1000} s`);
        }, TAKE_CONTROL_TIMEOUT_MS);
        return () => clearTimeout(timer);
    }, [isTakingControl]);

    useEffect(() => {
        if (isSending || !isConnected || joints.length === 0) return;
        const unsubscribe = JointStateHandler.getInstance().subscribeToPositions((updates) => {
            setJoints((prev) => {
                const next = prev.map((j) => {
                    const u = updates.find((x) => x.name === j.name);
                    if (!u) return j;
                    const mapping = actuatorMappingByJointRef.current.get(j.name) ?? DEFAULT_ACTUATOR_MAPPING;
                    const servoRad = jointRadToServoRad(u.value, mapping);
                    if (withinNoise(j.currentValue, servoRad, ANGLE_NOISE_RAD)) return j;
                    return { ...j, currentValue: servoRad, targetValue: servoRad };
                });
                return next.some((j, i) => j !== prev[i]) ? next : prev;
            });
        });
        return unsubscribe;
    }, [isSending, isConnected, joints.length]);

    useEffect(() => {
        if (!isConnected || joints.length === 0) return;
        const actualPositions = actualPositionsRef.current;
        const unsubscribe = JointStateHandler.getInstance().subscribeToJointStates((positions) => {
            for (const { name, value } of positions) {
                const mapping = actuatorMappingByJointRef.current.get(name);
                actualPositions.set(
                    name,
                    mapping ? jointRadToServoRad(value, mapping) : value,
                );
            }
        });
        return () => { unsubscribe(); actualPositions.clear(); };
    }, [isConnected, joints.length]);

    useEffect(() => {
        if (!isConnected || joints.length === 0) return;
        const interval = setInterval(() => {
            setJoints((prev) => withJointsEncoderFeedback(prev, actualPositionsRef.current, {
                nobodyControls: ControlModeHandler.getInstance().currentControllerId === '',
                tripped: trippedJointsRef.current,
            }));
        }, 100);
        return () => clearInterval(interval);
    }, [isConnected, joints.length]);

    useEffect(() => {
        if (!isSending) {
            return;
        }

        const interval = setInterval(() => {
            if (performance.now() - lastStreamedRef.current < STREAM_QUIET_MS) return;
            if (jointsRef.current.every((joint) => joint.actualValue === undefined)) return;
            JointStateHandler.getInstance().publishJointStates(jointsRef.current);
        }, REFRESH_RATE);

        return () => clearInterval(interval);
    }, [isSending]);

    useEffect(() => {
        if (!isSending) return;
        const confirmLeave = (event: BeforeUnloadEvent) => event.preventDefault();
        window.addEventListener('beforeunload', confirmLeave);
        return () => window.removeEventListener('beforeunload', confirmLeave);
    }, [isSending]);

    useEffect(() => () => cancelPendingTakeControlRef.current(), []);

    const applyControlToggle = useCallback((shouldControl: boolean) => {
        setShowControlTakenModal(false);
        setShowConfirmTakeControlModal(false);
        cancelPendingTakeControlRef.current();
        setControlError('');
        setIsTakingControl(shouldControl);
        if (shouldControl) {
            cancelPendingTakeControlRef.current = takeControlFromCurrentPose(() => jointsRef.current.map((joint) => ({
                ...joint,
                currentValue: actualPositionsRef.current.get(joint.name) ?? joint.currentValue,
            })));
        } else {
            ControlModeHandler.getInstance().releaseControl();
        }
    }, []);

    const handleControlRobotToggle = useCallback((shouldControl: boolean) => {
        const handler = ControlModeHandler.getInstance();
        const otherHasControl =
            handler.currentControllerId !== '' && handler.currentControllerId !== handler.clientId;
        if (shouldControl && otherHasControl) {
            setControllerToPreempt(handler.currentControllerId);
            setShowConfirmTakeControlModal(true);
            return;
        }
        applyControlToggle(shouldControl);
    }, [applyControlToggle]);

    const handleJointValueChange = useCallback((name: string, value: number) => {
        setJoints((prevJoints) => withJointValue(prevJoints, name, value));
    }, []);

    const handleGizmoJointCommit = useCallback((name: string, value: number) => {
        handleJointValueChange(name, value);
        if (!isSendingRef.current) return;
        JointStateHandler.getInstance().publishJointStates(withJointValue(jointsRef.current, name, value));
    }, [handleJointValueChange]);

    const moveJointFraction = (y: number, jointName: string) => {
        if (!isSendingRef.current) return;
        setJoints((prevJoints) =>
            prevJoints.map((joint) => {
                if (joint.name !== jointName) return joint;
                const mapping = actuatorMappingByJointRef.current.get(joint.name) ?? DEFAULT_ACTUATOR_MAPPING;
                const a = servoRadToJointRad(joint.minValue, mapping);
                const b = servoRadToJointRad(joint.maxValue, mapping);
                const lo = Math.min(a, b);
                const servo = clampServoRad(
                    jointRadToServoRad(lo + y * (Math.max(a, b) - lo), mapping),
                    joint.minValue,
                    joint.maxValue,
                );
                return { ...joint, currentValue: servo, targetValue: servo };
            })
        );
    }

    const handleResetJoint = useCallback((name: string) => {
        setJoints((prevJoints) =>
            prevJoints.map((joint) => {
                if (joint.name === name) {
                    const rest = joint.restValue ?? 0;
                    const clamped = Math.max(joint.minValue, Math.min(joint.maxValue, rest));
                    return { ...joint, currentValue: clamped, targetValue: clamped };
                }
                return joint;
            })
        );
    }, []);

    const handleResetCategory = useCallback((category: string) => {
        setJoints((prevJoints) =>
            prevJoints.map((joint) => {
                if (joint.category === category) {
                    const rest = joint.restValue ?? 0;
                    const clamped = Math.max(joint.minValue, Math.min(joint.maxValue, rest));
                    return { ...joint, currentValue: clamped, targetValue: clamped };
                }
                return joint;
            })
        );
    }, []);

    const categorizedJoints = useMemo(() => {
        const categories: { [key: string]: JointControlState[] } = {};
        joints.forEach((joint) => {
            const key = joint.category ?? 'Uncategorized';
            if (!categories[key]) {
                categories[key] = [];
            }
            categories[key].push(joint);
        });
        return categories;
    }, [joints]);

    const poseJoints = useMemo(
        () => joints.map((joint) => {
            const mapping = actuatorMappingByJointRef.current.get(joint.name) ?? DEFAULT_ACTUATOR_MAPPING;
            return {
                ...joint,
                currentValue: servoRadToJointRad(joint.currentValue, mapping),
                actualValue: joint.actualValue === undefined ? undefined : servoRadToJointRad(joint.actualValue, mapping),
                restValue: servoRadToJointRad(joint.restValue ?? 0, mapping),
            };
        }),
        [joints],
    );

    const withPose = useCallback(
        (prevJoints: JointControlState[], poseJoints: Record<string, number>) =>
            prevJoints.map((joint) => {
                const jointRad = poseJoints[joint.name];
                if (jointRad === undefined) return joint;
                const mapping = actuatorMappingByJointRef.current.get(joint.name) ?? DEFAULT_ACTUATOR_MAPPING;
                const value = clampServoRad(jointRadToServoRad(jointRad, mapping), joint.minValue, joint.maxValue);
                return { ...joint, currentValue: value, targetValue: value };
            }),
        []
    );

    const handleLoadPose = useCallback(
        (poseJoints: Record<string, number>, categoryOrder?: string[]) => {
            setJoints((prevJoints) => withPose(prevJoints, poseJoints));

            if (categoryOrder) {
                setCategoryOrder(categoryOrder);
            }
        },
        [withPose]
    );

    const publishPose = useCallback((poseJoints: Record<string, number>, durationMs?: number) => {
        if (!isSendingRef.current) return;
        const next = withPose(jointsRef.current, poseJoints);
        jointsRef.current = next;
        const now = performance.now();
        const rendered = renderedJointsRef.current;
        const moved = next.some((j, i) => !withinNoise(rendered[i]?.currentValue, j.currentValue, ANGLE_NOISE_RAD));
        if (durationMs === undefined || (moved && now - lastSliderRenderRef.current >= SLIDER_RENDER_MS)) {
            lastSliderRenderRef.current = now;
            renderedJointsRef.current = next;
            setJoints(next);
        }
        if (durationMs !== undefined) lastStreamedRef.current = performance.now() + durationMs;
        JointStateHandler.getInstance().publishJointStates(next, durationMs);
    }, [withPose]);

    usePublishTargetPose(jointMoveStore, joints, isSending);

    const controlPage = useHeld<ControlPage>({
        isSending,
        joints: poseJoints,
        loadPose: handleLoadPose,
        publishPose,
        moveJointFraction,
    }, isHeld);
    const liveWindows = useModuleWindows(controlPage);
    const heldWindows = useHeld(liveWindows, isHeld);
    // The buttons keep their look during a switch; one that lost its robot meanwhile does nothing.
    const moduleWindows = !isHeld ? liveWindows : liveWindows.map((live, i) => {
        const { disabled, disabledReason } = heldWindows[i].railItem;
        const { onClick } = live.railItem;
        return { ...live, railItem: { ...live.railItem, disabled, disabledReason, onClick: live.railItem.disabled ? undefined : onClick } };
    });
    const windows = moduleWindows.filter(({ group }) => group !== 'pose');
    const drivingReason = moduleWindows.find((m) => m.drivingReason)?.drivingReason;
    const lockedReason = wait.reason || drivingReason;
    const areValuesPending = isWaiting && joints.every((joint) => joint.actualValue === undefined);
    const sliders = (
        <div className={areValuesPending ? 'joint-values joint-values-pending' : 'joint-values'}>
            <PaginatedJointCategories
                categoryOrder={categoryOrder}
                categorizedJoints={categorizedJoints}
                onJointValueChange={handleJointValueChange}
                onResetCategory={handleResetCategory}
                onResetJoint={handleResetJoint}
                showDegrees={showDegrees}
                disabled={!isSending || !!lockedReason}
                disabledReason={lockedReason || CONTROL_OFF_HINT}
            />
        </div>
    );
    const areJointsPending = wait.isStale || (isWaiting && joints.length === 0);
    const componentStack = useHeld(noRobot || (stackStatus?.status === 'stopping' && wait.isStale) ? <Card className="joint-category-card" /> : areJointsPending ? <JointPanelSkeleton /> : (
        <RobotComponentStack key={serverRobotPackage} components={robotComponents(activeHardwareDoc)} sliders={sliders} page={controlPage} />
    ), isHeld);

    const robotSwitchBlocked = isHeld ? switchReason : wait.isStarting
        ? wait.reason
        : switchBlockedReason(activeControllerId === '' || !isConnected ? 'none' : isSending ? 'self' : 'other');
    const canConnectHardware = menus.backend !== HARDWARE_BACKEND && !!menus.backends?.includes(HARDWARE_BACKEND) && !lucyd?.refusedBackends.includes(HARDWARE_BACKEND);

    const isControlUnavailable = useHeld(noRobot || (!isSending && (isWaiting || unavailableReason !== '')), isHeld);
    const controlButton = (
        <ControlToggleButton
            isOn={isSending}
            isLoading={isTakingControl}
            unavailable={isControlUnavailable}
            isPaused={isHeld}
            onToggle={() => handleControlRobotToggle(!isSending)}
            hint={isHeld ? `Control unavailable: ${switchReason}` : noRobot || isWaiting || unavailableReason !== ''
                ? `Control unavailable: ${noRobot ? 'no robot is running' : wait.reason || unavailableReason}`
                : isSending
                    ? 'You control the robot. Another client taking control releases yours.'
                    : 'Take control to move the robot. One client controls it at a time: taking control releases the other one.'}
        />
    );

    const controlReason = isSending || noRobot ? '' : controlError || stackNotReady;
    const controlProblem = controlReason.charAt(0).toUpperCase() + controlReason.slice(1);
    const stateAlerts = useHeld(isWaiting ? (
        <RobotWaitNotice
            wait={wait}
            onDismiss={dismissSwitch}
            onRetry={() => void refetchActiveHardware()}
            onConnect={() => { connect(RosService.getInstance().currentUrl, { persist: false }).catch(() => undefined); }}
        />
    ) : (
        <>
            {controlProblem !== '' && (
                <Tooltip title={controlProblem}>
                    <div className="chamfer-box control-error" role="alert">
                        <span className="wait-problem-text">{controlProblem}</span>
                    </div>
                </Tooltip>
            )}
            {hudBlockedReason !== '' && (
                <div className="chamfer-box no-servo-power" role="alert">
                    {hudBlockedReason.charAt(0).toUpperCase() + hudBlockedReason.slice(1)}
                </div>
            )}
            {serverRobotPackage && <FollowerCalibrationBadge robotPackage={serverRobotPackage} />}
            {serverRobotPackage && <PowerDrawBadge robotPackage={serverRobotPackage} />}
        </>
    ), isHeld);

    const hudAlerts = (
        <>
            {lucyd?.failedStart && (
                <FailedStartNotice
                    robotName={robotLabel(lucyd.failedStart.robot, robots?.names)}
                    lines={lucyd.failedStart.lines}
                    onDismiss={lucyd.dismissFailedStart}
                />
            )}
            {stateAlerts}
            {isConnected && menus.robotPackage && canConnectHardware && (
                <UsbArmNotice
                    robotName={robotLabel(menus.robotPackage, menus.robots?.names)}
                    blockedReason={robotSwitchBlocked}
                    onConnect={() => selectBackend(HARDWARE_BACKEND)}
                />
            )}
        </>
    );

    const launchToolbar = (
        <LaunchToolbar
            alerts={hudAlerts}
            isWaiting={isWaiting}
            isLoading={isHeld || (wait.problem === null && (isSwitching || stackStatus?.status === 'loading'))}
            isCentered={noRobot}
            robotSwitchBlocked={robotSwitchBlocked}
            legacy={menus.robotPackage !== null
                ? { robotPackage: menus.robotPackage, robots: menus.robots, switchingTo: wait.problem ? null : pickedRobot, select: (robotPackage) => { if (!robotSwitchBlocked) selectRobot(robotPackage); }, manage: () => setManaging('robot') }
                : null}
            backend={menus.backend !== undefined && menus.backends
                ? {
                    active: menus.backend,
                    available: menus.backends,
                    switchingTo: wait.problem ? null : pickedBackend,
                    select: (backend) => { if (!robotSwitchBlocked) selectBackend(backend); },
                    manage: lucyModules ? () => setManaging('backend') : undefined,
                    refused: lucyd ? { robotName: robotLabel(lucyd.robotPackage, robots?.names), backends: lucyd.refusedBackends } : undefined,
                }
                : null}
        >
            {controlButton}
        </LaunchToolbar>
    );

    const viewer = (
        <div style={{ width: '100%', height: '100%', display: 'flex', flexDirection: 'column', gap: 8, position: 'relative' }}>
            {!isMobile && launchToolbar}
            <div style={{ flex: 1, minHeight: 0 }}>
                <Robot3DViewer
                    isControlOn={isSending && !isWaiting && !isHeld}
                    joints={joints}
                    onJointValueChange={handleGizmoJointCommit}
                    isHandsOn={moduleWindows.some(({ handsOn }) => handsOn)}
                    noRobot={noRobot}
                    isStarting={wait.isStarting}
                    isStale={wait.isStale}
                    isHeld={isHeld}
                    onModelSettled={setIsModelSettled}
                />
            </div>
            {isMobile && launchToolbar}
        </div>
    );

    const windowsLabel = windows.map(({ railItem }) => (railItem.caption ?? railItem.label).toLowerCase()).join(' & ');
    const railGroups: RailGroup[] = [
        {
            key: 'pose',
            label: 'Pose',
            items: moduleWindows.filter(({ group }) => group === 'pose').sort((a, b) => Number(!!b.first) - Number(!!a.first)).map(({ railItem, movesJoints }) => (
                movesJoints && drivingReason ? { ...railItem, disabled: true, disabledReason: drivingReason } : railItem
            )),
        },
        {
            key: 'windows',
            label: windowsLabel.charAt(0).toUpperCase() + windowsLabel.slice(1),
            items: windows.map(({ railItem }) => railItem),
        },
        {
            key: 'addons',
            label: 'Addons',
            pinEnd: true,
            items: lucyModules || isWaiting
                ? [{ key: 'addons', icon: <ExtensionsIcon />, label: 'Manage addons', onClick: () => setManaging('addon') }]
                : [],
        },
    ].filter(({ items }) => items.length > 0)
        .map((group) => (isWaiting
            ? { ...group, items: group.items.map((item) => ({ ...item, disabled: true, disabledReason: wait.reason })) }
            : group));

    return (
        <MotorOverheatContext.Provider value={motorOverheat}>
        <JointMoveContext.Provider value={jointMoveStore}>
            <MotorOverheatAlert />
            {isHeld && <span className="visually-hidden" role="status">{switchReason}</span>}
            {!isWaiting && moduleWindows.map(({ railItem, window }) => (
                <React.Fragment key={railItem.key}>{window}</React.Fragment>
            ))}

            {(
                <div
                    style={{
                        position: 'relative',
                        isolation: 'isolate',
                        display: 'flex',
                        flexDirection: 'column',
                        height: isMobile
                            ? 'auto'
                            : `calc(100dvh - ${headerHeight}px - ${screenPadding * 2}px)`,
                        minHeight: isMobile
                            ? `calc(100dvh - ${headerHeight}px - ${screenPadding * 2}px - ${railHeight}px)`
                            : 0,
                        paddingBottom: isMobile ? railHeight : 0,
                    }}
                >
                    {isMobile && (
                        <CommandRail
                            ref={railRef}
                            orientation="horizontal"
                            groups={railGroups}
                            className="command-rail-bottom"
                        />
                    )}

                    {isMobile && !isWaiting && moduleWindows.map(({ railItem, mobilePanel }) => (
                        <React.Fragment key={railItem.key}>{mobilePanel}</React.Fragment>
                    ))}

                    {isMobile ? (
                        <>
                            <div
                                style={{
                                    width: '100%',
                                    position: 'sticky',
                                    top: headerHeight + screenPadding,
                                    zIndex: 4,
                                    backgroundColor: 'var(--color-main)',
                                    height: '34vh',
                                    minHeight: 204,
                                    marginBottom: 12,
                                    flexShrink: 0,
                                    overflow: 'hidden',
                                }}
                            >
                                {viewer}
                            </div>
                            <div style={{ width: '100%', minHeight: 0 }}>
                                {componentStack}
                            </div>
                        </>
                    ) : (
                        <div
                            style={{
                                width: '100%',
                                flex: 1,
                                minHeight: 0,
                                display: 'flex',
                                gap: 16,
                            }}
                        >
                            <CommandRail
                                orientation="vertical"
                                groups={railGroups}
                                style={{ alignSelf: 'stretch', flexShrink: 0, width: COMMAND_RAIL_WIDTH }}
                            />
                            <div style={{ flex: 1, minWidth: 0, minHeight: 0, overflow: 'hidden' }}>
                                <ResizablePanels
                                    direction="horizontal"
                                    proportions={[30, 70]}
                                    minSize={25}
                                    gap={20}
                                >
                                    {componentStack}

                                    {viewer}
                                </ResizablePanels>
                            </div>
                        </div>
                    )}
                </div>
            )}

            <ControlTakenModal
                isVisible={showControlTakenModal && !isWaiting}
                fighting={retakeCountRef.current >= 3}
                onClose={() => {
                    retakeCountRef.current = 0;
                    setShowControlTakenModal(false);
                }}
                onRetake={() => {
                    retakeCountRef.current += 1;
                    setShowControlTakenModal(false);
                    applyControlToggle(true);
                }}
            />


            {managing === 'robot' && robots && <ManageModulesModal {...robotModules(robots)} onClose={() => setManaging(null)} />}
            {managing === 'addon' && lucyModules && <ManageModulesModal {...addonModules(lucyModules)} onClose={() => setManaging(null)} />}
            {managing === 'backend' && lucyModules && stackStatus?.backends && (
                <ManageModulesModal {...backendModules(lucyModules, noRobot || !stackStatus.backend ? '' : backendModule(stackStatus.backend), stackStatus.backends.map(backendModule))} onClose={() => setManaging(null)} />
            )}

            {lucyd?.backendChange && (
                <ChangeBackendModal
                    robotName={robotLabel(lucyd.backendChange.robot, robots?.names)}
                    from={lucyd.backendChange.from}
                    to={lucyd.backendChange.to}
                    onAnswer={lucyd.answerBackendChange}
                />
            )}

            <MovableModal
                modalName="TAKE CONTROL FROM ANOTHER CLIENT?"
                isVisible={showConfirmTakeControlModal && !isWaiting}
                onClose={() => setShowConfirmTakeControlModal(false)}
                centered
                initialSize={{ w: 500, h: 300 }}
                header={<JoystickOutlined style={{ color: UI_WARNING }} />}
                footer={[
                    <Button
                        key="take"
                        type="primary"
                        icon={<JoystickOutlined />}
                        onClick={() => applyControlToggle(true)}
                        style={{
                            backgroundColor: 'var(--color-highlight-fill, var(--color-highlight))',
                            borderColor: 'var(--color-highlight-fill, var(--color-highlight))',
                            color: UI_TEXT_ON_ACCENT,
                        }}
                    >
                        Take Control Anyway
                    </Button>,
                    <Button
                        key="cancel"
                        onClick={() => setShowConfirmTakeControlModal(false)}
                        style={{
                            backgroundColor: UI_COLOR_TRANSPARENT,
                            borderColor: UI_BORDER_SOFT,
                            color: UI_TEXT_PRIMARY_ON_DARK,
                        }}
                    >
                        Cancel
                    </Button>,
                ]}
            >
                <Space direction="vertical" style={{ width: '100%' }} size="middle">
                    <Text style={{ color: UI_TEXT_PRIMARY_ON_DARK }}>
                        The robot is currently controlled by {describeClient(controllerToPreempt)}.
                    </Text>
                    <Text style={{ color: UI_TEXT_SUBTLE }}>
                        Control is exclusive: they lose control immediately, and they are told you took over.
                    </Text>
                </Space>
            </MovableModal>

        </JointMoveContext.Provider>
        </MotorOverheatContext.Provider>
    );
};
