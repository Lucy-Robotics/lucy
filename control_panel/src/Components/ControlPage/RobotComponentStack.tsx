/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import React from 'react';
import { Alert } from 'antd';
import { COMPONENTS, JOINT_SLIDERS, type ControlPage, type RobotComponent } from '../../features/panelModules.ts';

interface RobotComponentStackProps {
    components: RobotComponent[];
    sliders: React.ReactNode;
    page: ControlPage;
    /** The toolbar asks to reload: a missing addon comes with it. */
    isPageOutdated: boolean;
}

function renderComponent({ type, params }: RobotComponent, { sliders, page, isPageOutdated }: Omit<RobotComponentStackProps, 'components'>) {
    if (type === JOINT_SLIDERS) return sliders;
    const Component = COMPONENTS[type];
    if (!Component) {
        if (isPageOutdated) return null;
        return <Alert type="warning" showIcon message={`The addon that provides ${type} is missing from this panel build`} />;
    }
    return <Component params={params} page={page} />;
}

export const RobotComponentStack: React.FC<RobotComponentStackProps> = ({ components, ...shared }) => {
    if (components.length === 1) return <>{renderComponent(components[0], shared)}</>;
    return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12, height: '100%', minHeight: 0, overflow: 'auto' }}>
            {components.map((component, i) => (
                <React.Fragment key={`${component.type}-${i}`}>{renderComponent(component, shared)}</React.Fragment>
            ))}
        </div>
    );
};
