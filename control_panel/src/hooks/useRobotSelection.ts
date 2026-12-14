/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { useCallback, useEffect, useRef, useState } from 'react';
import ROSLIB from 'roslib';
import { RosService } from '../Services/ros/ros.service';
import { parseRobotList } from '../Utils/robotPackages';
import type { RobotList } from '../Utils/robotPackages';
import type { StackStatus } from '../Utils/stackStatus';
import { forgetRobotModel } from './useRobotModel';

const ROBOTS_TOPIC = '/lucy/robots';
const SELECT_ROBOT_TOPIC = '/lucy/select_robot';
const SELECT_BACKEND_TOPIC = '/lucy/select_backend';
const SWITCH_TIMEOUT_MS = 180_000;
const RECONNECT_INTERVAL_MS = 2_000;

export function useRobotSelection(isConnected: boolean, stackStatus: StackStatus | null) {
    const [robots, setRobots] = useState<RobotList | null>(null);
    const [switchingTo, setSwitchingTo] = useState<string | null>(null);
    const [switchingBackend, setSwitchingBackend] = useState<string | null>(null);
    const switching = switchingTo !== null || switchingBackend !== null;
    const [switchTimedOut, setSwitchTimedOut] = useState<boolean>(false);
    const selectTopicRef = useRef<ROSLIB.Topic | null>(null);
    const selectBackendTopicRef = useRef<ROSLIB.Topic | null>(null);

    useEffect(() => {
        if (!isConnected) {
            setRobots(null);
            return;
        }
        const ros = RosService.getInstance().rosConnection;
        if (!ros) return;

        const robotsTopic = new ROSLIB.Topic({ ros, name: ROBOTS_TOPIC, messageType: 'std_msgs/msg/String' });
        const selectTopic = new ROSLIB.Topic({ ros, name: SELECT_ROBOT_TOPIC, messageType: 'std_msgs/msg/String' });
        const selectBackendTopic = new ROSLIB.Topic({ ros, name: SELECT_BACKEND_TOPIC, messageType: 'std_msgs/msg/String' });
        selectTopic.advertise();
        selectBackendTopic.advertise();
        selectTopicRef.current = selectTopic;
        selectBackendTopicRef.current = selectBackendTopic;

        let last: unknown;
        robotsTopic.subscribe((msg: ROSLIB.Message) => {
            const data = (msg as unknown as { data?: unknown }).data;
            if (data === last) return;
            last = data;
            setRobots(parseRobotList(data));
        });

        return () => {
            robotsTopic.unsubscribe();
            selectTopic.unadvertise();
            selectBackendTopic.unadvertise();
            selectTopicRef.current = null;
            selectBackendTopicRef.current = null;
        };
    }, [isConnected]);

    useEffect(() => {
        // The status file can name the new robot before the old core stops: wait for the running core to be it.
        if (stackStatus?.ready && stackStatus.robot === switchingTo && robots?.active === switchingTo) setSwitchingTo(null);
        if (stackStatus?.ready && stackStatus.backend === switchingBackend) setSwitchingBackend(null);
    }, [stackStatus, switchingTo, switchingBackend, robots]);

    useEffect(() => {
        if (!switching) return;
        const timer = setTimeout(() => setSwitchTimedOut(true), SWITCH_TIMEOUT_MS);
        return () => clearTimeout(timer);
    }, [switching]);

    useEffect(() => {
        if (!switching || isConnected) return;
        const service = RosService.getInstance();
        const timer = setInterval(() => {
            if (service.connectionStatus === 'disconnected') service.connect(service.currentUrl, { persist: false }).catch(() => undefined);
        }, RECONNECT_INTERVAL_MS);
        return () => clearInterval(timer);
    }, [switching, isConnected]);

    const selectRobot = useCallback((robotPackage: string) => {
        if (!selectTopicRef.current) return;
        selectTopicRef.current.publish(new ROSLIB.Message({ data: robotPackage }));
        forgetRobotModel();
        setSwitchTimedOut(false);
        setSwitchingTo(robotPackage);
    }, []);

    const selectBackend = useCallback((backend: string) => {
        if (!selectBackendTopicRef.current) return;
        selectBackendTopicRef.current.publish(new ROSLIB.Message({ data: backend }));
        setSwitchTimedOut(false);
        setSwitchingBackend(backend);
    }, []);

    const dismissSwitch = useCallback(() => {
        setSwitchingTo(null);
        setSwitchingBackend(null);
    }, []);

    return { robots, switchingTo, switchingBackend, switchTimedOut, selectRobot, selectBackend, dismissSwitch };
}
