import '@panel-test/react-harness.ts';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import URDFLoader from 'urdf-loader';
import { Vector3 } from 'three';
import { chainTo, endOf } from '../chain.ts';
import { ARM_LIMITS, ARM_URDF } from './arm.ts';

type Pose = Record<string, number>;
const robotNode = (urdf: string) => new window.DOMParser().parseFromString(urdf, 'text/xml').documentElement;
const chain = chainTo(robotNode(ARM_URDF), 'tcp')!;
const NAMES = Object.keys(ARM_LIMITS);

let seed = 1;
const random = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
const randomPose = (): Pose => Object.fromEntries(NAMES.map((name) => {
    const { min, max } = ARM_LIMITS[name];
    return [name, (min + random() * (max - min)) * 0.6];
}));

test('the tool is where the 3D model of the arm draws it', () => {
    const model = new URDFLoader().parse(ARM_URDF);
    for (let i = 0; i < 20; i++) {
        const pose = randomPose();
        model.setJointValues(pose);
        model.updateMatrixWorld(true);
        assert.ok(model.links.tcp.getWorldPosition(new Vector3()).distanceTo(endOf(chain, pose)) < 1e-6);
    }
});

test('there is no chain to a link that is not there, nor through a joint that follows another one', () => {
    const urdf = (inside: string) => robotNode(`<robot><link name="a"/><link name="b"/><joint name="j" type="revolute"><parent link="a"/><child link="b"/>${inside}</joint></robot>`);
    assert.equal(chainTo(urdf(''), 'tcp'), null);
    assert.equal(chainTo(urdf('<mimic joint="k"/>'), 'b'), null);
    assert.equal(chainTo(urdf(''), 'b')!.length, 1);
});

test('a sliding joint moves the end along its axis', () => {
    const slide = chainTo(robotNode('<robot><joint name="j" type="prismatic"><parent link="a"/><child link="b"/><origin xyz="1 0 0"/><axis xyz="0 0 1"/></joint></robot>'), 'b')!;
    assert.deepEqual(endOf(slide, { j: 0.5 }).toArray(), [1, 0, 0.5]);
});
