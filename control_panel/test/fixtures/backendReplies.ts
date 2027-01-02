/*
 * Copyright 2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/*
 * What the fake lucyd and the fake ROS bridge answer. The jsdom tests (fakeLucyd.ts,
 * fakeRosConnection.ts) and the accessibility scans (a11y/fakeBackend.ts) share it,
 * so the screens they check stay the same.
 */

import type { ModuleInfo, UnitSummary } from '../../src/Services/lucyd/types.ts';

export const HARDWARE_YAML = `
boards:
  head:
    controller: { name: head_controller }
actuators:
  - { id: neck, board: head, urdf_joint: neck_joint, virtual_pin: 0 }
`;

/** Answer of the hardware config `…/get` services. */
export const HARDWARE_CONFIG = (hardwareYaml = HARDWARE_YAML) => (
    { success: true, robot_package: 'inmoov_urdf', config_yaml: hardwareYaml, config_name: 'active' }
);

export const ROBOT_NAMES = { inmoov_urdf: 'InMoov', marty_urdf: 'Marty' };

/** The first port lucyd allocates to an instance's lucy_api. */
export const INSTANCE_API_PORT = 21000;

const template = (name: string): UnitSummary => (
    { name, module: 'lucy', kind: 'target', state: 'inactive', template: true, tags: ['robot'], args: [{ name: 'robot', module_type: 'robot' }] }
);

const CHANGE_UNIT: UnitSummary = { name: 'lucy.change@', module: 'lucy', kind: 'service', state: 'inactive', template: true };

/** The `list` reply: lucy with one robot template per backend, the panel, robots and addons. */
export function lucydModules(backends: string[]): ModuleInfo[] {
    const lucy: ModuleInfo = { id: 'lucy', module_type: 'core', path: 'modules/lucy', units: [...backends.map((id) => template(`lucy.${id}@`)), CHANGE_UNIT] };
    const robots: ModuleInfo[] = Object.entries(ROBOT_NAMES).map(([id, name]) => ({ id, name, module_type: 'robot', path: `modules/robots/${id}`, units: [] }));
    const panel: ModuleInfo = {
        id: 'control_panel', module_type: 'panel', path: 'control_panel',
        units: [
            { name: 'control_panel.dev', module: 'control_panel', kind: 'service', state: 'active', template: false, tags: ['tools'] },
            { name: 'control_panel.session', module: 'control_panel', kind: 'target', state: 'active', template: false },
        ],
    };
    const installed: ModuleInfo[] = [['emulator', 'backend'], ['gazebo', 'backend'], ['poses', 'addon']]
        .map(([id, module_type]) => ({ id, module_type, path: `modules/${id}`, units: [] }));
    return [lucy, panel, ...robots, ...installed];
}

/** The unit of a running robot instance, as lucyd lists it under `lucy`. */
export function instanceUnit(name: string, state: UnitSummary['state'], job?: UnitSummary['job']): UnitSummary {
    const [owner] = name.split('@');
    return { name, module: 'lucy', kind: 'target', state, job, template: false, instance_of: `${owner}@`, tags: ['robot'] };
}

/** A one-joint robot whose joint matches HARDWARE_YAML, drawn with boxes so it needs no mesh. */
export const ROBOT_URDF = `<?xml version="1.0"?>
<robot name="inmoov">
  <link name="base_link"><visual><geometry><box size="0.3 0.2 0.5"/></geometry></visual></link>
  <link name="head"><visual><geometry><box size="0.2 0.2 0.2"/></geometry></visual></link>
  <joint name="neck_joint" type="revolute">
    <parent link="base_link"/><child link="head"/><origin xyz="0 0 0.4"/><axis xyz="0 0 1"/>
    <limit lower="-1" upper="1" effort="1" velocity="1"/>
  </joint>
</robot>`;


/** Service answers of a running emulated robot, by service name. */
export const ROS_SERVICES: Record<string, unknown> = {
    '/config/get': HARDWARE_CONFIG(),
    '/config/list': { success: true, message: '', config_names: ['active'], active_config: 'active' },
    '/lucy/get_client_count': { value: 1 },
    '/lucy/hardware_identity': {
        state: 'match', adapter_serial: 'emulated', matched_config: 'active', config_active: true, control_allowed: true, message: '',
    },
    '/rosapi/topics_for_type': { topics: [] },
};

/** Latched topics of a running emulated robot, by topic name. */
export const ROS_TOPICS: Record<string, unknown> = {
    '/lucy/stack_status': {
        data: JSON.stringify({ robot: 'inmoov_urdf', status: 'running', ready: true, index: 8, total: 8, label: 'Ready', backend: 'emulator', backends: ['emulator', 'gazebo'] }),
    },
    '/lucy/client_count': { data: 1 },
    '/lucy/modules': {
        data: JSON.stringify({
            modules: ['navigation', 'oak_camera', 'teleop_leader'].map((id) => ({ id, module_type: 'addon', description: '' })), installed: [],
        }),
    },
    '/joint_states': {
        header: { stamp: { sec: 0, nanosec: 0 }, frame_id: '' }, name: ['neck_joint'], position: [0], velocity: [], effort: [],
    },
};
