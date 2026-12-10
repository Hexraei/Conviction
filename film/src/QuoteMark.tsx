// Draws large in S1, rides top-left as a watermark, grows back to 120px in S10.
import { useCurrentFrame } from "remotion";
import { C } from "./theme";
import { mix, pop, ramp } from "./ui";

const COMMA =
  "M80 20C40 35 12 68 12 108c0 25 17 38 36 38s34-14 34-33-14-31-32-31c-2 0-4 0-6 1 3-20 17-37 44-49z";

export const QuoteMark = () => {
  const frame = useCurrentFrame();
  const draw = ramp(frame, -4, 12); // already under way on frame 0
  const shrink = pop(frame, 120, 200, 24);
  const grow = pop(frame, 1660, 200, 20);
  const width = mix(mix(420, 72, shrink), 120, grow);
  return (
    <svg
      viewBox="0 0 200 160"
      width={width}
      height={width * 0.8}
      style={{ position: "absolute", left: mix(220, 112, shrink), top: mix(372, 112, shrink) }}
    >
      {[0, 100].map((dx) => (
        <path
          key={dx}
          d={COMMA}
          transform={`translate(${dx} 0)`}
          pathLength={1}
          strokeDasharray={1}
          strokeDashoffset={1 - draw}
          stroke={C.ink}
          strokeWidth={5}
          strokeLinejoin="round"
          fill={C.ink}
          fillOpacity={ramp(frame, 12, 22)}
        />
      ))}
    </svg>
  );
};
