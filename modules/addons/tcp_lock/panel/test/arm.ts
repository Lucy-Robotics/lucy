import { readFileSync } from 'node:fs';

const DESCRIPTION = new URL('../../../../robots/so_arm101_urdf/description/', import.meta.url);
const PARTS = readFileSync(new URL('robot_description/urdf/robot_description.urdf.xacro', DESCRIPTION), 'utf8');
const ENTRY = readFileSync(new URL('urdf/robot.urdf.xacro', DESCRIPTION), 'utf8');

/** The URDF of the SO-ARM101 without its meshes: its links, its joints and its TCP. */
export const ARM_URDF = `<robot name="so_arm101">${/<lucy_tcp [^>]*>/.exec(ENTRY)![0]}${
    [...PARTS.matchAll(/<link name="([^"]+)"/g)].map(([, name]) => `<link name="${name}"/>`).join('')}${
    [...PARTS.matchAll(/<joint name=[\s\S]*?<\/joint>/g)].map(([joint]) => joint.replace(/lower=.*upper="[^"]*"/, 'lower="-3.2" upper="3.2"')).join('')}</robot>`;

export const ARM_LIMITS: Record<string, { min: number; max: number }> = {
    Rotation: { min: -1.91986, max: 1.91986 },
    Pitch: { min: -1.74533, max: 1.74533 },
    Elbow: { min: -1.81317, max: 1.58767 },
    Wrist_Pitch: { min: -1.65806, max: 1.65806 },
    Wrist_Roll: { min: -2.79253, max: 2.79253 },
};
