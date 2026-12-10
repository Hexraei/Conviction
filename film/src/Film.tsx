import { AbsoluteFill, useCurrentFrame } from "remotion";
import { Grid } from "./Grid";
import { QuoteMark } from "./QuoteMark";
import { S1, S2, S3, S4, S5, S6 } from "./scenes-a";
import { S10, S7, S8, S9 } from "./scenes-b";
import { C, FONT } from "./theme";

export const Film = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: C.paper, color: C.ink, fontFamily: FONT, fontWeight: 500, lineHeight: 1.2 }}>
      {frame >= 1200 && frame < 1410 && <Wall />}
      <Grid />
      <S1 />
      <S2 />
      <S3 />
      <S4 />
      <S5 />
      <S6 />
      <S7 />
      <S8 />
      <S9 />
      <S10 />
      <QuoteMark />
    </AbsoluteFill>
  );
};

/** S8 background texture: a wall of document glyphs. */
export const Wall = () => {
  const frame = useCurrentFrame();
  const dim = frame >= 1380 ? 0.35 : 0.7;
  return (
    <svg width={1920} height={1080} style={{ position: "absolute", opacity: dim }}>
      <defs>
        <pattern id="doc" width={80} height={104} patternUnits="userSpaceOnUse">
          <path d="M16 14h34l14 14v62H16z M24 40h32 M24 52h32 M24 64h22" fill="none" stroke={C.cash} strokeWidth={2} />
        </pattern>
      </defs>
      <rect width={1920} height={1080} fill="url(#doc)" />
    </svg>
  );
};
