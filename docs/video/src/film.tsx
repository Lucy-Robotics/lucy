// Lucy presentation film. No voice: the text on screen tells the story, and the SO-ARM101 leads it.
// One transition per scene: the gripper shuts on the lens, the arm sweeps the terminals away, the panel slides into
// place, a dive into the 3D view, a heat wipe, a card flip, a whip pan, the slider fills the lens, the prompt runs.
import { AbsoluteFill, Audio, Composition, Sequence, staticFile, useCurrentFrame } from "remotion";
import { Robot, Stage } from "./robots";
import { CREAM, Clip, Cursor, GREEN, Ground, H, Headline, IN, INK, IO, Jaws, Logo, MONO, MUTED, OUT, OUT5, Slider, Sub, Tag, W, chamfer, keys, poseAt, spring } from "./ui";

// 120 bpm: 15 frames a beat, every cut on a beat.
const LEN = { hook: 180, setup: 105, reveal: 150, sync: 195, feel: 135, hand: 135, leader: 150, robots: 180, native: 150, end: 150 };
type Scene = keyof typeof LEN;
export const AT = {} as Record<Scene, number>;
let total = 0;
for (const k of Object.keys(LEN) as Scene[]) { AT[k] = total; total += LEN[k]; }

const SLEEP = { Rotation: 0, Pitch: -1.6, Elbow: 1.45, Wrist_Pitch: 1.1, Wrist_Roll: 0, Jaw: -0.1 };
const deg = (r: number) => `${((r * 180) / Math.PI).toFixed(1)}°`;

// 1. One slider, one joint.
function Hook() {
  const f = useCurrentFrame();
  const GRAB = 62, DROP = 112;
  const p = keys(f, [[0, 0.08], [GRAB, 0.08], [84, 0.5], [DROP, 0.86]], IO);
  const elbow = 1.35 - p * 2.1;
  const pose = { ...poseAt(f, [[0, SLEEP], [8, SLEEP], [40, { Pitch: -0.25, Wrist_Pitch: 0.3, Jaw: 0.1 }], [DROP + 6, {}], [128, { Rotation: -0.75, Wrist_Pitch: 0.55 }], [134, { Jaw: 0.9 }], [140, { Jaw: 0 }], [146, { Jaw: 0.9 }], [152, { Jaw: 0 }], [166, { Jaw: 1.2 }]]), Elbow: keys(f, [[8, SLEEP.Elbow], [40, 1.35 - 0.08 * 2.1]]) };
  if (f > 40) pose.Elbow = elbow;
  const lunge = keys(f, [[156, 0], [180, 1]], IN);
  const sx = 610, sw = 700, sy = 905, knob = sx + sw * p;
  const cx = keys(f, [[40, 1500], [GRAB - 4, knob], [GRAB, knob]], OUT5), holding = f >= GRAB && f <= DROP;
  return <AbsoluteFill>
    <Ground drift={-f * 0.3} />
    <Stage camera={[0.55 - lunge * 0.22, 0.28 + lunge * 0.04, 1.17 - lunge * 0.83]} target={[0.07 + lunge * 0.07, 0.2 + lunge * 0.105, 0]} fov={32}>
      <Robot name="so_arm101_urdf" pose={pose} turn={0.1 + f * 0.0006} />
    </Stage>
    <Headline text="Want to move a joint?" at={14} out={56} y={84} x={0} w={W} align="center" />
    <Headline text="Move it." at={70} out={152} y={64} x={0} w={W} align="center" size={116} accent={["Move", "it"]} />
    <Slider x={sx} y={sy} w={sw} p={p} label="elbow" value={deg(elbow)} opacity={keys(f, [[26, 0], [38, 1], [150, 1], [160, 0]])} glow={holding ? 1 : 0} />
    <Cursor x={f > DROP ? knob + (f - DROP) * 9 : f >= GRAB ? knob : cx} y={sy + 70 + (f < GRAB ? keys(f, [[40, 160], [GRAB - 4, 0]], OUT5) : f > DROP ? (f - DROP) * 7 : 0)} down={holding} opacity={keys(f, [[40, 0], [46, 1], [DROP + 8, 1], [DROP + 20, 0]])} />
  </AbsoluteFill>;
}

// 2. What it usually takes.
const LOGS = [
  ["$ sudo apt install ros-desktop", "Reading package lists... Done", "The following packages have", "unmet dependencies:", "  Depends: libopencv-dev", "E: held broken packages"],
  ["$ colcon build", "Starting >>> robot_driver", "CMake Error: could not find", "  package 'hardware_interface'", "Failed   <<< robot_driver"],
  ["$ docker run --privileged robot", "cannot open display:", "qt.qpa.plugin: could not", "  load the platform plugin"],
  ["$ ./connect_arm", "Permission denied:", "  '/dev/ttyACM0'", "$ sudo usermod -aG dialout", "log out and back in"],
  ["$ source install/setup.sh", "$ ros2 launch robot_bringup", "[ERROR] package not found", "$ source /opt/ros/setup.sh", "$ ros2 launch robot_bringup"],
];
const SPOTS: [number, number, number][] = [[110, 110, -5], [1060, 70, 4], [1230, 520, -3], [60, 560, 5], [600, 310, 0]];
function Terminal({ i, f, style }: { i: number; f: number; style?: React.CSSProperties }) {
  return <div style={{ position: "absolute", width: 730, height: 400, padding: 2, background: "#4a4a46", clipPath: chamfer(20), ...style }}>
    <div style={{ height: "100%", background: "#1a1a19", clipPath: chamfer(19), fontFamily: MONO, fontSize: 30, lineHeight: 1.55, color: MUTED, padding: "26px 34px", boxSizing: "border-box" }}>
      {LOGS[i].slice(0, Math.max(1, Math.floor((f - i * 4) / 4))).map((l, k) => <div key={k} style={{ whiteSpace: "pre", color: l.startsWith("$") ? CREAM : /rror|E:|denied|Failed|cannot/.test(l) ? "#ff5f57" : undefined }}>{l}</div>)}
    </div>
  </div>;
}
function Setup() {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ perspective: 1800 }}>
    <Ground drift={f * 0.4} />
    <AbsoluteFill style={{ transform: `scale(${keys(f, [[0, 1.25], [105, 1]], OUT)}) rotateY(${keys(f, [[0, -10], [105, 6]])}deg)` }}>
      {SPOTS.map(([x, y, r], i) => { const s = spring(f - i * 9, 0.3, 0.2); return <Terminal key={i} i={i} f={f - 4} style={{ left: x, top: y, opacity: s > 0.02 ? 1 : 0, transform: `scale(${0.6 + 0.4 * s}) rotate(${r}deg)` }} />; })}
    </AbsoluteFill>
    <AbsoluteFill style={{ background: `linear-gradient(0deg, rgba(14,14,14,.97) 12%, transparent 46%)` }} />
    <Headline text="Usually, setup comes first." at={14} y={880} size={92} />
  </AbsoluteFill>;
}

// 3. The arm sweeps it all away.
function Reveal() {
  const f = useCurrentFrame();
  const HIT = [15, 23, 25, 14, 19];
  const pose = poseAt(f, [[0, { Rotation: 1.5, Pitch: 0.5, Elbow: -0.1, Wrist_Pitch: 0, Wrist_Roll: 0, Jaw: 0.2 }], [8, { Rotation: 1.7 }], [32, { Rotation: -1.3 }], [58, { Rotation: -0.5, Pitch: -0.3, Elbow: -0.1, Wrist_Pitch: 0.65 }], [72, { Jaw: 0.8 }], [80, { Jaw: 0 }], [88, { Jaw: 0.8 }], [96, { Jaw: 0 }], [150, { Rotation: -0.35, Elbow: 0.05 }]]);
  const settle = keys(f, [[34, 0], [66, 1]]);
  return <AbsoluteFill>
    <Ground drift={42 + f * 0.3} />
    <AbsoluteFill style={{ transform: `translateX(${keys(f, [[138, 0], [150, 1]], IN) * 1950}px)` }}>
    {SPOTS.map(([x, y, r], i) => { const t = Math.max(0, f - HIT[i]); return <Terminal key={i} i={i} f={105} style={{ left: x + t * 62, top: y - t * 22 + t * t * 1.5, opacity: t > 40 ? 0 : 1, transform: `rotate(${r + t * (4 + i)}deg)` }} />; })}
    <Stage camera={[0.42 + settle * 0.06, 0.3, 0.8 + settle * 0.22]} target={[0.08 - settle * 0.2, 0.19, 0]} fov={32}>
      <Robot name="so_arm101_urdf" pose={pose} position={[keys(f, [[0, -0.75], [10, 0]], OUT), 0, 0]} turn={-0.9 + settle * 1.0} />
    </Stage>
    <Logo x={120} y={300} w={640} p={keys(f, [[46, 0], [84, 1]], OUT)} />
    <Headline text="Control any robot, the same way." at={72} y={520} w={900} size={78} accent={["any", "robot"]} />
    <Sub text="Open source." at={96} y={735} />
    </AbsoluteFill>
  </AbsoluteFill>;
}

// 4. The panel and the real arm, filmed together.
function Sync() {
  const f = useCurrentFrame();
  const dive = keys(f, [[172, 0], [195, 1]], IN);
  return <AbsoluteFill style={{ perspective: 2200 }}>
    <Ground drift={87 + f * 0.3} />
    <AbsoluteFill style={{ transform: `scale(${1 + dive * 3.2})`, transformOrigin: "43% 58%" }}>
      <Clip src="panel" from={14.4} w={1150} h={722} style={{ left: 90, top: 270, transform: `translateX(${(1 - keys(f, [[0, 0], [20, 1]], OUT5)) * -1300}px) rotateY(${keys(f, [[0, 24], [40, 7], [172, 3]])}deg)` }} />
      <Clip src="real" from={14.4} w={541} h={722} style={{ left: 1290, top: 270, transform: `translateX(${(1 - keys(f, [[32, 0], [54, 1]], OUT5)) * 760}px) rotateY(${keys(f, [[32, -24], [70, -7], [172, -3]])}deg)` }} />
    </AbsoluteFill>
    <Headline text="Move it here." at={8} out={166} y={110} x={90} size={76} />
    <Headline text="It moves there." at={44} out={166} y={110} x={1195} w={720} size={76} accent={["there"]} />
    <Tag text="Control Panel" at={22} out={166} x={120} y={915} />
    <Tag text="real arm, real time" at={58} out={166} x={1320} y={915} size={26} />
  </AbsoluteFill>;
}

// 5. What the motors report.
function Feel() {
  const f = useCurrentFrame();
  const wipe = keys(f, [[117, 0], [135, 1]], IN);
  return <AbsoluteFill>
    <Ground drift={146 + f * 0.3} />
    <Clip src="feel" from={1.0} w={1130} h={954} style={{ left: 730, top: 62, transform: `scale(${keys(f, [[0, 1.5], [22, 1.02], [135, 1.07]], OUT)})`, opacity: keys(f, [[0, 0], [6, 1]]) }} video={{ transform: "scale(1.1) translate(-1%, -3.5%)" }} />
    <AbsoluteFill style={{ background: "linear-gradient(90deg, rgba(16,16,16,.96) 30%, transparent 52%)" }} />
    <Headline text="See what every motor feels." at={8} y={90} w={620} size={92} accent={["feels"]} />
    {["load", "current", "effort", "temperature"].map((t, i) => <Tag key={t} text={t} at={36 + i * 15} x={110} y={500 + i * 92} size={36} />)}
    <Sub text="Live, for every joint." at={96} y={890} w={640} />
    <AbsoluteFill style={{ background: "linear-gradient(90deg, #2f6bff, #00d5c8 35%, #8be000 55%, #ffd400 75%, #ff3b20)", transform: `translateX(${(wipe - 1) * 100}%)` }} />
  </AbsoluteFill>;
}

// 6 and 7. Two ways to drive it, on the two sides of one card.
function Hand() {
  const f = useCurrentFrame();
  const z = keys(f, [[18, 1.75], [74, 1]], IO);
  return <AbsoluteFill style={{ perspective: 2400 }}>
    <Ground drift={186 + f * 0.3} />
    <Clip src="hand" from={0} w={1290} h={758} style={{ left: 313, top: 290, transform: `rotateY(${keys(f, [[120, 0], [135, 90]], IN)}deg)` }} video={{ transform: `scale(${z})`, transformOrigin: "17% 30%" }} />
    <Headline text="Drive it with your hand." at={10} out={118} y={70} x={0} w={W} align="center" size={96} accent={["hand"]} />
    <Sub text="Hand tracking, from a webcam." at={26} out={116} y={196} x={0} w={W} align="center" />
    <AbsoluteFill style={{ background: "linear-gradient(90deg, #2f6bff, #00d5c8 35%, #8be000 55%, #ffd400 75%, #ff3b20)", transform: `translateX(${keys(f, [[0, 0], [16, 1]], OUT) * 100}%)` }} />
  </AbsoluteFill>;
}
function Leader() {
  const f = useCurrentFrame();
  const whip = keys(f, [[138, 0], [150, 1]], IN);
  return <AbsoluteFill style={{ perspective: 2400 }}>
    <Ground drift={226 + f * 0.3 + whip * 900} />
    <AbsoluteFill style={{ transform: `translateX(${-whip * 2100}px)`, filter: whip > 0 ? `blur(${whip * 14}px)` : undefined }}>
      <Clip src="leader" from={14.6} w={1208} h={758} style={{ left: 354, top: 290, transform: `rotateY(${keys(f, [[0, -90], [18, 0]], OUT)}deg)` }} video={{ transform: `scale(${keys(f, [[24, 2.3], [78, 1]], IO)})`, transformOrigin: "27% 93%" }} />
      <Headline text="Or with another arm." at={10} y={70} x={0} w={W} align="center" size={96} accent={["another", "arm"]} />
      <Sub text="Move the leader arm, the robot follows." at={26} y={196} x={0} w={W} align="center" />
      <Tag text="leader arm" at={80} x={88} y={915} size={30} dot="#ffd400" />
    </AbsoluteFill>
  </AbsoluteFill>;
}

// 8. The same slider, on every robot.
const ROBOTS = [["SO-ARM101", 285], ["InMoov", 770], ["InMoov i2", 1210], ["yours", 1640]] as const;
function Robots() {
  const f = useCurrentFrame();
  const whip = keys(f, [[0, 1], [12, 0]], OUT5);
  const p = keys(f, [[0, 0.1], [52, 0.1], [82, 0.85], [112, 0.3], [140, 0.75], [160, 0.75]], IO);
  const fill = keys(f, [[160, 0], [180, 1]], IN);
  const rise = (i: number) => (1 - spring(f + 5 - i * 5, 0.3, 0.2)) * -1.2;
  const sx = 610, sw = 700, sy = 925;
  const inmoov = { right_shoulder_x_link_joint: -0.2 + p * 0.5, right_shoulder_y_link_joint: 0.1 + p * 0.5, right_elbow_x_link_joint: p * 1.5, left_shoulder_y_link_joint: 0.1 + p * 0.5, left_elbow_x_link_joint: p * 1.5, "i01.head.rothead_link_joint": (p - 0.4) * 0.8 };
  const i2 = { right_shoulder_x_joint: p * 0.5, right_shoulder_y_joint: 0.1 + p * 0.5, right_elbow_x_joint: p * 1.4, left_shoulder_y_joint: 0.1 + p * 0.5, left_elbow_x_joint: p * 1.4, i01_head_rothead_joint: (p - 0.4) * 0.8 };
  return <AbsoluteFill>
    <Ground drift={271 + f * 0.3} />
    <AbsoluteFill style={{ transform: `translateX(${whip * 2100}px)`, filter: whip > 0.02 ? `blur(${whip * 14}px)` : undefined }}>
      <Stage camera={[0, 1.5, 5.2]} target={[0, 1.32, 0]} fov={30}>
        <Robot name="so_arm101_urdf" pose={{ Rotation: -0.5, Pitch: -0.2, Elbow: 1.2 - p * 1.9, Wrist_Pitch: 0.3, Jaw: p * 0.9 }} position={[-1.98, 0.66 + rise(0), 0]} turn={0.1} scale={2.25} />
        <Robot name="inmoov_urdf" pose={inmoov} position={[-0.52, -0.15 + rise(1), 0]} />
        <Robot name="inmoov_i2_urdf" pose={i2} position={[0.68, 0.06 + rise(2), 0]} />
      </Stage>
      <div style={{ position: "absolute", left: 1500, top: 420, width: 280, height: 360, opacity: keys(f, [[32, 0], [42, 1]]), transform: `scale(${0.8 + 0.2 * spring(f - 32)})` }}>
        <svg width={280} height={360}><path d="M2 2 H256 L278 24 V358 H24 L2 336 Z" fill="rgba(0,255,65,.05)" stroke={GREEN} strokeWidth={3} strokeDasharray="14 10" strokeDashoffset={-f} /><path d="M140 140 V220 M100 180 H180" stroke={GREEN} strokeWidth={8} /></svg>
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 285, background: "linear-gradient(0deg, #101010 88%, transparent)" }} />
      {ROBOTS.map(([name, x], i) => <div key={name} style={{ position: "absolute", left: x - 200, width: 400, top: 832, textAlign: "center", fontFamily: MONO, fontWeight: 500, fontSize: 32, color: i === 3 ? GREEN : CREAM, opacity: keys(f, [[16 + i * 7, 0], [26 + i * 7, 1]]) }}>{name}</div>)}
    </AbsoluteFill>
    <Headline text="Same controls. Any robot." at={14} out={158} y={70} x={0} w={W} align="center" size={96} accent={["Any", "robot"]} />
    <Slider x={sx} y={sy} w={sw} p={p} label="joints" value={`${Math.round(p * 100)}%`} opacity={keys(f, [[36, 0], [48, 1]])} glow={f > 52 ? 1 : 0} />
    <div style={{ position: "absolute", left: sx + sw * p, top: sy + 69, width: 36, height: 36, margin: "-18px 0 0 -18px", borderRadius: 999, background: GREEN, opacity: fill > 0 ? 1 : 0, transform: `scale(${1 + fill * 75})` }} />
  </AbsoluteFill>;
}

// 9. Where it runs, and the one word that starts it.
function Native() {
  const f = useCurrentFrame();
  const typed = "lucy".slice(0, Math.max(0, Math.floor((f - 84) / 6)));
  const go = keys(f, [[126, 0], [132, 1]]), leave = keys(f, [[136, 0], [150, 1]], IN);
  return <AbsoluteFill>
    <Ground drift={325 + f * 0.3} />
    <AbsoluteFill style={{ background: GREEN, clipPath: `circle(${keys(f, [[0, 120], [16, 0]], OUT)}% at 59% 92%)` }} />
    {["Linux", "macOS", "Windows"].map((os, i) => <Headline key={os} text={os} at={14 + i * 15} out={136} x={[252, 734, 1216][i]} y={210} w={600} size={120} accent={f > 22 + i * 15 && f < 34 + i * 15 ? [os] : []} />)}
    <Sub text="Native. No Docker, no virtual machine." at={56} out={134} y={390} x={0} w={W} align="center" size={46} />
    <div style={{ position: "absolute", left: 460, top: 580, width: 1000, height: 190, padding: 3, background: go ? GREEN : "#4a4a46", clipPath: chamfer(30), opacity: keys(f, [[68, 0], [76, 1]]) * (1 - leave), transform: `scale(${0.9 + 0.1 * spring(f - 68) + leave * 0.3})` }}>
      <div style={{ height: "100%", background: "#1a1a19", clipPath: chamfer(29), display: "flex", alignItems: "center", padding: "0 60px", fontFamily: MONO, fontWeight: 700, fontSize: 92, color: go ? GREEN : CREAM }}>
        <span style={{ color: GREEN, marginRight: 46 }}>&gt;</span>{typed}<span style={{ width: 46, height: 92, marginLeft: 10, background: CREAM, opacity: go ? 0 : Math.floor(f / 10) % 2 ? 0.15 : 0.9 }} />
      </div>
    </div>
  </AbsoluteFill>;
}

// 10. Where to get it.
function End() {
  const f = useCurrentFrame();
  const wave = Math.sin(Math.max(0, f - 46) / 5) * keys(f, [[46, 0], [54, 1], [104, 1], [116, 0]]);
  const pose = { ...poseAt(f, [[0, SLEEP], [10, SLEEP], [44, { Rotation: -0.5, Pitch: -0.1, Elbow: -1.1, Wrist_Pitch: 0.2, Jaw: 0.5 }], [116, {}], [146, { Elbow: -0.4, Wrist_Pitch: 0.8, Jaw: 0 }]]), Wrist_Roll: wave * 0.5 } as Record<string, number>;
  pose.Wrist_Pitch += wave * 0.35;
  return <AbsoluteFill>
    <Ground drift={370 + f * 0.3} />
    <Stage camera={[0.36, 0.3, 1.25]} target={[-0.26, 0.21, 0]} fov={32}>
      <Robot name="so_arm101_urdf" pose={pose} position={[0, (1 - spring(f - 2, 0.24, 0.2)) * -0.5, 0]} turn={0.1} />
    </Stage>
    <Logo x={120} y={270} w={720} p={keys(f, [[4, 0], [40, 1]], OUT)} />
    <Headline text="Control any robot, the same way." at={30} y={490} w={820} size={70} />
    <Sub text="github.com/Lucy-Robotics/lucy" at={52} y={695} size={44} color={GREEN} />
    <Sub text="Open source, GPL-3.0" at={64} y={765} size={34} />
  </AbsoluteFill>;
}

const SCENES: Record<Scene, React.FC> = { hook: Hook, setup: Setup, reveal: Reveal, sync: Sync, feel: Feel, hand: Hand, leader: Leader, robots: Robots, native: Native, end: End };
const FONTS = [["Medium", 500], ["Bold", 700]].map(([n, w]) => `@font-face{font-family:Plex;font-weight:${w};src:url(${staticFile(`fonts/IBMPlexMono-${n}.ttf`)})}`).join("");
function Film({ sound }: { sound: boolean }) {
  const f = useCurrentFrame(), cut = AT.setup;
  return <AbsoluteFill style={{ background: INK }}>
    <style>{FONTS}</style>
    {(Object.keys(LEN) as Scene[]).map((k) => { const S = SCENES[k]; return <Sequence key={k} name={k} from={AT[k]} durationInFrames={LEN[k]}><S /></Sequence>; })}
    <Jaws p={keys(f, [[cut - 12, 0], [cut - 1, 1], [cut + 2, 1], [cut + 14, 0]], IO)} />
    {sound && <Audio src={staticFile("music.wav")} />}
  </AbsoluteFill>;
}
export const Root = () => <Composition id="presentation" component={Film} width={W} height={H} fps={30} durationInFrames={total} defaultProps={{ sound: true }} />;
