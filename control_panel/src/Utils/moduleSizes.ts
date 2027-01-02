/*
 * Copyright 2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export interface ModuleSize {
    download: number;
    disk: number;
    tools: number;
    shared: number;
    shared_with: string[];
    robots?: Record<string, (ModuleSize & { missing: string[] }) | null>;
}

export type ModuleSizes = Record<string, ModuleSize>;

const MB = 1e6;

export function sizeLabel(bytes: number): string {
    const megabytes = Math.round(bytes / MB);
    if (megabytes < 1) return '< 1 MB';
    return megabytes < 1000 ? `${megabytes} MB` : `${(megabytes / 1000).toFixed(1)} GB`;
}

export const moduleSizeLabel = ({ disk, tools }: ModuleSize): string => `${sizeLabel(disk)}${tools ? ' + tools' : ''}`;

export function sizeDetails({ download, disk, tools, shared, shared_with }: ModuleSize, label: (id: string) => string): string[] {
    return [
        ...(download >= MB ? [`Download ${sizeLabel(download)}, ${sizeLabel(disk)} on disk`] : []),
        ...(tools ? [`Build tools ${sizeLabel(tools)}, once for all the modules Lucy compiles`] : []),
        ...(shared_with.length ? [`Shares ${sizeLabel(shared)} with ${shared_with.map(label).join(', ')}`] : []),
    ];
}
