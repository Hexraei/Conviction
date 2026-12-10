import { Composition } from "remotion";
import { Film } from "./Film";
import { Submission } from "./Submission";

export const Root = () => (
  <>
    <Composition id="Launch" component={Film} durationInFrames={1800} fps={30} width={1920} height={1080} />
    <Composition id="Submission" component={Submission} durationInFrames={2700} fps={30} width={1920} height={1080} />
  </>
);
