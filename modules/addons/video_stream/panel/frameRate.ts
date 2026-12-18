/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export class FrameRate {
    private fps = 0;
    private frames = 0;
    private countedSince = 0;
    private last = 0;

    tick(now: number): { delay: number; fps: number } {
        const delay = this.last > 0 ? now - this.last : 0;
        this.last = now;
        if (this.countedSince === 0) this.countedSince = now;
        this.frames++;
        const elapsed = now - this.countedSince;
        if (elapsed >= 1000) {
            this.fps = Math.round((this.frames * 1000) / elapsed);
            this.frames = 0;
            this.countedSince = now;
        }
        return { delay, fps: this.fps };
    }
}
