/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export function textFileUrl(name: string, type: string, text: string): string {
    return `data:${type};name=${encodeURIComponent(name)};charset=utf-8,${encodeURIComponent(text)}`;
}

export function downloadTextFile(name: string, type: string, text: string): void {
    const link = document.createElement('a');
    link.href = textFileUrl(name, type, text);
    link.download = name;
    link.click();
}
