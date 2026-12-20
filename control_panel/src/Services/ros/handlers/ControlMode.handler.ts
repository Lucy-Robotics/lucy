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
const LOST_REASON_KEY = 'lucy_control_lost';

export const CONTROL_TAKEN = 'another client took control';
const LOST_BY_RELOAD = 'this page was reloaded while it had control';
const LOST_CONNECTION = 'the connection with Lucy was lost';
const LOST_UNEXPLAINED = 'Lucy stopped hearing from this page';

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
  private hasControl = false;
  private releasing = false;
  private _lostReason = sessionStorage.getItem(LOST_REASON_KEY) ?? '';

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
        this.setActiveClient('');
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
      this.setActiveClient((msg as unknown as { data: string }).data ?? '');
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
        if (reason !== '' && this._lostReason === LOST_UNEXPLAINED) this.setLostReason(reason);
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

  private setActiveClient(clientId: string) {
    if (clientId === this._activeClientId) return;
    const hadControl = this.hasControl;
    this._activeClientId = clientId;
    this.hasControl = clientId !== '' && clientId === this.clientId;
    if (this.hasControl) {
      this.releasing = false;
      this._lostReason = '';
      // Only read back if the page goes away before control ends.
      sessionStorage.setItem(LOST_REASON_KEY, LOST_BY_RELOAD);
    } else if (hadControl) {
      this.setLostReason(this.releasing ? '' : this.whyLost());
    }
    this.controllerChangedCallbacks.forEach((cb) => cb(clientId));
  }

  private whyLost(): string {
    if (this._activeClientId !== '') return CONTROL_TAKEN;
    if (!RosService.getInstance().isConnected) return LOST_CONNECTION;
    return this._blockedReason || LOST_UNEXPLAINED;
  }

  private setLostReason(reason: string) {
    this._lostReason = reason;
    if (reason === '') sessionStorage.removeItem(LOST_REASON_KEY);
    else sessionStorage.setItem(LOST_REASON_KEY, reason);
  }

  /** Claim exclusive control. The registry notifies all clients to step down. */
  takeControl() {
    this.callControl(true);
  }

  /** Yield control. No forced side-effects on other clients. */
  releaseControl() {
    this.releasing = true;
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

  /** Why this page lost control without asking to, until acknowledged, even across a reload. */
  get lostReason(): string {
    return this._lostReason;
  }

  acknowledgeLoss() {
    this.setLostReason('');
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
