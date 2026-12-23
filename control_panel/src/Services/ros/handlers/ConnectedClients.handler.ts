/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import ROSLIB from "roslib";
import { callRosService } from "../callRosService.ts";
import { RosService } from "../ros.service.ts";
import { ControlModeHandler } from "./ControlMode.handler.ts";

export class ConnectedClientsHandler {
    private static instance: ConnectedClientsHandler;
    private connectedClientsTopic: ROSLIB.Topic | null = null;
    private ros: ROSLIB.Ros | null = null;
    private unsubscribeFromStatus: (() => void) | null = null;

    public constructor(callback: (count: number) => void) {
        // ControlModeHandler owns our heartbeat; without it we wouldn't be counted.
        ControlModeHandler.getInstance();
        this.unsubscribeFromStatus = RosService.getInstance().onStatusChange((status) => {
            if (status === 'connected') {
                this.ros = RosService.getInstance().rosConnection;
                if (!this.connectedClientsTopic) {
                    this.initializeTopic(callback);
                }
                this.getConnectedClientsCount(callback);

            } else if (status === 'disconnected') {
                this.ros = null;
                if (this.connectedClientsTopic) {
                    this.connectedClientsTopic.unsubscribe();
                    this.connectedClientsTopic = null;
                }
                callback(0);
            }
        });

        this.ros = RosService.getInstance().rosConnection;

        if (RosService.getInstance().connectionStatus === 'connected') {
            if (!this.connectedClientsTopic) {
                this.initializeTopic(callback);
            }
            this.getConnectedClientsCount(callback);
        }
    }

    private getConnectedClientsCount(callback: (count: number) => void) {
        if (!this.ros) {
            console.warn('Cannot initialize topic: ROS connection not available');
            return;
        }
        callRosService<{ value?: number }>('/lucy/get_client_count', 'lucy_msgs/srv/GetInt', {}).then(
            ({ value }) => {
                if (value !== undefined && value !== null) {
                    callback(value);
                }
            },
            (error: Error) => console.warn(`Cannot read client count: ${error.message}`),
        );
    }

    static cleanup(): void {
        if (ConnectedClientsHandler.instance && ConnectedClientsHandler.instance.unsubscribeFromStatus) {
            ConnectedClientsHandler.instance.unsubscribeFromStatus();
        }
    }

    private initializeTopic(
        callback: (count: number) => void,
        topicName: string = '/lucy/client_count',
        messageType: string = 'std_msgs/msg/Int32'
    ) {
        if (!this.ros) {
            console.warn('Cannot initialize topic: ROS connection not available');
            return;
        }

        this.connectedClientsTopic = new ROSLIB.Topic({
            ros: this.ros,
            name: topicName,
            messageType: messageType,
        });

        this.connectedClientsTopic.subscribe((message: ROSLIB.Message) => {
            const data = (message as unknown as { data?: number }).data;
            if (data !== undefined && data !== null && data > 0) {
                callback(data);
            }
        });
    }

    unsubscribe() {
        if (this.connectedClientsTopic) {
            this.connectedClientsTopic.unsubscribe();
            this.connectedClientsTopic = null;
        }
        this.unsubscribeFromStatus?.();
        this.unsubscribeFromStatus = null;
    }
}
