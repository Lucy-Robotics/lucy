/*
 * Copyright 2025-2026 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import assert from 'node:assert/strict';
import { actuatorValuesByJoint, parseActuatorSpecs } from '../src/Utils/actuatorSpecs.ts';

const specs = parseActuatorSpecs('sts3215/12v_345:\n  min_volts: 6.0\n  gear_ratio: 345\n');
const doc = { actuators: [
    { urdf_joint: 'Rotation', model: 'sts3215/12v_345' },
    { urdf_joint: 'Jaw' },
    { urdf_joint: 'Pitch', model: 'unknown/x' },
] };
assert.deepEqual([...actuatorValuesByJoint(doc, specs, 'min_volts')], [['Rotation', 6]], 'each joint gets its own actuator value');
assert.equal(actuatorValuesByJoint(null, specs, 'min_volts').size, 0, 'no config: no values');
assert.deepEqual(parseActuatorSpecs(undefined), {}, 'an older server without actuator_models_yaml gives no specs');
assert.deepEqual(parseActuatorSpecs('- not a map'), {}, 'a malformed actuator_models_yaml gives no specs');
console.log('actuator specs tests passed');
