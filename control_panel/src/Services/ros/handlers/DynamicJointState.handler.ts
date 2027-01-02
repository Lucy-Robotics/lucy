/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import ROSLIB from 'roslib';
import { interfaceValuesByJoint, type DynamicJointState } from '../../../Utils/dynamicJointState.utils.ts';
import { loadsByJoint, reportsEffort } from '../../../Utils/jointEffort.utils.ts';
import { createTemperatureMedian, temperaturesByJoint } from '../../../Utils/jointTemperature.utils.ts';
import { RosService } from '../ros.service.ts';
import { whileHardware } from '../whileHardware.ts';

type JointReadings = Map<string, number>;

function subscribeToDynamicJointStates<T>(
  read: (state: DynamicJointState) => T,
  callback: (readings: T) => void,
): () => void {
  const ros = RosService.getInstance().rosConnection;
  if (!ros) return () => { };

  return whileHardware(() => {
    const topic = new ROSLIB.Topic({
      ros,
      name: '/dynamic_joint_states',
      messageType: 'control_msgs/msg/DynamicJointState',
      throttle_rate: 100,
      queue_length: 1,
    });
    topic.subscribe((msg: ROSLIB.Message) => callback(read(msg as unknown as DynamicJointState)));
    return () => topic.unsubscribe();
  });
}

export const subscribeToJointTemperatures = (callback: (readings: JointReadings) => void) => {
  const median = createTemperatureMedian();
  return subscribeToDynamicJointStates((state) => median(temperaturesByJoint(state), Date.now()), callback);
};

export const subscribeToJointLoads = (callback: (readings: JointReadings) => void) =>
  subscribeToDynamicJointStates(loadsByJoint, callback);

export const subscribeToEffortReporting = (callback: (isReporting: boolean) => void) =>
  whileHardware(() => {
    const unsubscribe = subscribeToDynamicJointStates(reportsEffort, callback);
    return () => {
      unsubscribe();
      callback(false);
    };
  });

export const subscribeToJointInterfaces = <K extends string>(interfaces: Record<K, string>) =>
  (callback: (readings: Record<K, JointReadings>) => void) =>
    subscribeToDynamicJointStates(
      (state) => Object.fromEntries(
        Object.entries<string>(interfaces).map(([key, name]) => [key, interfaceValuesByJoint(state, name)]),
      ) as Record<K, JointReadings>,
      callback,
    );

export const subscribeToJointVoltages = (callback: (readings: JointReadings) => void) =>
  subscribeToDynamicJointStates((state) => interfaceValuesByJoint(state, 'voltage'), callback);
