/*
 * Copyright 2025-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/** URDF command ↔ actuator calibration (matches ros2_control hardware params). */
export interface JointMapping {
  offsetRad: number;
  direction: number;
  scale: number;
}

/** Per-joint position limits read from the hardware YAML (servo radians). */
export interface JointLimitRad {
  /** Minimum servo angle for this joint (radians). */
  minRad: number;
  /** Maximum servo angle for this joint (radians). */
  maxRad: number;
  /** Default / rest servo angle for this joint (radians). */
  defaultRad: number;
  /** Calibration `toJointSpace` reads to turn these servo angles into joint angles. */
  mapping: JointMapping;
}

export interface ControllerJointConfig {
  /** Command topic for this controller (e.g. /left_arm_controller/joint_trajectory) */
  topic: string;
  /** Joint names in order (must match URDF / ros2_control) */
  joints: string[];
  /** Default category label for these joints in the panel */
  defaultCategory: string;
  /** Per-joint servo limits extracted from the hardware YAML. Keyed by URDF joint name. */
  jointLimits?: Record<string, JointLimitRad>;
  /** Per-joint slider label (actuator id). Keyed by URDF joint name. */
  jointDisplayNames?: Record<string, string>;
}

export const ROS_CONFIG = {
  jointStateTopic: {
    messageType: 'trajectory_msgs/msg/JointTrajectory',
  },
};

/** Topics for `AudioBridgeHandler` (audio_common_msgs AudioStamped-style payloads). */
export const AUDIO_TOPICS = {
  MIC_AUDIO: '/mic_audio',
  AUDIO: '/audio',
  MESSAGE_TYPE: 'audio_common_msgs/msg/AudioStamped',
} as const;
