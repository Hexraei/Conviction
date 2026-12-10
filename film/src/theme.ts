import { loadFont } from "@remotion/fonts";
import ext500 from "@fontsource/inter/files/inter-latin-ext-500-normal.woff2";
import ext600 from "@fontsource/inter/files/inter-latin-ext-600-normal.woff2";
import ext700 from "@fontsource/inter/files/inter-latin-ext-700-normal.woff2";
import latin500 from "@fontsource/inter/files/inter-latin-500-normal.woff2";
import latin600 from "@fontsource/inter/files/inter-latin-600-normal.woff2";
import latin700 from "@fontsource/inter/files/inter-latin-700-normal.woff2";

const LATIN = "U+0000-00FF, U+2000-206F";
const EXT = "U+0100-02FF, U+20A0-20CF"; // the rupee sign lives here

for (const [url, weight, unicodeRange] of [
  [latin500, "500", LATIN],
  [latin600, "600", LATIN],
  [latin700, "700", LATIN],
  [ext500, "500", EXT],
  [ext600, "600", EXT],
  [ext700, "700", EXT],
]) {
  loadFont({ family: "Inter", url, weight, unicodeRange });
}

export const C = {
  paper: "#FAF9F5",
  card: "#FFFFFF",
  line: "#E4E1D8",
  ink: "#16161A",
  muted: "#6E6E76",
  green: "#0E7C66",
  red: "#C2402C",
  cash: "#D6D2C6",
};

export const FONT = "Inter, system-ui, sans-serif";
