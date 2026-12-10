// The one visual that survives the film: 25 tiles, born in S4, weighted in S6, dimmed in S8, collapsed in S10.
import { useCurrentFrame } from "remotion";
import data from "./data.json";
import { C } from "./theme";
import { at, bump, mix, pop, ramp } from "./ui";

const probs: Record<string, number> = data.probs;
const weights: Record<string, string> = data.weights;
const names = Object.keys(probs).sort();
export const sorted = [...names].sort((a, b) => probs[b] - probs[a]);
const SCALE = 0.65; // bar track covers probabilities 0 to 0.65
const OPEN = "SBIN";
// the opening tile is drawn last so it sits over its neighbours without a z-index
const drawOrder = [...names.filter((n) => n !== OPEN), OPEN];

type Box = { x: number; y: number; w: number; h: number };

const cell = (index: number, x: number, y: number, w: number, h: number, gap: number): Box => {
  const tw = (w - 4 * gap) / 5;
  const th = (h - 4 * gap) / 5;
  return { x: x + (index % 5) * (tw + gap), y: y + Math.floor(index / 5) * (th + gap), w: tw, h: th };
};

const lerpBox = (a: Box, b: Box, t: number): Box => ({
  x: mix(a.x, b.x, t),
  y: mix(a.y, b.y, t),
  w: mix(a.w, b.w, t),
  h: mix(a.h, b.h, t),
});

export const wide = (i: number) => cell(i, 112, 300, 1696, 668, 16);
const narrow = (i: number) => cell(i, 112, 232, 1288, 736, 10);
const CARD: Box = { x: 112, y: 312, w: 1696, h: 656 };

/** The S4 and S6 board, plus the SBIN tile opening into the S5 card. */
const Board = () => {
  const frame = useCurrentFrame();
  const open = pop(frame, 660, 200, 20) - pop(frame, 826, 200, 18);
  const weighted = frame >= 750;

  return (
    <>
      {drawOrder.map((name) => {
        const i = names.indexOf(name);
        const rank = sorted.indexOf(name);
        const born = 450 + Math.floor(i / 5) * 15 + (i % 5);
        if (frame < born) return null;
        const resort = pop(frame, 600 + (rank % 5), 18, 24);
        let box = lerpBox(wide(i), wide(rank), resort);
        const isOpen = name === OPEN;
        if (weighted) box = narrow(rank);
        if (isOpen && open > 0) box = lerpBox(weighted ? narrow(rank) : wide(rank), CARD, open);

        const held = Boolean(weights[name]);
        const green = held ? ramp(frame, 630, 636) : 0;
        const appear = pop(frame, born, 200, 10);
        const fade = isOpen ? 1 : 1 - Math.min(1, open * 2);
        const opened = isOpen && open > 0.02;
        const on = green > 0.5 && !opened;
        const grey = weighted && !held && !opened;
        const lift = weighted ? 0 : 6 * green;
        const p = probs[name];
        const shown = p * ramp(frame, born, born + 14);
        const weight = held ? (Number(weights[name]) * ramp(frame, 855, 879)).toFixed(1) : "";
        const base = data.baseRate / SCALE;

        return (
          <div
            key={name}
            style={at(box.x, box.y - lift, {
              width: box.w,
              height: box.h,
              boxSizing: "border-box",
              border: `1px solid ${on ? C.green : C.line}`,
              background: on ? C.green : grey ? C.cash : C.card,
              color: on ? C.card : C.ink,
              opacity: appear * fade,
              overflow: "hidden",
            })}
          >
            <div style={at(weighted && !opened ? 12 : 20, opened ? 28 : 12, { letterSpacing: "-0.02em", fontSize: opened ? mix(34, 72, open) : 34, fontWeight: 700 })}>
              {name}
            </div>
            {!opened && !weighted && (
              <>
                <div style={at(20, 54, { fontSize: 40, fontWeight: 600 })}>{shown.toFixed(4)}</div>
                <div style={at(20, box.h - 18, { width: box.w - 40, height: 8, background: on ? "#ffffff55" : C.line })}>
                  <div
                    style={at(Math.min(base, shown / SCALE) * (box.w - 40), 0, {
                      width: Math.abs(shown / SCALE - base) * (box.w - 40),
                      height: 8,
                      background: on ? C.card : p > data.baseRate ? C.ink : C.muted,
                    })}
                  />
                  <div style={at(base * (box.w - 40) - 1, -5, { width: 3, height: 18, background: on ? C.card : C.muted })} />
                  <div
                    style={at(((data.baseRate + data.edge) / SCALE) * (box.w - 40) - 2, -22, {
                      width: 4,
                      height: 36 * ramp(frame, 630, 640),
                      background: on ? C.card : C.green,
                    })}
                  />
                </div>
              </>
            )}
            {!opened && weighted && held && (
              <div style={at(12, 62, { fontSize: 56, fontWeight: 700, scale: String(bump(frame, 879)) })}>{weight}</div>
            )}
          </div>
        );
      })}
    </>
  );
};

/** S10: the tiles come back small and collapse into one rule under the wordmark. */
const Collapse = () => {
  const frame = useCurrentFrame();
  const t = pop(frame, 1646, 200, 16);
  return (
    <>
      {sorted.map((name, i) => {
        const small = cell(i, 660, 660, 600, 300, 10);
        const rule: Box = { x: 112 + i * 44, y: 452, w: 44, h: 4 };
        const box = lerpBox(small, rule, t);
        const held = Boolean(weights[name]);
        return (
          <div
            key={name}
            style={at(box.x, box.y, {
              width: box.w + 0.5,
              height: box.h,
              background: t > 0.9 ? C.ink : held ? C.green : C.cash,
              opacity: ramp(frame, 1622 + i * 0.4, 1630 + i * 0.4),
            })}
          />
        );
      })}
    </>
  );
};

export const Grid = () => {
  const frame = useCurrentFrame();
  if (frame >= 1620) return <Collapse />;
  if (frame >= 1200 && frame < 1410) {
    return (
      <div style={{ opacity: 0.07 }}>
        {sorted.map((name, i) => {
          const box = wide(i);
          return (
            <div
              key={name}
              style={at(box.x, box.y, { width: box.w, height: box.h, background: weights[name] ? C.green : C.cash })}
            />
          );
        })}
      </div>
    );
  }
  if (frame >= 450 && frame < 990) {
    return (
      <div style={{ opacity: 1 - ramp(frame, 982, 990) }}>
        <Board />
      </div>
    );
  }
  return null;
};
