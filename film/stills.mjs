import { bundle } from "@remotion/bundler";
import { renderStill, selectComposition } from "@remotion/renderer";
import { fileURLToPath } from "node:url";

const frames = process.argv.length > 2 ? process.argv.slice(2).map(Number) : [30, 120, 300, 560, 780, 960, 1120, 1300, 1500, 1700];
const serveUrl = await bundle({ entryPoint: fileURLToPath(new URL("./src/index.ts", import.meta.url)) });
const composition = await selectComposition({ serveUrl, id: "Launch" });
for (const frame of frames) {
  const output = fileURLToPath(new URL(`./out/stills/${String(frame).padStart(4, "0")}.png`, import.meta.url));
  await renderStill({ composition, serveUrl, frame, output });
  console.log(frame);
}
