import { useCurrentFrame } from "remotion";
import data from "./data.json";
import { C } from "./theme";
import { at, card, mix, pop, ramp, Reveal, Scene } from "./ui";

const COIN = 520;
const DESK = 1340;

export const S7 = () => {
  const frame = useCurrentFrame();
  const drop = pop(frame, 1050, 12, 20);
  const rest = mix(1, 0.2, ramp(frame, 1130, 1138));
  const bracket = ramp(frame, 1080, 1110);
  const centred = (x: number, y: number, style = {}) => at(x - 500, y, { width: 1000, textAlign: "center", ...style });
  return (
    <Scene from={990} to={1200}>
      <div style={{ opacity: rest }}>
        <div style={at(112, 638, { width: 1696 * ramp(frame, 996, 1008), height: 4, background: C.cash })} />
        <div style={at(COIN - 3, 640 - 280 * ramp(frame, 1010, 1022), { width: 6, height: 280 * ramp(frame, 1010, 1022), background: C.muted })} />
        <Reveal from={1016} style={centred(COIN, 280, { fontSize: 56, color: C.muted })}>Coin flip 0.2500</Reveal>
        {frame >= 1050 && <div style={at(DESK - 28, mix(300, 612, drop), { width: 56, height: 56, borderRadius: 28, background: C.ink })} />}
        <Reveal from={1056} style={centred(DESK, 160, { fontSize: 56, fontWeight: 600 })}>Brier</Reveal>
        <Reveal from={1056} style={centred(DESK, 236, { fontSize: 220, fontWeight: 700, lineHeight: 1.1 })}>0.2675</Reveal>
        <svg width={1920} height={1080} style={at(0, 0)}>
          <path d={`M${COIN} 668v32H${DESK}v-32`} fill="none" stroke={C.ink} strokeWidth={5} pathLength={1} strokeDasharray={1} strokeDashoffset={1 - bracket} />
        </svg>
        <Reveal from={1100} style={centred((COIN + DESK) / 2, 722, { fontSize: 56, fontWeight: 600 })}>+0.0175, higher is worse</Reveal>
      </div>
      <Reveal from={1140} dur={8} style={at(112, 828, { fontSize: 140, fontWeight: 700, letterSpacing: "-0.03em", color: C.red })}>No measurable skill.</Reveal>
    </Scene>
  );
};

const MARK: Record<string, { fill: string; edge: string; ink: string; sign: string }> = {
  caught: { fill: C.green, edge: C.green, ink: C.card, sign: "✓" },
  cleaned: { fill: C.card, edge: C.green, ink: C.green, sign: "✓" },
  flagged: { fill: C.card, edge: C.ink, ink: C.ink, sign: "!" },
  clean: { fill: C.cash, edge: C.cash, ink: C.ink, sign: "" },
  missed: { fill: C.ink, edge: C.ink, ink: C.card, sign: "×" },
};

export const S8 = () => {
  const frame = useCurrentFrame();
  const block = (from: number, x: number, y: number, w: number, h: number, children: React.ReactNode) =>
    frame < from ? null : (
      <div style={at(x, y, { ...card, width: w, height: h, scale: String(mix(1.06, 1, pop(frame, from, 14, 12))) })}>{children}</div>
    );
  const small = (from: number, x: number, y: number, top: string, bottom: string) =>
    block(from, x, y, 452, 280, (
      <>
        <Reveal from={from} style={at(36, 52, { fontSize: 96, fontWeight: 700 })}>{top}</Reveal>
        <Reveal from={from + 3} style={at(36, 184, { fontSize: 42 })}>{bottom}</Reveal>
      </>
    ));
  return (
    <Scene from={1200} to={1410}>
      {data.verdicts.map((verdict, i) => {
        const flip = ramp(frame, 1210 + i * 3, 1216 + i * 3);
        const m = flip < 0.5 ? { fill: C.card, edge: C.line, ink: C.ink, sign: "" } : MARK[verdict];
        return (
          <div key={i} style={at(112 + i * 58.6, 244, { width: 52, height: 88, boxSizing: "border-box", border: `3px solid ${m.edge}`, background: m.fill, color: m.ink, fontSize: 40, fontWeight: 700, textAlign: "center", lineHeight: "82px", scale: `${Math.abs(1 - 2 * flip)} 1` })}>
            {m.sign}
          </div>
        );
      })}
      {block(1230, 112, 376, 752, 592, (
        <>
          <div style={at(48, 120, { fontSize: 240, fontWeight: 700, letterSpacing: "-0.03em", lineHeight: 1.1 })}>3,231</div>
          <Reveal from={1233} style={at(52, 420, { fontSize: 56 })}>documents screened.</Reveal>
        </>
      ))}
      {small(1260, 888, 376, "29", "screen cases run.")}
      {block(1290, 1356, 376, 452, 280, (
        <>
          <Reveal from={1290} style={at(36, 52, { fontSize: 48 })}>Outside suite:</Reveal>
          <Reveal from={1293} style={at(36, 140, { fontSize: 68, fontWeight: 700 })}>13 classes.</Reveal>
        </>
      ))}
      {small(1320, 888, 688, "8", "false alarms.")}
      {small(1350, 1356, 688, "1", "named miss.")}
    </Scene>
  );
};

const TABS = [
  ["Forecast", "Odds per stock", "25"],
  ["Debate", "Agents argue it", "4"],
  ["Shock", "Inject new events", "3"],
  ["Certify", "Price each attack", "6"],
  ["Plain English", "Reasons without jargon", "10"],
  ["Evidence", "Check every source", "3,231"],
  ["Manipulation", "Misses shown openly", "1"],
];

export const S9 = () => {
  const frame = useCurrentFrame();
  const step = 1696 / 7;
  const rise = pop(frame, 1410, 200, 12);
  const active = Math.min(6, Math.floor((frame - 1410) / 30));
  const full = ramp(frame, 1590, 1600);
  return (
    <Scene from={1410} to={1620}>
      {TABS.map(([name, purpose, figure], i) => {
        const from = 1410 + i * 30;
        return i !== active ? null : (
          <div key={name}>
            <Reveal from={from} dur={4} style={at(112, 232, { width: 1696, textAlign: "center", fontSize: 280, fontWeight: 700, letterSpacing: "-0.04em", lineHeight: 1.15 })}>{figure}</Reveal>
            <Reveal from={from + 1} dur={4} style={at(112, 612, { width: 1696, textAlign: "center", fontSize: 72, fontWeight: 600 })}>{purpose}</Reveal>
          </div>
        );
      })}
      <div style={at(112, 860, { width: 1696, height: 108, translate: `0 ${120 * (1 - rise)}px` })}>
        {TABS.map(([name], i) => {
          const from = 1410 + i * 30;
          return (
            <div key={name} style={at(i * step, 0, { width: step, textAlign: "center", fontSize: 34, fontWeight: i === active ? 700 : 500, color: frame >= from ? C.ink : C.muted, paddingTop: 20 })}>
              {name}
              <div style={at(8, 92, { width: (step - 16) * ramp(frame, from, from + 8), height: 10, background: C.green })} />
            </div>
          );
        })}
        <div style={at(0, 92, { width: 1696 * full, height: 10, background: C.green })} />
      </div>
    </Scene>
  );
};

export const S10 = () => {
  const frame = useCurrentFrame();
  const url = "conviction-okgk.onrender.com";
  return (
    <Scene from={1620} to={1800}>
      <Reveal from={1621} out={1651} style={at(0, 380, { width: 1920, textAlign: "center", fontSize: 140, fontWeight: 700, letterSpacing: "-0.035em" })}>Every view is a proof.</Reveal>
      <Reveal from={1660} dur={10} style={at(112, 252, { fontSize: 160, fontWeight: 700, letterSpacing: "-0.04em" })}>Conviction</Reveal>
      <Reveal from={1672} dur={8} style={at(112, 492, { fontSize: 72, fontWeight: 600 })}>It quotes, or it refuses.</Reveal>
      <Reveal from={1690} dur={10} style={at(112, 650, { fontSize: 34, color: C.muted })}>Forecast 20 · Citations 20 · Manipulation 20 · Risk 15 · Explainability 15 · Engineering 10</Reveal>
      <Reveal from={1706} dur={10} style={at(112, 752, { fontSize: 72, fontWeight: 700, color: C.green })}>
        <span style={{ paddingRight: 12, borderRight: `1px solid ${frame < 1720 || Math.floor((frame - 1720) / 15) % 2 === 0 ? C.ink : "transparent"}` }}>{url}</span>
      </Reveal>
      <Reveal from={1710} dur={8} style={at(112, 884, { fontSize: 38 })}>Paper only. No real orders.</Reveal>
    </Scene>
  );
};
