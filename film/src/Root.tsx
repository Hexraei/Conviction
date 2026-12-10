import { Composition } from "remotion";
import { Film } from "./Film";

export const Root = () => (
  <Composition id="Launch" component={Film} durationInFrames={1800} fps={30} width={1920} height={1080} />
);
