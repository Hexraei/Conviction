import type { CSSProperties, ReactNode } from "react";
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame } from "remotion";
import { C } from "./theme";

export const FPS = 30;

/** 0 to 1 between two absolute frames. */
export const ramp = (frame: number, from: number, to: number) =>
  interpolate(frame, [from, to], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.inOut(Easing.cubic),
  });

export const pop = (frame: number, at: number, damping = 200, durationInFrames = 18) =>
  spring({ frame: frame - at, fps: FPS, config: { damping }, durationInFrames });

export const mix = (a: number, b: number, t: number) => a + (b - a) * t;

/** A short scale overshoot as a number lands. The value itself never passes its true figure. */
export const bump = (frame: number, land: number) => 1 + 0.08 * Math.sin(Math.PI * ramp(frame, land - 2, land + 10));

export const at = (x: number, y: number, style: CSSProperties = {}): CSSProperties => ({
  position: "absolute",
  left: x,
  top: y,
  whiteSpace: "nowrap",
  ...style,
});

export const card: CSSProperties = { background: C.card, border: `1px solid ${C.line}`, boxSizing: "border-box" };

/** Text enters by a left-to-right clip and, if `out` is given, leaves the same way. */
export const Reveal = ({
  from,
  out,
  dur = 6,
  style,
  children,
}: {
  from: number;
  out?: number;
  dur?: number;
  style?: CSSProperties;
  children: ReactNode;
}) => {
  const frame = useCurrentFrame();
  const enter = ramp(frame, from, from + dur);
  const leave = out === undefined ? 0 : ramp(frame, out, out + 6);
  if (enter === 0 || leave === 1) return null;
  return (
    <div style={{ ...style, clipPath: `inset(-20% ${(1 - enter) * 100}% -20% ${leave * 100}%)` }}>{children}</div>
  );
};

/** One scene: mounted only in its frame range, with one small push-in. */
export const Scene = ({ from, to, children }: { from: number; to: number; children: ReactNode }) => {
  const frame = useCurrentFrame();
  if (frame < from || frame >= to) return null;
  const scale = mix(1, 1.015, pop(frame, from, 200, 60));
  return <AbsoluteFill style={{ transform: `scale(${scale})` }}>{children}</AbsoluteFill>;
};
