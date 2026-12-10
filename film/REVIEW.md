# Conviction launch film: self-review

Render: `npm run render` writes `out/conviction-launch.mp4`. ffprobe: 1920x1080, 30/1, 1800 frames, 60.00 s, H.264, no audio.
Stills: `npm run stills`. Data: `npm run data` reads `outputs/live` and fails if a figure no longer matches the copy.

**The film is silent.** There is no `public/music.mp3`, and the render script passes `--muted`; muxing is not built yet.
Cut frames for a music edit: 0, 150, 270, 450, 660, 840, 990, 1200, 1410, 1620.

## Missing or unreadable
- Nothing found missing in the sampled stills. No placeholder numbers.
- Safe margin: sampled every 5th frame outside S8. Only frame 1410 is flagged: the tab bar rising from the bottom edge.
- S8's document wall is full bleed on purpose.

## Timing
- Not watched at 1x by a person. The points below come from frame arithmetic and stills.
- Frames 780 to 822: the S5 quote is on screen about 1.4 s. A viewer will not finish it.
- Frames 1410 to 1620: each tab card gets 1 s for a number and a purpose.
- Frames 1230 to 1410: five stat blocks arrive in 4 s.

## Detail
- At 50% size, tile tickers and tab names (34px) are the smallest text; they read in the stills.
- The first frame of each S9 card is blank, as the number wipes in.

## Changed from the brief (approved with the storyboard)
- "10 of 25 names held", because 11 names clear the edge and HCLTECH is dropped by the exit rule.
- "29 screen cases run" and "Outside suite: 13 classes", because they are two separate test sets.
- Bars start at the 42.9% base rate, not 50%.
- S4 rows land one per beat, S5 arguments and S8 blocks every half bar, "Every view is a proof" at 1621.
- Counters never overshoot their true value; the overshoot is on size.

## Tighten first
1. S5: shorten the quote to "up by 39.54% YoY", or open the passage earlier.
2. S9: drop the purpose line, keep tab and number.
3. S8: merge the two suite blocks into the cell strip.
