import { useCurrentFrame } from "remotion";
import { C } from "./theme";
import { at, bump, card, mix, pop, ramp, Reveal, Scene } from "./ui";

const TITLE = { fontSize: 72, fontWeight: 700, letterSpacing: "-0.02em" } as const;

export const S1 = () => {
  const frame = useCurrentFrame();
  const line = { fontSize: 140, fontWeight: 700, letterSpacing: "-0.035em" };
  return (
    <Scene from={0} to={150}>
      <div style={at(740, 720, { width: 1068 * ramp(frame, 16, 30) * (1 - ramp(frame, 142, 150)), height: 4, background: C.ink })} />
      <Reveal from={30} out={142} style={at(740, 350, line)}>It quotes,</Reveal>
      <div style={at(740, 520, { ...line, display: "flex", gap: 36 })}>
        <Reveal from={38} out={142}>or it</Reveal>
        <Reveal from={45} out={142}>refuses.</Reveal>
      </div>
    </Scene>
  );
};

export const S2 = () => {
  const frame = useCurrentFrame();
  return (
    <Scene from={150} to={270}>
      <div style={at(112, 232, { display: "flex", fontSize: 160, fontWeight: 700, letterSpacing: "-0.04em", clipPath: `inset(-20% 0 -4% ${ramp(frame, 262, 270) * 100}%)` })}>
        {[..."Conviction"].map((letter, i) => {
          const t = pop(frame, 150 + i * 2, 200, 14);
          return (
            <span key={i} style={{ opacity: t, translate: `0 ${24 * (1 - t)}px` }}>{letter}</span>
          );
        })}
      </div>
      <Reveal from={174} out={262} style={at(112, 448, { fontSize: 64 })}>An autonomous NSE research desk.</Reveal>
      <Reveal from={210} out={262} style={at(112, 580, { fontSize: 56, color: C.muted })}>25 large-cap Indian stocks.</Reveal>
      <Reveal from={225} out={262} style={at(112, 660, { fontSize: 56, color: C.muted })}>Next 20 trading days.</Reveal>
      {Array.from({ length: 25 }, (_, i) => {
        const born = 152 + i * 4;
        return frame < born ? null : (
          <div key={i} style={at(112 + i * 70, 820 - (frame === born ? 1 : 0), { width: 16, height: 96, background: C.ink, scale: frame < born + 2 ? "1.1" : "1" })} />
        );
      })}
    </Scene>
  );
};

export const S3 = () => {
  const frame = useCurrentFrame();
  const bar = (x: number, y: number, w: number) => <div style={at(x, y, { width: w, height: 18, background: C.line })} />;
  const refused = frame >= 360;
  return (
    <Scene from={270} to={450}>
      <Reveal from={276} out={443} style={at(212, 116, TITLE)}>Every claim is quoted, or refused.</Reveal>

      <div style={at(112, 260, { ...card, width: 800, height: 440 })}>
        {bar(48, 56, 660)}
        {bar(48, 102, 520)}
        <div style={at(48, 164, { fontSize: 48, fontWeight: 600, lineHeight: 1.45 })}>
          {["SME Advances grew by", "21.02% YoY"].map((text, i) => (
            <div key={text} style={{ width: "fit-content", padding: "0 10px", background: `linear-gradient(90deg, #0E7C662B ${ramp(frame, 300 + i * 5, 305 + i * 5) * 100}%, transparent 0)` }}>{text}</div>
          ))}
        </div>
        <Reveal from={310} style={at(58, 322, { fontSize: 36, color: C.green, fontWeight: 600 })}>SBIN-NSE-18#p7</Reveal>
        {bar(48, 392, 600)}
      </div>

      <div style={at(944, 260, { ...card, width: 864, height: 200 })}>
        <svg width={96} height={96} viewBox="0 0 96 96" style={at(44, 52)}>
          <path d="M14 50l22 22 46-50" fill="none" stroke={C.green} strokeWidth={12} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - ramp(frame, 330, 338)} />
        </svg>
        <Reveal from={332} style={at(176, 66, { fontSize: 56, fontWeight: 600 })}>Verified, word for word.</Reveal>
      </div>

      <div style={at(944, 484, { ...card, width: 864, height: 216, translate: `0 ${8 * ramp(frame, 368, 374)}px`, opacity: ramp(frame, 350, 356) })}>
        {bar(48, 44, 640)}
        <div style={at(32, 51, { width: 700 * ramp(frame, 360, 370), height: 6, background: C.red })} />
        {refused && (
          <>
            <Reveal from={364} style={at(48, 86, { fontSize: 48 })}>No verbatim sentence.</Reveal>
            <Reveal from={368} style={at(48, 146, { fontSize: 48, fontWeight: 700, color: C.red })}>Refused.</Reveal>
          </>
        )}
      </div>

      {frame >= 381 && (
        <div style={at(112, 740, { fontSize: 200, fontWeight: 700, lineHeight: 1.1, width: 400, scale: String(bump(frame, 405)), fontVariantNumeric: "tabular-nums" })}>
          {Math.round(340 * ramp(frame, 381, 405))}
        </div>
      )}
      <Reveal from={384} style={at(556, 780, { fontSize: 64, fontWeight: 600 })}>claims cited and verified.</Reveal>
      <Reveal from={396} style={at(556, 870, { fontSize: 64, color: C.muted })}>0 blocked.</Reveal>
    </Scene>
  );
};

export const S4 = () => (
  <Scene from={450} to={660}>
    <Reveal from={456} out={558} style={at(212, 116, TITLE)}>25 names.</Reveal>
    <Reveal from={564} out={618} style={at(212, 116, TITLE)}>P(beat) over 20 trading days.</Reveal>
    <Reveal from={624} style={at(212, 116, { ...TITLE, color: C.green })}>10 of 25 names held.</Reveal>
  </Scene>
);

export const S5 = () => {
  const frame = useCurrentFrame();
  const opened = pop(frame, 780, 200, 12);
  return (
    <Scene from={660} to={840}>
      <div style={{ position: "absolute", inset: 0, zIndex: 3, opacity: 1 - ramp(frame, 822, 828) }}>
        {["Bull.", "Bear.", "Risk.", "Judge."].map((role, i) => {
          const from = [672, 690, 720, 750][i];
          const t = pop(frame, from, 200, 14);
          return frame < from ? null : (
            <div key={role} style={at(160, 444 + i * 128, { ...card, width: 420, height: 108, fontSize: 56, fontWeight: 700, padding: "20px 32px", translate: `${24 * (1 - t)}px 0`, opacity: t, background: C.paper })}>
              {role}
            </div>
          );
        })}
        <Reveal from={765} style={at(660, 444, { fontSize: 38, fontWeight: 600, color: C.green, border: `2px solid ${C.green}`, padding: "10px 24px" })}>SBIN-NSE-18#p5</Reveal>
        {frame >= 780 && (
          <div style={at(660, 564, { fontSize: 56, fontWeight: 600, lineHeight: 1.5, opacity: opened, translate: `0 ${mix(-16, 0, opened)}px` })}>
            {["“Operating Profit for Q3FY26", "up by 39.54% YoY", "to ₹32,862 crores.”"].map((text, i) => (
              <div key={text} style={{ width: "fit-content", backgroundImage: `linear-gradient(${C.green}, ${C.green})`, backgroundRepeat: "no-repeat", backgroundPosition: "0 100%", backgroundSize: `${ramp(frame, 788 + i * 6, 794 + i * 6) * 100}% 6px` }}>{text}</div>
            ))}
          </div>
        )}
        <Reveal from={786} style={at(212, 116, TITLE)}>The exact sentence,</Reveal>
        <Reveal from={790} style={at(212, 196, TITLE)}>from the exact document.</Reveal>
      </div>
    </Scene>
  );
};

export const S6 = () => {
  const frame = useCurrentFrame();
  const R = 140;
  const around = 2 * Math.PI * R;
  const invested = ramp(frame, 870, 888);
  const cash = ramp(frame, 888, 900);
  const ring = (colour: string, start: number, share: number) => (
    <circle cx={180} cy={180} r={R} fill="none" stroke={colour} strokeWidth={48} strokeDasharray={`${share * around} ${around}`} transform={`rotate(${-90 + start * 360} 180 180)`} />
  );
  const copy = (y: number, extra = {}) => at(1432, y, { fontSize: 48, fontWeight: 600, ...extra });
  return (
    <Scene from={840} to={990}>
      <div style={{ opacity: 1 - ramp(frame, 982, 990) }}>
        <svg width={360} height={360} style={at(1436, 212)}>
          {ring(C.green, 0, 0.576 * invested)}
          {ring(C.cash, 0.576, 0.424 * cash)}
        </svg>
        <Reveal from={848} style={at(212, 116, { fontSize: 64, fontWeight: 700 })}>10 of 25 names.</Reveal>
        <Reveal from={880} style={copy(610, { color: C.green })}>57.6% invested.</Reveal>
        <Reveal from={896} style={copy(686, { color: C.muted })}>42.4% cash.</Reveal>
        {frame >= 915 && (
          <div style={at(1428, 800, { width: 350, boxSizing: "border-box", border: `4px solid ${C.ink}`, padding: "18px 24px", fontSize: 40, fontWeight: 700, scale: String(mix(1.1, 1.04, pop(frame, 915, 14, 14))), rotate: "-3deg" })}>
            Paper only.<br />No real orders.
          </div>
        )}
      </div>
    </Scene>
  );
};
