// The 90-second cut: each animated claim, then the live page proving it. Reuses the first film's
// scenes by replaying their own frame numbers, so their look and timing stay as they were.
import type { ReactNode } from "react";
import { AbsoluteFill, Freeze, OffthreadVideo, Sequence, spring, staticFile, useCurrentFrame } from "remotion";
import data from "./data.json";
import { Wall } from "./Film";
import { sorted, wide } from "./Grid";
import { QuoteMark } from "./QuoteMark";
import { S1, S3 } from "./scenes-a";
import { S7, S8 } from "./scenes-b";
import { C, FONT } from "./theme";
import { at, mix, pop, Reveal } from "./ui";

const weights: Record<string, string> = data.weights;

/** Shows a first-film scene during [from, to), at the frame `map` gives for it. */
const Replay = ({ from, to, map, children }: { from: number; to: number; map: (t: number) => number; children: ReactNode }) => {
  const frame = useCurrentFrame();
  return frame < from || frame >= to ? null : <Freeze frame={map(frame - from)}>{children}</Freeze>;
};

/** S1 holds its landed line, then plays its own exit at the end of the longer slot. */
const openingFrame = (f: number) => (f <= 112 ? f : f < 200 ? 112 : 112 + (f - 200));

const Caption = ({ lines }: { lines: [string, string] }) => (
  <>
    {lines.map((line, i) => (
      <Reveal key={line} from={i * 6} style={at(112, 400 + i * 130, { fontSize: 96, fontWeight: 700, letterSpacing: "-0.03em" })}>
        {line}
      </Reveal>
    ))}
  </>
);

/** The product, full screen and untouched. It only settles in from 0.96 over 8 frames. */
const Footage = ({ clip, trimBefore = 0 }: { clip: string; trimBefore?: number }) => {
  const frame = useCurrentFrame();
  const t = spring({ frame, fps: 30, config: { damping: 200 }, durationInFrames: 8 });
  return (
    <AbsoluteFill style={{ background: C.paper, scale: String(mix(0.96, 1, t)) }}>
      <OffthreadVideo muted src={staticFile(`clips/clip-${clip}.mp4`)} trimBefore={trimBefore} />
    </AbsoluteFill>
  );
};

/** The 25 tiles: faint behind the honesty beat, then collapsing into the rule under the wordmark. */
const Tiles = () => {
  const frame = useCurrentFrame();
  if (frame < 2040 || (frame >= 2400 && frame < 2640)) return null;
  const t = pop(frame, 2640, 200, 16);
  return (
    <>
      {sorted.map((name, i) => {
        const a = wide(i);
        return (
          <div
            key={name}
            style={at(mix(a.x, 112 + i * 44, t), mix(a.y, 452, t), {
              width: mix(a.w, 44.5, t),
              height: mix(a.h, 4, t),
              background: t > 0.9 ? C.ink : weights[name] ? C.green : C.cash,
              opacity: mix(0.07, 1, t),
            })}
          />
        );
      })}
    </>
  );
};

const EndCard = () => (
  <>
    <div style={at(112, 252, { fontSize: 160, fontWeight: 700, letterSpacing: "-0.04em" })}>Conviction</div>
    <div style={at(112, 492, { fontSize: 72, fontWeight: 600 })}>It quotes, or it refuses.</div>
    <div style={at(112, 700, { fontSize: 72, fontWeight: 700, color: C.green })}>conviction-okgk.onrender.com</div>
  </>
);

const Mark = () => {
  const frame = useCurrentFrame();
  const footage = [[300, 660], [960, 1320], [1620, 2040], [2400, 2640]].some(([a, b]) => frame >= a && frame < b);
  if (footage) return null;
  // first film's mark: drawing in S1, small watermark in the middle, grown again on the end card
  const own = frame < 240 ? openingFrame(frame) : frame < 2640 ? 500 : 1660 + (frame - 2640);
  return (
    <Freeze frame={own}>
      <QuoteMark />
    </Freeze>
  );
};

export const Submission = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: C.paper, color: C.ink, fontFamily: FONT, fontWeight: 500, lineHeight: 1.2 }}>
      {frame >= 1320 && frame < 1560 && <Wall />}
      <Tiles />
      <Replay from={0} to={240} map={openingFrame}>
        <S1 />
      </Replay>
      <Sequence from={240} durationInFrames={60}>
        <Caption lines={["Three agents argue each name", "from the same evidence."]} />
      </Sequence>
      <Sequence from={300} durationInFrames={360}>
        <Footage clip="A" trimBefore={12} />
      </Sequence>
      <Replay from={660} to={900} map={(t) => Math.min(270 + t, 442)}>
        <S3 />
      </Replay>
      <Sequence from={900} durationInFrames={60}>
        <Caption lines={["Click a claim and", "the exact sentence opens."]} />
      </Sequence>
      <Sequence from={960} durationInFrames={360}>
        <Footage clip="B" />
      </Sequence>
      <Replay from={1320} to={1560} map={(t) => Math.min(1200 + t, 1405)}>
        <S8 />
      </Replay>
      <Sequence from={1560} durationInFrames={60}>
        <Caption lines={["A document tries to give orders.", "It never reaches an agent."]} />
        {/* the footage skips the wait, so say how long it is */}
        <Reveal from={12} style={at(112, 700, { fontSize: 48, color: C.muted })}>The run takes a few minutes.</Reveal>
      </Sequence>
      {/* typing and the press, then a jump over the wait to the result */}
      <Sequence from={1620} durationInFrames={270}>
        <Footage clip="C" />
      </Sequence>
      <Sequence from={1890} durationInFrames={150}>
        <OffthreadVideo muted src={staticFile("clips/clip-C.mp4")} trimBefore={4482} />
      </Sequence>
      <Replay from={2040} to={2400} map={(t) => Math.min(990 + t * 0.625, 1199)}>
        <S7 />
      </Replay>
      <Sequence from={2400} durationInFrames={240}>
        <Footage clip="D" />
      </Sequence>
      <Sequence from={2640} durationInFrames={60}>
        <EndCard />
      </Sequence>
      <Mark />
    </AbsoluteFill>
  );
};
