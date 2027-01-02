/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import type { Page } from '@playwright/test';
import type { ClientRequest, InstanceInfo, Reply } from '../../src/Services/lucyd/types.ts';
import { INSTANCE_API_PORT, ROBOT_URDF, ROS_SERVICES, ROS_TOPICS, instanceUnit, lucydModules } from '../fixtures/backendReplies.ts';

/**
 * unreachable: no backend at all. idle: lucyd answers, no robot runs.
 * connected: lucyd runs one real InMoov and its ROS bridge answers.
 * phone: the ROS bridge answers but lucyd does not, as on another device.
 * closing: lucyd answers, then says that it closes and is gone.
 */
export type Connection = 'unreachable' | 'idle' | 'connected' | 'phone' | 'closing';

const INSTANCE = 'inmoov_urdf';
const ROBOT_UNIT = `lucy.hardware@${INSTANCE}`;

interface RosbridgeMessage {
    op: string;
    id?: string;
    topic?: string;
    service?: string;
    args?: Record<string, unknown>;
}

function lucydReply(request: ClientRequest, connection: Connection): Reply {
    const running = connection === 'connected';
    if (request.cmd === 'hello') return { kind: 'hello', daemon_version: '0', proto: request.proto, workspace: '/w', phase: 'running' };
    if (request.cmd === 'list') {
        const modules = lucydModules(['hardware', 'gazebo']);
        if (running) modules[0].units.push(instanceUnit(ROBOT_UNIT, 'active'));
        return { kind: 'modules', modules };
    }
    if (request.cmd === 'instances') {
        const instances: InstanceInfo[] = running
            ? [{ instance: INSTANCE, args: [INSTANCE], ports: [{ unit: `core.api@${INSTANCE}`, port: INSTANCE_API_PORT }] }]
            : [];
        return { kind: 'instances', instances };
    }
    return { kind: 'done' };
}

/** What the robot says of itself: its description and its latched topics. */
export interface FakeRobot { urdf: string; topics: Record<string, unknown> }

type Answer = (text: string) => unknown[];

const lucyd = (connection: Connection): Answer => (text) => {
    const request = JSON.parse(text) as ClientRequest;
    const closes = connection === 'closing' && request.cmd === 'instances';
    return [{ type: 'response', id: request.id, reply: lucydReply(request, connection) }, ...(closes ? [{ type: 'event', event: 'shutting_down' }] : [])];
};

/** Just enough rosbridge v2 for the panel to render a connected robot. */
const rosbridge = (topics: FakeRobot['topics']): Answer => (text) => {
    const message = JSON.parse(text) as RosbridgeMessage;
    if (message.op === 'call_service') {
        // An unknown service fails, like one whose node is not running.
        const known = message.service! in ROS_SERVICES;
        return [{ op: 'service_response', id: message.id, service: message.service, values: known ? ROS_SERVICES[message.service!] : 'unknown service', result: known }];
    }
    if (message.op === 'subscribe' && message.topic! in topics) {
        return [{ op: 'publish', topic: message.topic, msg: topics[message.topic!] }];
    }
    return [];
};

/**
 * Fakes every socket the panel opens: the lucyd proxy, the ROS bridges and the
 * streams. A connection the state does not serve is closed, like an absent backend.
 */
export async function fakeBackend(page: Page, connection: Connection, log?: (line: string) => void, robot: FakeRobot = { urdf: ROBOT_URDF, topics: ROS_TOPICS }) {
    const hasRobot = connection === 'connected' || connection === 'phone';
    // The ROS service probes the bridge over HTTP before dialing it.
    await page.route(/\/(api|api-port\/\d+)\/ros(\?|$)/, (route) => (
        hasRobot ? route.fulfill({ status: 426 }) : route.fulfill({ status: 502 })
    ));
    await page.route(/\/robot\/description$/, (route) => (
        hasRobot ? route.fulfill({ body: robot.urdf }) : route.fulfill({ status: 502 })
    ));
    let isLucydGone = connection === 'unreachable' || connection === 'phone';
    const controllerWatchers: ((controller: string) => void)[] = [];
    await page.routeWebSocket(/.*/, (socket) => {
        const path = new URL(socket.url()).pathname;
        if (hasRobot && path.endsWith('/robot/stream')) {
            socket.send(JSON.stringify({ client_id: 'a11y' }));
            socket.send(JSON.stringify({ description: 'changed' }));
            socket.onMessage((text) => {
                if (text !== 'acquire' && text !== 'release') return;
                const controller = text === 'acquire' ? 'a11y' : '';
                socket.send(JSON.stringify({ active_client: controller, refused: '' }));
                controllerWatchers.forEach((tell) => tell(controller));
            });
            return;
        }
        const answer = path === '/lucyd' && !isLucydGone ? lucyd(connection)
            : hasRobot && /^\/(api|api-port\/\d+)\/ros$/.test(path) ? rosbridge(robot.topics)
                : null;
        if (!answer) {
            log?.(`${path} closed`);
            void socket.close({ code: 1011, reason: 'no backend' });
            return;
        }
        socket.onMessage((text) => {
            log?.(`${path} > ${String(text).slice(0, 300)}`);
            const { op, topic } = JSON.parse(String(text)) as Partial<RosbridgeMessage>;
            if (op === 'subscribe' && topic === '/lucy/active_client') {
                controllerWatchers.push((data) => socket.send(JSON.stringify({ op: 'publish', topic, msg: { data } })));
            }
            for (const reply of answer(String(text))) {
                socket.send(JSON.stringify(reply));
                if ((reply as { event?: string }).event !== 'shutting_down') continue;
                isLucydGone = true;
                void socket.close();
            }
        });
    });
}
