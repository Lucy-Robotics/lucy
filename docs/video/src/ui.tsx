// Shared pieces: easing, type, framed clips, cursor, slider, logo, jaw wipe.
import { AbsoluteFill, Easing, OffthreadVideo, interpolate, staticFile, useCurrentFrame } from "remotion";
import { MARK, WORD } from "./logo";

export const W = 1920, H = 1080;
export const GREEN = "#00ff41", CREAM = "#f7f1e5", MUTED = "#a39e93", INK = "#141414";
export const MONO = "Plex, monospace";
export const OUT = Easing.out(Easing.cubic), OUT5 = Easing.out(Easing.poly(5)), IO = Easing.inOut(Easing.cubic), IN = Easing.in(Easing.cubic);

/** value at frame f along [frame, value] keys */
export const keys = (f: number, k: [number, number][], easing = IO) =>
  interpolate(f, k.map((x) => x[0]), k.map((x) => x[1]), { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing });
/** damped spring from 0 to 1: overshoots once, settles */
export const spring = (t: number, k = 0.28, damp = 0.16) => (t <= 0 ? 0 : 1 - Math.exp(-damp * t) * Math.cos(k * t));
/** every joint along [frame, pose] keys; a joint missing from a key keeps its previous value */
export function poseAt(f: number, k: [number, Record<string, number>][], easing = IO) {
  const full = k.reduce<[number, Record<string, number>][]>((a, [t, p]) => [...a, [t, { ...(a.at(-1)?.[1] ?? {}), ...p }]], []);
  return Object.fromEntries(Object.keys(full.at(-1)![1]).map((j) => [j, keys(f, full.map(([t, p]) => [t, p[j] ?? 0]), easing)]));
}
export const chamfer = (c: number) => `polygon(0 0, calc(100% - ${c}px) 0, 100% ${c}px, 100% 100%, ${c}px 100%, 0 calc(100% - ${c}px))`;

export function Ground({ drift = 0 }: { drift?: number }) {
  return <AbsoluteFill style={{ background: INK }}>
    <AbsoluteFill style={{ backgroundImage: "radial-gradient(rgba(247,241,229,.13) 1.5px, transparent 1.6px)", backgroundSize: "48px 48px", backgroundPosition: `${drift}px ${drift / 2}px` }} />
    <AbsoluteFill style={{ background: "radial-gradient(ellipse at 50% 45%, transparent 35%, rgba(8,8,8,.85) 100%)" }} />
  </AbsoluteFill>;
}

/** Big headline: each word rises out of its own mask, and leaves upward at `out`. */
export function Headline({ text, at, out, x = 110, y = 96, w = 1700, size = 100, align = "left", accent = [], prompt = false }: {
  text: string; at: number; out?: number; x?: number; y?: number; w?: number; size?: number; align?: "left" | "center"; accent?: string[]; prompt?: boolean;
}) {
  const f = useCurrentFrame();
  const words = prompt ? [">", ...text.split(" ")] : text.split(" ");
  return <div style={{ position: "absolute", left: x, top: y, width: w, display: "flex", flexWrap: "wrap", justifyContent: align === "center" ? "center" : "flex-start", columnGap: size * 0.42, fontFamily: MONO, fontWeight: 700, fontSize: size, lineHeight: 1.14, letterSpacing: -size * 0.035 }}>
    {words.map((word, i) => {
      const inY = keys(f, [[at + i * 3, 1.1], [at + i * 3 + 14, 0]], OUT5);
      const outY = out == null ? 0 : keys(f, [[out + i * 2, 0], [out + i * 2 + 9, -1.1]], IN);
      return <span key={i} style={{ overflow: "hidden", paddingBottom: size * 0.1, marginBottom: -size * 0.1 }}>
        <span style={{ display: "block", opacity: inY > 1.05 || outY < -1.05 ? 0 : 1, transform: `translateY(${(inY + outY) * 100}%)`, color: word === ">" || accent.includes(word.replace(/[.,?]/g, "")) ? GREEN : CREAM }}>{word}</span>
      </span>;
    })}
  </div>;
}

export function Sub({ text, at, out, x = 110, y = 226, w = 1500, size = 40, align = "left", color = MUTED }: {
  text: string; at: number; out?: number; x?: number; y?: number; w?: number; size?: number; align?: "left" | "center"; color?: string;
}) {
  const f = useCurrentFrame();
  const o = keys(f, [[at, 0], [at + 10, 1]], OUT) * (out == null ? 1 : keys(f, [[out, 1], [out + 8, 0]], IN));
  return <div style={{ position: "absolute", left: x, top: y, width: w, textAlign: align, fontFamily: MONO, fontWeight: 500, fontSize: size, lineHeight: 1.35, color, opacity: o, transform: `translateY(${keys(f, [[at, 22], [at + 14, 0]], OUT5)}px)` }}>{text}</div>;
}

export function Tag({ text, at, out, x, y, dot = GREEN, size = 28 }: { text: string; at: number; out?: number; x: number; y: number; dot?: string; size?: number }) {
  const f = useCurrentFrame();
  const o = keys(f, [[at, 0], [at + 6, 1]], OUT) * (out == null ? 1 : keys(f, [[out, 1], [out + 6, 0]], IN));
  return <div style={{ position: "absolute", left: x, top: y, opacity: o, transform: `scale(${0.8 + 0.2 * spring(f - at)})`, transformOrigin: "0 50%", display: "flex", alignItems: "center", gap: 14, padding: "12px 24px", background: "#232321", clipPath: chamfer(10), fontFamily: MONO, fontWeight: 500, fontSize: size, color: CREAM, whiteSpace: "nowrap" }}>
    <div style={{ width: 13, height: 13, background: dot }} />{text}
  </div>;
}

/** A clip in Lucy's chamfered frame. */
export function Clip({ src, from, w, h, style, video }: { src: string; from: number; w: number; h: number; style?: React.CSSProperties; video?: React.CSSProperties }) {
  return <div style={{ position: "absolute", width: w + 4, height: h + 4, padding: 2, background: "#3a3a37", clipPath: chamfer(26), ...style }}>
    <div style={{ width: w, height: h, overflow: "hidden", clipPath: chamfer(25), background: INK }}>
      <OffthreadVideo muted src={staticFile(`clips/${src}.mp4`)} trimBefore={Math.round(from * 30)} style={{ width: w, height: h, objectFit: "cover", ...video }} />
    </div>
  </div>;
}

export function Cursor({ x, y, down = false, opacity = 1 }: { x: number; y: number; down?: boolean; opacity?: number }) {
  return <svg width={54} height={54} viewBox="0 0 24 24" style={{ position: "absolute", left: x - 8, top: y - 4, opacity, transform: `scale(${down ? 0.86 : 1})`, transformOrigin: "20% 10%", filter: "drop-shadow(0 6px 10px rgba(0,0,0,.6))" }}>
    <path d="M4 2 L4 19 L8.6 15 L11.6 21.6 L14.4 20.4 L11.5 14 L17.6 13.6 Z" fill={CREAM} stroke={INK} strokeWidth={1.2} strokeLinejoin="round" />
  </svg>;
}

/** The Control Panel's slider: `p` from 0 to 1. */
export function Slider({ x, y, w, p, label, value, opacity = 1, glow = 0 }: { x: number; y: number; w: number; p: number; label: string; value: string; opacity?: number; glow?: number }) {
  return <div style={{ position: "absolute", left: x, top: y, width: w, opacity, fontFamily: MONO, fontWeight: 500, fontSize: 34, color: CREAM }}>
    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 20 }}><span>{label}</span><span style={{ color: GREEN }}>{value}</span></div>
    <div style={{ position: "relative", height: 10, background: "#3a3a37" }}>
      <div style={{ position: "absolute", inset: 0, width: `${p * 100}%`, background: GREEN }} />
      <div style={{ position: "absolute", left: `${p * 100}%`, top: 5, width: 36, height: 36, marginLeft: -18, marginTop: -18, borderRadius: 18, background: GREEN, boxShadow: `0 0 0 ${glow * 16}px rgba(0,255,65,.22)` }} />
    </div>
  </div>;
}

export function Logo({ x, y, w, p }: { x: number; y: number; w: number; p: number }) {
  return <svg viewBox="764 350 398 100" width={w} height={(w * 100) / 398} style={{ position: "absolute", left: x, top: y, overflow: "visible" }}>
    <defs><clipPath id="draw"><rect x={760} y={340} height={110} width={165 * Math.min(1, p * 2)} /></clipPath></defs>
    <path d={MARK} fill={GREEN} clipPath="url(#draw)" />
    <path d={WORD} fill={CREAM} opacity={Math.max(0, Math.min(1, p * 2 - 1))} transform={`translate(${(1 - Math.max(0, Math.min(1, p * 2 - 1))) * -14} 0)`} />
  </svg>;
}

/** A gripper closes on the lens, then opens on the next scene: `p` is 0 open, 1 shut. */
export function Jaws({ p }: { p: number }) {
  if (p <= 0) return null;
  const teeth = (flip: boolean) => {
    const n = 12, s = W / n, edge = H / 2, pts: string[] = [];
    for (let i = 0; i <= n; i++) pts.push(`${i * s},${edge + (i % 2 ? 34 : -34)}`);
    return `0,${flip ? H + 80 : -80} ${pts.join(" ")} ${W},${flip ? H + 80 : -80}`;
  };
  return <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
    {[false, true].map((flip) => <polygon key={String(flip)} points={teeth(flip)} fill="#e9e2d4" stroke={INK} strokeWidth={6} transform={`translate(0 ${(flip ? 1 : -1) * (1 - p) * (H / 2 + 60)})`} />)}
  </svg>;
}
