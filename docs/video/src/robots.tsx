// The robots, loaded from Lucy's own URDFs (media.py copies them to public/robots).
import { ThreeCanvas } from "@remotion/three";
import { useLayoutEffect, useMemo, useState } from "react";
import { cancelRender, continueRender, delayRender, staticFile } from "remotion";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import URDFLoader, { type URDFRobot } from "urdf-loader";

export type RobotName = "so_arm101_urdf" | "inmoov_urdf" | "inmoov_i2_urdf";
export type Pose = Record<string, number>;

const body = new THREE.MeshStandardMaterial({ color: "#e9e2d4", roughness: 0.55, metalness: 0.05 });
const motor = new THREE.MeshStandardMaterial({ color: "#1b1c1b", roughness: 0.4, metalness: 0.35 });

const cache = new Map<RobotName, Promise<URDFRobot>>();
function load(name: RobotName) {
  const known = cache.get(name);
  if (known) return known;
  const promise = (async () => {
    const gltf = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    const urdf = await (await fetch(staticFile(`robots/${name}.urdf`))).text();
    const jobs: Promise<void>[] = [];
    const loader = new URDFLoader();
    loader.loadMeshCb = (path, _manager, _material, done) => {
      const file = path.split("/").pop()!;
      jobs.push(gltf.loadAsync(staticFile(`robots/${name}/${file}`)).then(({ scene }) => {
        scene.traverse((o) => {
          if (o instanceof THREE.Mesh && name === "so_arm101_urdf") o.material = /sts3215|waveshare/.test(file) ? motor : body;
        });
        done(scene);
      }));
    };
    const robot = loader.parse(urdf);
    await Promise.all(jobs);
    robot.rotation.x = -Math.PI / 2; // URDF is Z up, three.js is Y up
    return robot;
  })();
  cache.set(name, promise);
  return promise;
}

export function useRobot(name: RobotName) {
  const [robot, setRobot] = useState<URDFRobot | null>(null);
  const [handle] = useState(() => delayRender(`robot ${name}`, { timeoutInMilliseconds: 60000 }));
  useLayoutEffect(() => {
    load(name).then((r) => { setRobot(r.clone() as URDFRobot); continueRender(handle); }, cancelRender);
  }, [name, handle]);
  return robot;
}

export function Robot({ name, pose, position = [0, 0, 0], turn = 0, scale = 1 }: {
  name: RobotName; pose: Pose; position?: [number, number, number]; turn?: number; scale?: number;
}) {
  const robot = useRobot(name);
  if (!robot) return null;
  for (const [joint, value] of Object.entries(pose)) robot.setJointValue(joint, value);
  return <group position={position} rotation={[0, turn, 0]} scale={scale}><primitive object={robot} /></group>;
}

/** One transparent 3D layer, with a warm key light and a green rim light. */
export function Stage({ camera, target, fov = 30, width = 1920, height = 1080, children }: {
  camera: [number, number, number]; target: [number, number, number]; fov?: number; width?: number; height?: number; children: React.ReactNode;
}) {
  const look = useMemo(() => {
    const c = new THREE.PerspectiveCamera(fov, width / height, 0.01, 50);
    c.position.set(...camera); c.lookAt(...target); c.updateMatrixWorld();
    return c;
  }, [camera, target, fov, width, height]);
  return (
    <ThreeCanvas width={width} height={height} camera={look} gl={{ antialias: true, alpha: true }} style={{ position: "absolute", inset: 0 }}>
      <View camera={camera} target={target} />
      <hemisphereLight args={["#f7f1e5", "#101010", 0.7]} />
      <directionalLight position={[2, 4, 3]} intensity={2.4} color="#fff6e6" />
      <directionalLight position={[-3, 2, -3]} intensity={5} color="#00ff41" />
      <directionalLight position={[3, 1, -3]} intensity={1.2} color="#9fd0ff" />
      {children}
    </ThreeCanvas>
  );
}
import { useThree } from "@react-three/fiber";
function View({ camera, target }: { camera: [number, number, number]; target: [number, number, number] }) {
  const c = useThree((s) => s.camera);
  c.position.set(...camera); c.lookAt(...target); c.updateProjectionMatrix();
  return null;
}
