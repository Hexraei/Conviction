# Accessibility

Measured on the live page, not asserted in the source. The page at https://conviction-tau.vercel.app/ (commit fb276cb) was walked in a real Chrome at 1280 px on 10 December 2026, across all six tabs and with the source drawer open. It renders 45 distinct text colour pairs; the lowest is **4.76:1** and no pair falls below its WCAG 2.1 AA threshold. Nothing in the palette needed to change.

## How the numbers were measured

- **Contrast.** A script collected every element that carries its own text, resolved each one's effective background by compositing its ancestors' background colours over the page background, and computed the WCAG 2.1 ratio `(L1 + 0.05) / (L2 + 0.05)` from the relative luminance of the composited colours. The colours are the computed `rgb()` values Chrome used, so what is measured is what a reader sees, not what the stylesheet intends.
- **Pairs are distinct by colour, size and weight.** 45 of them. A pair that appears on several tabs is listed once, with the tabs and the number of places on each.
- **Structure.** A second pass counted headings, form controls, table headers, live regions, scroll regions, ids and dialog attributes in the rendered DOM.
- **Keyboard.** Checked by pressing keys in that browser: Tab, Enter, Escape.

## Contrast: every text pair the page renders

Lowest first. AA needs 4.5:1 for text under 18.66 px bold or 24 px, and 3:1 for text at or above it.

| Ratio | Text | On | Size / weight | Where it appears | AA needs |
|---|---|---|---|---|---|
| 4.76:1 | muted grey `#8a939e` | chip fill / rule `#232830` | 12px / 600 | `chip muted` on forecast (14), debate (2), shock (2), certify (2), plain (2), evidence (2) | 4.5:1 |
| 5.78:1 | red (down) `#f0616d` | panel `#12151a` | 24px / 600 | `num down` on forecast (1) | 3:1 (large text) |
| 5.78:1 | red (down) `#f0616d` | panel `#12151a` | 14px / 600 | `num down` on certify (1) | 4.5:1 |
| 5.88:1 | muted grey `#8a939e` | panel `#12151a` | 11px / 600 | `sortbtn` on forecast (14), certify (12), evidence (7) | 4.5:1 |
| 5.88:1 | muted grey `#8a939e` | panel `#12151a` | 10px / 600 | `I` on forecast (6) | 4.5:1 |
| 5.88:1 | muted grey `#8a939e` | panel `#12151a` | 12px / 400 | `cap` on forecast (4) | 4.5:1 |
| 5.88:1 | muted grey `#8a939e` | panel `#12151a` | 13px / 400 | `note` on shock (1), certify (1), evidence (2) | 4.5:1 |
| 6.11:1 | red (down) `#f0616d` | page background `#0c0e11` | 14px / 600 | `num down` on certify (9) | 4.5:1 |
| 6.11:1 | red (down) `#f0616d` | page background `#0c0e11` | 20px / 600 | `num down` on forecast (5) | 4.5:1 |
| 6.21:1 | muted grey `#8a939e` | page background `#0c0e11` | 13px / 400 | `note` on forecast (4), debate (18), shock (2), certify (6), evidence (18) | 4.5:1 |
| 6.21:1 | muted grey `#8a939e` | page background `#0c0e11` | 12px / 400 | `nm` on forecast (11), debate (11), shock (6), certify (6), plain (6), evidence (6) | 4.5:1 |
| 6.21:1 | muted grey `#8a939e` | page background `#0c0e11` | 13px / 600 | `A` on forecast (5), debate (5), shock (5), certify (5), plain (5), evidence (5) | 4.5:1 |
| 6.21:1 | muted grey `#8a939e` | page background `#0c0e11` | 14px / 600 | `dash` on forecast (15), certify (1) | 4.5:1 |
| 6.21:1 | muted grey `#8a939e` | page background `#0c0e11` | 14px / 400 | `SPAN` on forecast (5), debate (2), shock (1), certify (2), plain (1), evidence (1) | 4.5:1 |
| 6.21:1 | muted grey `#8a939e` | page background `#0c0e11` | 12px / 600 | `LABEL` on debate (1), shock (2), certify (1), evidence (7) | 4.5:1 |
| 7.91:1 | amber accent `#f2a93b` | amber chip fill `#2a2118` | 12px / 600 | `chip amber` on forecast (4), shock (1) | 4.5:1 |
| 8.26:1 | green (up) `#4cc38a` | panel `#12151a` | 24px / 600 | `num up` on forecast (1) | 3:1 (large text) |
| 8.73:1 | green (up) `#4cc38a` | page background `#0c0e11` | 12px / 600 | `chip up` on forecast (1), debate (1), shock (1), certify (1), plain (1), evidence (1) | 4.5:1 |
| 8.73:1 | green (up) `#4cc38a` | page background `#0c0e11` | 14px / 600 | `tick up` on forecast (5) | 4.5:1 |
| 9.16:1 | amber accent `#f2a93b` | panel `#12151a` | 11px / 600 | `sortbtn` on forecast (1) | 4.5:1 |
| 9.16:1 | amber accent `#f2a93b` | panel `#12151a` | 10px / 600 | `I` on forecast (1) | 4.5:1 |
| 9.68:1 | page background `#0c0e11` | amber accent `#f2a93b` | 14px / 400 | `skip` on forecast (1), debate (1), shock (1), certify (1), plain (1), evidence (1) | 4.5:1 |
| 9.68:1 | amber accent `#f2a93b` | page background `#0c0e11` | 13px / 600 | `A` on forecast (1), debate (1), shock (1), certify (1), plain (1), evidence (1) | 4.5:1 |
| 9.68:1 | page background `#0c0e11` | amber accent `#f2a93b` | 13px / 600 | `act` on shock (1), evidence (1) | 4.5:1 |
| 10.33:1 | body ink `#d3d8de` | chip fill / rule `#232830` | 12px / 600 | `chip ` on forecast (10) | 4.5:1 |
| 12.76:1 | body ink `#d3d8de` | panel `#12151a` | 14px / 400 | `P` on forecast (6), shock (1), certify (2), evidence (2) | 4.5:1 |
| 12.76:1 | body ink `#d3d8de` | panel `#12151a` | 14px / 600 | `c-name` on forecast (3), certify (2) | 4.5:1 |
| 12.76:1 | body ink `#d3d8de` | panel `#12151a` | 12px / 400 | `lnk mono` on forecast (1), evidence (1) | 4.5:1 |
| 12.76:1 | body ink `#d3d8de` | panel `#12151a` | 44px / 600 | `num` on forecast (1) | 3:1 (large text) |
| 12.76:1 | body ink `#d3d8de` | panel `#12151a` | 24px / 600 | `num` on forecast (1) | 3:1 (large text) |
| 12.76:1 | body ink `#d3d8de` | panel `#12151a` | 14px / 700 | `B` on shock (1) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 14px / 400 | `n c-rank` on forecast (135), debate (7), certify (20), plain (3), evidence (15) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 14px / 600 | `c-name` on forecast (100), debate (4), shock (2), certify (25), plain (7) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 15px / 400 | `P` on plain (66) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 12px / 400 | `lnk mono` on forecast (24), debate (7), evidence (7) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 12px / 600 | `B` on forecast (6), debate (6), shock (6), certify (8), plain (6), evidence (6) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 14px / 900 | `B` on forecast (10), certify (5) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 14px / 700 | `B` on forecast (5), debate (2), shock (1), certify (3), plain (2) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 13px / 400 | `SPAN` on debate (12) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 16px / 600 | `H2` on forecast (3), debate (1), shock (1), certify (1), plain (1), evidence (3) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 15px / 700 | `STRONG` on plain (10) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 18px / 600 | `H1` on forecast (1), debate (1), shock (1), certify (1), plain (1), evidence (1) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 32px / 600 | `big` on debate (1) | 3:1 (large text) |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 20px / 600 | `jstance` on debate (1) | 4.5:1 |
| 13.48:1 | body ink `#d3d8de` | page background `#0c0e11` | 13px / 600 | `ghost` on evidence (1) | 4.5:1 |


Readings from the table:

- **The lowest pair is 4.76:1**: muted grey `#8a939e` on the chip fill `#232830`, 12 px at weight 600. That is the muted status chip in the run bar, and it clears AA for its size by 0.26.
- **Body text** is 13.48:1 on the page and 12.76:1 on a panel. **Secondary text** is 6.21:1 on the page and 5.88:1 on a panel. **The amber accent**, which is also the link colour and the focus outline, is 9.68:1. Dark text on the amber button is 9.68:1.
- **The direction colours** are 8.73:1 green and 6.11:1 red on the page, 8.26:1 and 5.78:1 on a panel.
- **Nothing is under 4.5:1.** The three lowest pairs are 4.76, 5.78 and 5.88, all of them small text that clears the threshold.

## Contrast of things that are not text

WCAG 1.4.11 asks for 3:1 on the visual information needed to identify a control or read a graphic, not on decoration.

| Element | Colours | Ratio | Reading |
|---|---|---|---|
| Panel and table borders, chip outlines | `#232830` on `#0c0e11` | 1.30:1 | Decoration. A control is identified by its label, its text and its shape, not by this rule. |
| Hairline rules inside tables | `#1b2027` on `#0c0e11` | 1.18:1 | Decoration. |
| Focus outline | `#f2a93b` on `#0c0e11` | 9.68:1 | Passes. |
| Probability bar fill, up | `#4cc38a` on `#232830` | 6.69:1 | Passes. |
| Probability bar fill, down | `#f0616d` on `#232830` | 4.68:1 | Passes. |
| Form field border | `#232830` on `#0c0e11` | 1.30:1 | The one to watch. Every field has a visible label and its own text, so the boundary is not the only cue, but a strict reading of 1.4.11 makes this the weakest non-text pair on the page. Raising it means changing the palette, which is not this pass. |

No information is carried by colour alone: every bar, tick and chip has its value as text beside it, and each bar also carries an accessible name.

## The checklist

| Check | Status | Where | How it was verified |
|---|---|---|---|
| One `h1` | Pass | `conviction/web/index.html` | The rendered page has exactly one, "Conviction". |
| Headings never skip a level | Pass | `conviction/web/index.html` | 26 headings walked in order: h1, then h2 per section, h3 inside them. No jump. |
| Every control has a label | Pass | `conviction/web/index.html` | 12 inputs, selects and textareas; 0 without a `label for`, `aria-label` or `aria-labelledby`. |
| Table headers are scoped and tables are named | Pass | `conviction/web/index.html` | 8 tables, 103 header cells, 0 without `scope`; all 8 carry an accessible name. |
| Scroll regions are reachable and named | Pass | `conviction/web/index.html` | 7 regions with `role="region"`, `tabindex="0"` and an `aria-label` that says what scrolls. |
| Skip link | Pass | `index.html:226`, style at `:174` | Tab from the top focuses it at 0,0 and it becomes visible; Enter sets `#main`; the next Tab lands inside `main`. |
| Focus-trapped dialog | Pass | `index.html:401`, trap at `app.js:552` | Opening a passage moves focus into the dialog and makes the page behind it inert; 8 Tabs stay inside; Escape closes it and returns focus to the button that opened it. |
| Live regions announce async results | Pass | `index.html:230`, `:303`, `:375` | The run bar, the shock summary and the re-run summary are `aria-live="polite"`. |
| Reduced motion | Pass | `index.html:177` | `prefers-reduced-motion: reduce` removes animation, transition and smooth scrolling. |
| Forced colours | Pass | `index.html:178` | `forced-colors: active` remaps borders and backgrounds to system colours. |
| Visible focus | Pass | `index.html:183` | A 3 px amber outline at 9.68:1 on every focusable control, the scroll regions and the dialog. |
| Non-text content has a text alternative | Pass | `app.js:112`, `:218` | 30 elements with `role="img"` and an `aria-label` that states the number, such as "62.0 percent against the 50 percent line". |
| Readable without JavaScript | Pass | `wsgi.py:448` writes into `index.html:245` | A `noscript` block lists the run date, the argument counts, the Brier reading and all 25 probabilities as text. |
| No duplicate ids | Pass | rendered DOM | 0 duplicates. |

## What was already there, and what this pass adds

The three changes on the list were already in the page before this pass, so adding them again would have duplicated working markup:

- **Skip link.** `conviction/web/index.html:226`, hidden off-screen and revealed on focus by `:174`. Verified end to end with the keyboard, not just by reading the source.
- **Live region on the re-run result.** `conviction/web/index.html:375` (`#feed-summary`, `aria-live="polite"`), with the shock result at `:303` and the run bar at `:230`.
- **Text alternative for the forecast.** The forecast is a table, not a chart: `#fc`, named "Forecasts", 25 rows with a scoped header on every column, and each probability bar inside it carries `role="img"` with its value as the accessible name (`app.js:112`). There is no canvas or SVG on the page, so the table is the alternative, and it is the same data a sighted reader sees.

What this pass adds is the measurement and the checklist above, so the claim can be checked rather than trusted.

## Re-running the measurement

The two scripts are small enough to paste into the browser console on the live page. The contrast pass walks `body *`, keeps elements with their own text, composites background colours up the ancestor chain, and prints each distinct colour, size and weight pair with its ratio. The structural pass counts headings, controls, `th[scope]`, `[aria-live]`, `.scroll` and ids, and lists any control without a label or any table without a name.

One thing not covered here: the layout below 640 px reflows to one column and the wide tables scroll inside their labelled regions. That layout has been checked for contrast (colours do not change with width) but has not been through a full visual review.
