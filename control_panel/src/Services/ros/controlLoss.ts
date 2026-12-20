/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import { ROUTES } from '../../Constants/routes.ts';
import { ControlModeHandler } from './handlers/ControlMode.handler.ts';
import { RosService } from './ros.service.ts';

const HELD_KEY = 'lucy_control_held';
const LOSS_KEY = 'lucy_control_loss';
const RELEASE_ANSWER_MS = 5000;
const LATE_REASON_MS = 2000;

export const LOST = {
    connection: 'the connection with Lucy was lost',
    page: 'this page was reloaded or closed while it had control',
    taken: 'another client took control',
    unexplained: 'Lucy stopped hearing from this page',
} as const;

export interface ControlLoss {
    reason: string;
    at: number;
}

/**
 * Remembers every loss of control this page did not ask for, until the user acknowledges it.
 * Kept in the tab's session storage, so reloading the page does not hide it.
 */
export class ControlLossWatch {
    private static instance: ControlLossWatch | null = null;

    private readonly control = ControlModeHandler.getInstance();
    private readonly listeners = new Set<() => void>();
    private heldSince = -Infinity;
    private current: ControlLoss | null = JSON.parse(sessionStorage.getItem(LOSS_KEY) ?? 'null');

    constructor() {
        if (sessionStorage.getItem(HELD_KEY) !== null) this.lose(LOST.page);
        this.control.onControllerChanged((controllerId) => this.onController(controllerId));
        this.control.onBlockedChanged((reason) => this.explain(reason));
    }

    static getInstance(): ControlLossWatch {
        ControlLossWatch.instance ??= new ControlLossWatch();
        return ControlLossWatch.instance;
    }

    readonly get = () => this.current;

    readonly subscribe = (listener: () => void) => {
        this.listeners.add(listener);
        return () => { this.listeners.delete(listener); };
    };

    readonly acknowledge = () => this.store(null);

    private onController(controllerId: string) {
        if (controllerId !== '' && controllerId === this.control.clientId) {
            sessionStorage.setItem(HELD_KEY, '1');
            this.heldSince = performance.now();
            return;
        }
        if (sessionStorage.getItem(HELD_KEY) === null) return;
        if (controllerId !== '') {
            // The control page has its own window for this, with a button to take control back.
            if (window.location.pathname === ROUTES.control) sessionStorage.removeItem(HELD_KEY);
            else this.lose(LOST.taken);
            return;
        }
        const releasedAt = this.control.releaseRequestedAt;
        if (releasedAt >= this.heldSince && performance.now() - releasedAt < RELEASE_ANSWER_MS) {
            sessionStorage.removeItem(HELD_KEY);
            return;
        }
        this.lose(RosService.getInstance().isConnected
            ? this.control.blockedReason || LOST.unexplained
            : LOST.connection);
    }

    /** The reason travels on its own topic and may arrive just after the loss. */
    private explain(reason: string) {
        if (reason === '' || this.current?.reason !== LOST.unexplained) return;
        if (Date.now() - this.current.at < LATE_REASON_MS) this.store({ ...this.current, reason });
    }

    private lose(reason: string) {
        sessionStorage.removeItem(HELD_KEY);
        this.store({ reason, at: Date.now() });
    }

    private store(loss: ControlLoss | null) {
        this.current = loss;
        if (loss) sessionStorage.setItem(LOSS_KEY, JSON.stringify(loss));
        else sessionStorage.removeItem(LOSS_KEY);
        this.listeners.forEach((listener) => listener());
    }
}
