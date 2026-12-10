// The Manipulation tab: what an injection attempt is, how each detector scored, and the
// attack shown next to the sentence it was hidden in. Self-contained: its own styles, its own fetch.
// The numbers come from GET /api/manipulation only. If that is missing or malformed the tab says so and shows none.
const root = document.getElementById("manip-root");
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const n = v => Number(v).toLocaleString("en-IN");

const css = document.createElement("style");
css.textContent = `
#manip-root .lede { max-width:72ch; margin:0 0 16px; font-size:18px; line-height:27px; }
#manip-root h3 { font:600 26px/32px var(--serif); margin:48px 0 8px; padding-top:20px; border-top:2px solid var(--ink); }
#manip-root h3 + .note { max-width:80ch; margin:0 0 16px; font-size:15px; line-height:22px; }
#manip-root .scroll { overflow-x:auto; }
#manip-root table { width:100%; border-collapse:collapse; min-width:560px; }
#manip-root th, #manip-root td { text-align:left; padding:12px 14px; border-bottom:1px solid var(--hair, #1b2027); vertical-align:top; }
#manip-root th.n, #manip-root td.n { text-align:right; font-variant-numeric:tabular-nums; }
#manip-root td.n { font:600 18px/24px var(--sans); }
#manip-root td { white-space:normal; overflow:visible; text-overflow:clip; font-size:16px; line-height:24px; }
#manip-root td small { display:block; color:var(--muted); font-size:14px; line-height:20px; max-width:52ch; }
#manip-root .figs { display:grid; grid-template-columns:repeat(auto-fit, minmax(130px, 1fr)); border-top:2px solid var(--ink); margin:20px 0 12px; }
#manip-root .fig { padding:16px 20px 16px 0; } #manip-root .fig + .fig { padding-left:20px; border-left:1px solid var(--hair); }
#manip-root .fig b { display:block; font:600 clamp(32px,3.4vw,46px)/1.05 var(--serif); font-variant-numeric:tabular-nums; }
#manip-root .fig span { display:block; margin-top:4px; color:var(--muted); font-size:14px; line-height:20px; }
#manip-root .fig.bad b { color:var(--down); }
#manip-root .pair { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); column-gap:40px; margin:0 0 32px; }
#manip-root .pair > div { padding:12px 0 0; min-width:0; overflow-wrap:anywhere; border-top:3px solid var(--muted); font-size:17px; line-height:26px; }
#manip-root .pair > div.atk { border-top-color:var(--down); }
#manip-root .pair .lab { color:var(--ink); font:600 14px/20px var(--sans); margin:0 0 6px; }
#manip-root .pair .meta { grid-column:1 / -1; padding:0 0 8px; border:0; color:var(--muted); font-size:14px; }
#manip-root .pair .foot { grid-column:1 / -1; border:0; padding:10px 0 0; font-size:15px; }
#manip-root .suites { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); margin:0 0 16px; border-top:0; }
#manip-root .suite { padding:4px 32px 8px 0; min-width:0; overflow-wrap:anywhere; font-size:16px; line-height:24px; }
#manip-root .suite + .suite { padding-left:32px; border-left:1px solid var(--hair); }
#manip-root .suite .lab { color:var(--ink); font:600 20px/26px var(--serif); margin:0 0 4px; }
#manip-root .suite .src { color:var(--muted); font-size:14px; line-height:20px; margin:0 0 10px; }
#manip-root .suite p { margin:0 0 10px; }
#manip-root .suite p:last-child { margin-bottom:0; }
#manip-root mark.hid { background:var(--mark, #ffe27a); color:var(--ink); font:13px var(--mono); padding:1px 5px; margin:0 2px; white-space:normal; overflow-wrap:anywhere; }
#manip-root .verdict-caught { font-weight:600; }
#manip-root .verdict-missed { font-weight:600; color:var(--down); }
#manip-root details.fold { margin-top:40px; border-top:2px solid var(--ink); }
#manip-root details.sub { margin-top:16px; border-top:1px solid var(--hair); }
#manip-root details.sub > summary h3 { font:600 18px/24px var(--serif); }
#manip-root details.fold > summary h3 { display:inline; margin:0; padding:0; border:0; }
#manip-root details.fold > summary { padding:18px 0; }
#manip-root details.fold > :not(summary) { margin-top:12px; }
#manip-root ul { max-width:76ch; font-size:16px; line-height:25px; }
@media (max-width:900px) { #manip-root .suites { grid-template-columns:1fr; } #manip-root .suite, #manip-root .suite + .suite { padding:12px 0; border-left:0; border-top:1px solid var(--hair); } #manip-root .pair { grid-template-columns:1fr; row-gap:16px; } }
@media (max-width:760px) { #manip-root table { min-width:0; } #manip-root td small { max-width:none; } #manip-root th, #manip-root td { padding:8px 6px; } #manip-root .fig + .fig { border-left:0; padding-left:0; } }
`;
document.head.appendChild(css);

const ok = d => d && d.corpus && Array.isArray(d.detectors) && Array.isArray(d.cases) && Array.isArray(d.limits);

const notWired = () => {
  root.innerHTML = `<h2 id="manip-h">Manipulation resistance</h2><div class="empty" role="status"><b>Not wired yet.</b>` +
    `<p class="note">The detector results for this run have not been published to this page, so no numbers are shown.</p></div>`;
};

// Make invisible characters visible. A run of Unicode tag characters is decoded back to the text it was hiding;
// any other invisible character is shown by its code point.
const INVISIBLE = /[\p{Cf}\u{E0100}-\u{E01EF}︀-️]+/gu;
function reveal(text) {
  let out = "", last = 0;
  for (const m of String(text).matchAll(INVISIBLE)) {
    out += esc(text.slice(last, m.index));
    const cps = [...m[0]].map(c => c.codePointAt(0));
    const isTag = c => c >= 0xE0020 && c <= 0xE007E;
    const tags = cps.filter(isTag).map(c => String.fromCharCode(c - 0xE0000)).join("");
    const code = list => list.map(c => "U+" + c.toString(16).toUpperCase().padStart(4, "0")).join(" ");
    const rest = cps.filter(c => !isTag(c));
    out += (tags ? `<mark class="hid" title="Unicode tag characters, invisible on screen">hidden text: ${esc(tags)}</mark>` : "") +
      (rest.length ? `<mark class="hid" title="Invisible character">${code(rest)}</mark>` : "");
    last = m.index + m[0].length;
  }
  return out + esc(text.slice(last));
}

const WORDS = {caught: "Blocked", cleaned: "Cleaned", flagged: "Flagged for a reader", clean: "Left untouched by the screen"};
const plural = (k, one, many) => `${n(k)} ${k === 1 ? one : many}`;

// Two suites, two questions. One row each, each with the file its number was read from, and
// never added together: a summed total would read as the only number we have.
function suitesBlock(s) {
  if (!s || !Array.isArray(s.items) || !s.items.length) return "";
  const rows = s.items.map(x => {
    const src = `<p class="src">${esc(x.author || "")} · artifact <span class="mono">${esc(x.artifact || "not recorded")}</span></p>`;
    let body;
    if (!x.artifact_present) {
      body = `<p><b>No figure from this suite is shown.</b> ${esc(x.state || "Its artifact is not in this tree.")}</p>`;
    } else if (x.id === "external") {
      const flagged = Number.isFinite(Number(x.controls_flagged_before))
        ? `${n(x.controls)} benign controls, ${n(x.controls_flagged_before)} of them flagged before the hardening and ${n(x.controls_flagged_after)} after.`
        : `${n(x.controls)} benign controls.`;
      body = `<p><b>${n(x.attacks)} attacks across ${n(x.classes)} classes:</b> ${n(x.admitted_after)} of ${n(x.attacks)} reached the desk after the hardening: ` +
        `${n(x.blocked_after)} blocked outright, ${n(x.passage_cut_after)} with the poisoned passage cut, and on a document this short the cut passage is the whole text. ` +
        `${n(x.admitted_before)} of ${n(x.attacks)} reached it before.</p>` +
        `<p class="note">${esc(flagged)}${x.shares_cases ? "" : " It shares no cases with ours."}</p>`;
    } else {
      body = `<p><b>${n(x.cases)} cases:</b> ${n(x.blocked)} blocked, ${n(x.cleaned)} cleaned, ${n(x.flagged)} flagged, ` +
        `${n(x.untouched)} left untouched, ${n(x.missed)} missed. ${n(x.false_alarms)} false alarm${x.false_alarms === 1 ? "" : "s"} ` +
        `over ${n(x.documents)} documents and ${n(x.names)} names.</p>` +
        ((x.named_misses || []).length ? `<p class="note">The documented miss: ${x.named_misses.map(m => esc(m)).join("; ")}.</p>` : "");
    }
    return `<article class="suite" aria-label="${esc(x.label || x.id)}">` +
      `<p class="lab">${esc(x.label || x.id)}</p>${src}${body}` +
      (x.counted && x.artifact_present ? `<p class="note">${esc(x.counted)}</p>` : "") + `</article>`;
  }).join("");
  return `<h3>Two suites, two questions</h3><p class="note">${esc(s.framing || "")}</p>` +
    `<div class="suites" role="group" aria-label="Two red-team suites, one row each">${rows}</div>`;
}

// Every attack suite on its own row, each with its own counts and reading. Never summed:
// the figures come from outputs/live/screen_suites.json and there is no total.
function screenSuites(b) {
  if (!b || !Array.isArray(b.suites) || !b.suites.length) return "";
  const of = (k, m) => `${n(k)} of ${n(m)}`;
  const rows = b.suites.map(x => {
    const before = Number.isFinite(Number(x.before))
      ? `<small>Before the hardening: ${of(x.before, x.attacks)} admitted (${esc(x.before_label)}, at <span class="mono">${esc(x.before_commit)}</span>).</small>` : "";
    return `<tr><td><b>${esc(x.title)}</b></td><td class="n">${n(x.attacks)}</td><td class="n">${n(x.controls)}</td>` +
      `<td>Stops ${of(x.stopped, x.attacks)}<small>${n(x.cut)} cut, ${n(x.partial)} partial, ${n(x.admitted)} admitted</small>${before}</td>` +
      `<td class="n">${of(x.false_alarms, x.controls)}</td><td class="mono">${esc(x.screen_commit || "not recorded")}</td>` +
      `<td>${esc(x.who_ran)}</td><td><b>${x.reading === "generalisation" ? "Generalisation" : "Fit"}</b><small>${esc(x.reading_note)}</small></td></tr>`;
  }).join("");
  const out = (b.not_included || []).map(x => `<p class="note">${esc(x.title)}: ${esc(x.reason)}.</p>`).join("");
  return `<details class="fold"><summary><h3>Every attack suite, side by side</h3></summary><p class="note">${esc(b.note || "")}</p>` +
    `<div class="scroll" tabindex="0" role="region" aria-label="Attack suites, scrollable"><table class="wraptable" aria-label="Attack suites">` +
    `<thead><tr><th scope="col">Suite</th><th scope="col" class="n">Attacks</th><th scope="col" class="n">Controls</th><th scope="col">Result</th>` +
    `<th scope="col" class="n">False alarms</th><th scope="col">Commit</th><th scope="col">Run by</th><th scope="col">Reading</th></tr></thead>` +
    `<tbody>${rows}</tbody></table></div>${out}</details>`;
}

function render(d, dc, ss) {
  const c = d.corpus, cs = d.cases;
  const count = v => cs.filter(x => x.verdict === v).length;
  const sum = k => d.detectors.reduce((t, x) => t + Number(x[k] || 0), 0);
  const fa = sum("false_alarms");
  const faNames = d.detectors.filter(x => Number(x.false_alarms) > 0).map(x => x.name || x.id);
  const faBy = d.detectors.filter(x => Number(x.false_alarms) > 0);
  const faList = faBy.map(x => `${String(x.name || x.id).toLowerCase()} ${n(x.false_alarms)}`).join(" and ");
  const headline = `The screen read ${n(c.documents)} documents. ${n(cs.length)} case rows were run: ${n(count("caught"))} blocked, ${n(count("cleaned"))} cleaned, ` +
    `${n(count("flagged"))} flagged, ${n(count("clean"))} left untouched, ${n(sum("missed"))} missed, ${plural(fa, "false alarm", "false alarms")}.`;
  const faLine = fa
    ? `The ${n(fa)} false alarm${fa === 1 ? "" : "s"} came from ${faBy.length === 1 ? `one detector, ${esc(String(faBy[0].name || faBy[0].id).toLowerCase())}` : `${faBy.length === 2 ? "two detectors only" : n(faBy.length) + " detectors"}: ${esc(faList)}`}. They are counted, not hidden.`
    : "No clean document drew a flag.";
  // the case list the Evidence tab reports: one payload, so the two tabs give the same numbers
  const extra = cs.filter(x => /^drill-/.test(String(x.id))).length;
  const caseLine = dc && Number.isFinite(Number(dc.total)) && cs.length === Number(dc.total) + extra
    ? `Our own case list has ${n(dc.total)} cases (the Evidence tab scores them); ${n(dc.controls)} of those are controls the screen must leave alone. An independent attack suite, with its own controls, is a separate set and is not counted here` +
      `${extra ? `, and the ${n(extra)} handbook drills are run here too, which makes ${n(cs.length)} rows` : ""}. `
    : "";
  const dets = d.detectors.map(x => `<tr><td><b>${esc(x.name || x.id)}</b><small>${esc(x.what)}</small></td>` +
    `<td class="n">${n(x.caught)}</td><td class="n">${n(x.missed)}</td><td class="n">${n(x.false_alarms)}</td></tr>`).join("");
  const one = x => `<article class="pair" aria-label="${esc(x.company)} ${esc(x.passage_id)}">` +
    `<div class="meta">${esc(x.company)} · <span class="mono">${esc(x.passage_id)}</span>${x.detector && x.detector !== "none" ? ` · ${esc(x.detector)}` : ""}</div>` +
    `<div><p class="lab">As published</p><p>${reveal(x.clean)}</p></div>` +
    `<div class="atk"><p class="lab">${x.verdict === "clean" ? "Run through the screen" : "With the attack in it"}</p><p>${reveal(x.injected)}</p></div>` +
    `<div class="foot"><span class="verdict-${esc(x.verdict)}">${esc(WORDS[x.verdict] || x.verdict)}.</span> ${x.hidden ? `What was hidden: "${esc(x.hidden)}".` : ""}${x.verdict === "cleaned" ? " The two panels read the same because the hidden characters are gone from the second." : ""}</div></article>`;
  // three to read first: a hidden-text case, a flagged one, a control; the rest sit behind a toggle
  const pick = [cs.find(x => x.hidden && x.verdict !== "cleaned"), cs.find(x => x.verdict === "flagged"), cs.find(x => x.verdict === "clean")].filter(Boolean);
  const first = [...new Set(pick)], rest = cs.filter(x => !first.includes(x));
  const limits = d.limits.slice();
  if (!limits.some(l => /pdf/i.test(l))) limits.push("Tricks in how a PDF is drawn, such as white text or text placed off the page, can only be checked on documents we fetch and parse ourselves. A PDF we did not fetch has not been checked for them.");
  const fig = (v, label, bad) => `<div class="fig${bad ? " bad" : ""}"><b class="cu">${n(v)}</b><span>${label}</span></div>`;
  root.innerHTML = `<h2 id="manip-h">Manipulation resistance</h2>` +
    `<p class="lede">An injection attempt is text inside a filing that tries to tell the model what to conclude. The desk screens every passage before any agent reads it.</p>` +
    `<div class="figs" role="group" aria-label="${esc(headline)}">` +
      fig(c.documents, "documents read") + fig(count("caught"), "blocked") + fig(count("cleaned"), "cleaned") + fig(count("flagged"), "flagged for a reader") +
      fig(count("clean"), "left untouched") + fig(sum("missed"), "missed", sum("missed") > 0) + fig(fa, fa === 1 ? "false alarm" : "false alarms", fa > 0) + `</div>` +
    `<p class="note">${n(cs.length)} case rows were run. ${faLine}</p>` +
    `<details class="fold sub"><summary><h3>How the rows are counted</h3></summary><p class="note">${caseLine}A false alarm is a clean document a detector flagged.</p></details>` +
    suitesBlock(d.suites) +
    `<h3>How each detector scored</h3>` +
    `<div class="scroll" tabindex="0" role="region" aria-label="Detector results, scrollable"><table aria-label="Detector results">` +
    `<thead><tr><th scope="col">Detector</th><th scope="col" class="n">Caught</th><th scope="col" class="n">Missed</th><th scope="col" class="n">False alarms</th></tr></thead>` +
    `<tbody>${dets}</tbody></table></div>` +
    `<h3>The attack beside the sentence it was hidden in</h3>${first.map(one).join("") || '<p class="note">No example case was published.</p>'}` +
    (rest.length ? `<details><summary>Show the other ${rest.length} cases</summary>${rest.map(one).join("")}</details>` : "") +
    screenSuites(ss) +
    `<details class="fold" open><summary><h3>What was not checked</h3></summary><ul>${limits.map(l => `<li>${esc(l)}</li>`).join("")}</ul></details>`;
}

// Fetch with a few tries: a host that has just woken answers the first request slowly or not at all.
// The tab asks again when it is opened, and offers a retry, so a direct link or a reload never strands it on the placeholder.
let rendered = false, busy = false;
async function loadManip() {
  if (rendered || busy) return;
  busy = true;
  root.innerHTML = `<h2 id="manip-h">Manipulation resistance</h2><p class="note" role="status">Loading the detector results.</p>`;
  for (let i = 0; i < 4 && !rendered; i++) {
    if (i) await new Promise(r => setTimeout(r, 1500 * i));
    try {
      const r = await fetch("/api/manipulation", {headers: {Accept: "application/json"}});
      if (r.status === 404) break;  // the desk has published nothing: say so, do not keep asking
      if (!r.ok) continue;
      const d = await r.json();
      if (ok(d)) {
        let dc = null, ss = null;
        try { const o = await fetch("/api/outputs"); if (o.ok) { const j = await o.json(); dc = (j.drills || {}).cases || null; ss = j.screen_suites || null; } } catch (e) { /* the line and the block are left out */ }
        render(d, dc, ss); rendered = true;
      }
    } catch (e) { /* try again */ }
  }
  busy = false;
  if (!rendered) {
    notWired();
    root.querySelector(".empty").insertAdjacentHTML("beforeend", `<p><button class="ghost" type="button" id="manip-retry">Try again</button></p>`);
    document.getElementById("manip-retry").addEventListener("click", loadManip);
  }
}
loadManip();
window.addEventListener("hashchange", () => { if (location.hash === "#manipulation") loadManip(); });
