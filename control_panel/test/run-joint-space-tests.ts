/*
 * Lucy Control Panel - joint-angle sliders checks.
 */

import assert from 'node:assert/strict';
import { JSDOM } from 'jsdom';
import { isMockHardware, isSimulated, toJointSpace } from '../src/Utils/jointSpace.ts';
import { parseStartPose } from '../src/hooks/useUrdfJointLimits.ts';
import { servoRadToJointRad } from '../src/Utils/actuatorJointMapping.ts';

globalThis.DOMParser = new JSDOM().window.DOMParser;

const DEG = Math.PI / 180;
const close = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-4, `${a} != ${b}`);

// left_pinky on the bench: inverted servo, open (URDF 0) at 170 deg, closed (URDF 1.358) at 0.
const pinkyMapping = { offsetRad: 170 * DEG, direction: -1, scale: 0.45769 };
// left_index: 0..130 deg servo, URDF 0..1.302, not inverted.
const indexMapping = { offsetRad: 0, direction: 1, scale: 0.57384 };
const configs = [{
    topic: '/right_controller/joint_trajectory',
    joints: ['pinky', 'index', 'no_urdf', 'narrow', 'disjoint', 'uncalibrated', 'bare'],
    defaultCategory: 'Right',
    jointLimits: {
        pinky: { minRad: 0, maxRad: 170 * DEG, defaultRad: 170 * DEG, mapping: pinkyMapping },
        index: { minRad: 0, maxRad: 130 * DEG, defaultRad: 0, mapping: indexMapping },
        no_urdf: { minRad: 0, maxRad: Math.PI, defaultRad: Math.PI / 2, mapping: indexMapping },
        // Servo travel narrower than the URDF range (0..60 deg seen as joint 0..0.6).
        narrow: { minRad: 0, maxRad: 60 * DEG, defaultRad: 0, mapping: indexMapping },
        disjoint: { minRad: 0, maxRad: 60 * DEG, defaultRad: 0, mapping: indexMapping },
    },
}];
const urdf = new Map([
    ['pinky', { lowerRad: 0, upperRad: 1.358 }],
    ['index', { lowerRad: 0, upperRad: 1.302 }],
    ['narrow', { lowerRad: -0.5, upperRad: 1.5 }],
    ['disjoint', { lowerRad: -1.5, upperRad: -1 }],
    ['uncalibrated', { lowerRad: -2, upperRad: 2.07 }],
]);

const [joint] = toJointSpace(configs, urdf);
const pinky = joint.jointLimits!.pinky;
// Joint sliders: open at 0 for every finger, inverted or not, and no servo mapping left to apply.
close(pinky.minRad, 0);
close(pinky.maxRad, 1.358);
close(pinky.defaultRad, 0);
assert.deepEqual(pinky.mapping, { offsetRad: 0, direction: 1, scale: 1 });
close(joint.jointLimits!.index.maxRad, 1.302);
close(joint.jointLimits!.narrow.minRad, -0.5);
close(joint.jointLimits!.narrow.maxRad, 1.5);
close(joint.jointLimits!.disjoint.minRad, -1.5);
close(joint.jointLimits!.disjoint.maxRad, -1);
close(joint.jointLimits!.disjoint.defaultRad, -1);
close(joint.jointLimits!.no_urdf.maxRad, servoRadToJointRad(Math.PI, indexMapping));
const uncalibrated = joint.jointLimits!.uncalibrated;
close(uncalibrated.minRad, -2);
close(uncalibrated.maxRad, 2.07);
close(uncalibrated.defaultRad, 0);
assert.deepEqual(uncalibrated.mapping, { offsetRad: 0, direction: 1, scale: 1 });
close(joint.jointLimits!.bare.minRad, -Math.PI);
close(joint.jointLimits!.bare.maxRad, Math.PI);
close(joint.jointLimits!.bare.defaultRad, 0);
const [fresh] = toJointSpace([{ topic: '/t', joints: ['uncalibrated'], defaultCategory: 'C' }], urdf);
close(fresh.jointLimits!.uncalibrated.maxRad, 2.07);

const poseOf = (flag: string) => parseStartPose(`<robot><lucy_capabilities ${flag}/><lucy_start_pose uncalibrated="0.3"/></robot>`);
const [started] = toJointSpace([{ topic: '/t', joints: ['uncalibrated', 'bare'], defaultCategory: 'C' }], urdf, poseOf('simulated="true"'));
close(started.jointLimits!.uncalibrated.defaultRad, 0.3);
close(started.jointLimits!.bare.defaultRad, 0);
assert.equal(poseOf('').size, 0, 'the real arm keeps its own rest pose');
assert.equal(parseStartPose('').size, 0);

assert.ok(isMockHardware('<hardware>\n        <plugin>lucy_emulator_control/EmulatorSystem</plugin>\n    </hardware>'));
assert.ok(!isMockHardware('<hardware><plugin>lucy_ros2_control_hardware/LucySystemHardware</plugin>'
    + '<param name="node_name">left</param></hardware>'));
assert.ok(!isMockHardware('<hardware><plugin>gz_ros2_control/GazeboSimSystem</plugin></hardware>'));
assert.ok(isSimulated('<hardware><plugin>gz_ros2_control/GazeboSimSystem</plugin></hardware>'));
assert.ok(isSimulated('<hardware><plugin>lucy_emulator_control/EmulatorSystem</plugin></hardware>'));
assert.ok(!isSimulated('<hardware><plugin>lucy_ros2_control_hardware/LucySystemHardware</plugin></hardware>'));
assert.ok(isSimulated('<robot><lucy_capabilities effort_feedback="true" simulated="true" /><ros2_control><hardware><plugin>lucy_ros2_control_hardware/LucySystemHardware</plugin></hardware></ros2_control></robot>'));
assert.ok(!isSimulated('<robot><lucy_capabilities effort_feedback="true" /><ros2_control><hardware><plugin>lucy_ros2_control_hardware/LucySystemHardware</plugin></hardware></ros2_control></robot>'));
assert.ok(isSimulated('<robot><lucy_capabilities simulated="1"/></robot>'));
assert.ok(isSimulated("<robot><lucy_capabilities simulated=' True '/></robot>"));
assert.ok(!isSimulated('<robot><lucy_capabilities simulated="false"/></robot>'));
assert.ok(!isSimulated('<robot><!-- <lucy_capabilities simulated="true"/> --></robot>'));
assert.ok(!isSimulated(''));

console.log('joint space: all checks passed');
