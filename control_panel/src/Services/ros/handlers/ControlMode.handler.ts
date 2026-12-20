/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import ROSLIB from 'roslib';
import { callRosService } from '../callRosService.ts';
import { RosService } from '../ros.service.ts';
import { RobotStream } from '../../api/robotStream.ts';
import { CLIENT_ID } from '../../../Utils/clientIdentity.ts';
import { robotStreamUrl } from '../rosEndpoint.ts';

const HEARTBEAT_TOPIC = '/lucy/client_heartbeat';
const ACTIVE_CLIENT_TOPIC = '/lucy/active_client';
const CONTROL_BLOCKED_TOPIC = '/lucy/control_blocked';
const GOODBYE_TOPIC = '/lucy/client_goodbye';
const CONTROL_SERVICE = '/lucy/control';
const HEARTBEAT_PERIOD_MS = 1000;

type ControllerChangedCallback = (activeClientId: string) => void;
type ControlRefusedCallback = (reason: string) => void;
type ControlBlockedCallback = (reason: string) => void;

/**
 * Presence + "who has control" across every client (web, CLI, etc.) via the
 * lucy_client_registry node. See lucy_cli/developer.md for the protocol.
 */
export class ControlModeHandler {
  private static _instance: ControlModeHandler | null = null;

  private activeTopic: ROSLIB.Topic | null = null;
  private blockedTopic: ROSLIB.Topic | null = null;
  private heartbeatTopic: ROSLIB.Topic | null = null;
  private goodbyeTopic: ROSLIB.Topic | null = null;
  private heartbeatTimer: ReturnType<typeof setInterval> | null = null;
  private unsubscribeStatus: (() => void) | null = null;
  private controllerChangedCallbacks: Set<ControllerChangedCallback> = new Set();
  private controlRefusedCallbacks: Set<ControlRefusedCallback> = new Set();
  private controlBlockedCallbacks: Set<ControlBlockedCallback> = new Set();
  private _activeClientId: string = '';
  private _blockedReason: string = '';
  private _releaseRequestedAt = -Infinity;

  private readonly sayGoodbye = () => {
    this.goodbyeTopic?.publish(new ROSLIB.Message({ data: this.clientId }));
  };

  private constructor() {
    window.addEventListener('pagehide', this.sayGoodbye);
    this.unsubscribeStatus = RosService.getInstance().onStatusChange((status) => {
      if (status === 'connected') {
        this.init();
      } else if (status === 'disconnected') {
        this.teardown();
        if (this._activeClientId !== '') {
          this._activeClientId = '';
          this.controllerChangedCallbacks.forEach((cb) => cb(''));
        }
        if (this._blockedReason !== '') {
          this._blockedReason = '';
          this.controlBlockedCallbacks.forEach((cb) => cb(''));
        }
      }
    });

    if (RosService.getInstance().isConnected) {
      this.init();
    }
  }

  static getInstance(): ControlModeHandler {
    if (!ControlModeHandler._instance) {
      ControlModeHandler._instance = new ControlModeHandler();
    }
    return ControlModeHandler._instance;
  }

  get clientId(): string {
    return RobotStream.getInstance().clientId || CLIENT_ID;
  }

  private init() {
    const ros = RosService.getInstance().rosConnection;
    if (!ros) return;

    this.teardown();
    RobotStream.getInstance().connect(robotStreamUrl(RosService.getInstance().currentUrl, window.location));

    this.activeTopic = new ROSLIB.Topic({
      ros,
      name: ACTIVE_CLIENT_TOPIC,
      messageType: 'std_msgs/msg/String',
    });
    this.activeTopic.subscribe((msg: ROSLIB.Message) => {
      const data = (msg as unknown as { data: string }).data ?? '';
      // Track the active controller and notify listeners on every change.
      if (data !== this._activeClientId) {
        this._activeClientId = data;
        this.controllerChangedCallbacks.forEach((cb) => cb(data));
      }
    });

    this.blockedTopic = new ROSLIB.Topic({
      ros,
      name: CONTROL_BLOCKED_TOPIC,
      messageType: 'std_msgs/msg/String',
    });
    this.blockedTopic.subscribe((msg: ROSLIB.Message) => {
      const reason = (msg as unknown as { data: string }).data ?? '';
      if (reason !== this._blockedReason) {
        this._blockedReason = reason;
        this.controlBlockedCallbacks.forEach((cb) => cb(reason));
      }
    });

    this.heartbeatTopic = new ROSLIB.Topic({
      ros,
      name: HEARTBEAT_TOPIC,
      messageType: 'std_msgs/msg/String',
    });
    const beat = () => this.heartbeatTopic?.publish(new ROSLIB.Message({ data: this.clientId }));
    beat(); // register immediately rather than after the first interval
    this.heartbeatTimer = setInterval(beat, HEARTBEAT_PERIOD_MS);

    this.goodbyeTopic = new ROSLIB.Topic({
      ros,
      name: GOODBYE_TOPIC,
      messageType: 'std_msgs/msg/String',
    });
    this.goodbyeTopic.advertise();
  }

  private teardown() {
    if (this.heartbeatTimer !== null) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
    this.heartbeatTopic = null;
    this.goodbyeTopic = null;
    this.activeTopic?.unsubscribe();
    this.activeTopic = null;
    this.blockedTopic?.unsubscribe();
    this.blockedTopic = null;
  }

  /** Claim exclusive control. The registry notifies all clients to step down. */
  takeControl() {
    this.callControl(true);
  }

  /** Yield control. No forced side-effects on other clients. */
  releaseControl() {
    this._releaseRequestedAt = performance.now();
    this.callControl(false);
  }

  /** Whether any client is currently controlling the robot. */
  get isControlled(): boolean {
    return this._activeClientId !== '';
  }

  /** The raw active-controller ID (empty string = nobody controlling). */
  get currentControllerId(): string {
    return this._activeClientId;
  }

  get blockedReason(): string {
    return this._blockedReason;
  }

  /** When this page last asked to release control, on the `performance.now()` clock. */
  get releaseRequestedAt(): number {
    return this._releaseRequestedAt;
  }

  /**
   * Register a callback fired whenever the active controller changes
   * (including when control is released — activeClientId will be '').
   * Returns a cleanup fn.
   */
  onControllerChanged(cb: ControllerChangedCallback): () => void {
    this.controllerChangedCallbacks.add(cb);
    return () => this.controllerChangedCallbacks.delete(cb);
  }

  onControlRefused(cb: ControlRefusedCallback): () => void {
    this.controlRefusedCallbacks.add(cb);
    return () => this.controlRefusedCallbacks.delete(cb);
  }

  onBlockedChanged(cb: ControlBlockedCallback): () => void {
    this.controlBlockedCallbacks.add(cb);
    return () => this.controlBlockedCallbacks.delete(cb);
  }

  private callControl(acquire: boolean) {
    const refuse = (reason: string) => {
      if (acquire) this.controlRefusedCallbacks.forEach((cb) => cb(reason));
    };
    const stream = RobotStream.getInstance();
    if (stream.isOpen) {
      void stream.requestControl(acquire).then((reply) => {
        if (!reply) refuse('the connection to Lucy closed before it answered');
        else if (reply.refused) refuse(reply.refused);
      });
      return;
    }
    if (!RosService.getInstance().rosConnection) {
      refuse('not connected to Lucy');
      return;
    }
    // The resulting controller arrives on ACTIVE_CLIENT_TOPIC.
    callRosService<{ success?: boolean; message?: string }>(
      CONTROL_SERVICE,
      'lucy_msgs/srv/ClientControl',
      { client_id: CLIENT_ID, acquire },
      { failure: 'the control service failed' },
    ).then(
      ({ success, message: reason }) => {
        if (success === false) refuse(reason || 'unknown reason');
      },
      (error: Error) => refuse(error.message),
    );
  }

  static cleanup() {
    if (ControlModeHandler._instance) {
      window.removeEventListener('pagehide', ControlModeHandler._instance.sayGoodbye);
      ControlModeHandler._instance.teardown();
      ControlModeHandler._instance.unsubscribeStatus?.();
      ControlModeHandler._instance = null;
    }
  }
}
