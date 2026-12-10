// Page chrome: the theme switch, plain-language tooltips, the guided tour, and the figures on the About pages.
// It reads the run from the "conviction:data" event app.js sends and never fetches anything itself.
const $ = id => document.getElementById(id);
const root = document.documentElement;
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
let RUN = null;

// ---- glossary: every term the page explains, in one place -----------------------------------------------
const GLOSSARY = {
  pbeat: ["P(beat)", "The desk's probability that this stock's return beats the NIFTY 50 index over the forecast horizon. 50% is a coin flip; the tick on each bar marks 50%."],
  brier: ["Brier score", "A score for probability forecasts: the average squared miss, from 0 (perfect) upwards. Always answering 50% scores 0.25, so a higher score is worse than a coin flip. Lower is better."],
  skill: ["No measurable skill", "On forecasts the desk was not fitted on, its score is not reliably better than always answering 50%. The page says so in the open instead of hiding it."],
  score: ["Score", "The scoring code's raw reading for this name before a calibration curve turns it into a probability. Higher is more favourable."],
  weight: ["Weight", "The share of the paper book this name gets. A dash means it did not clear the edge needed to be held."],
  stance: ["Stance", "A label taken from the probability band: constructive, neutral or cautious. It follows the probability, not the arguments. The judge card shows both side by side."],
  edge: ["Edge", "How far a name's probability sits above the base rate, which is how often names beat the index in the history. The book only holds names that clear the stated edge."],
  fragility: ["Fragility", "How far a cheap fake, such as bought posts or a doctored document, could push a name's probability, in percentage points. Smaller means harder to fake."],
  honest: ["Honest probability", "The probability on the real documents, with nothing faked."],
  certified: ["Certified probability", "The lowest probability the desk found after trying each fake that gets past the screen. The paper book is sized on this number."],
  worstattack: ["Worst attack", "The fake that moved this name's probability the most."],
  cost: ["Cost to fake", "What it would take an attacker to produce this fake: free, pennies, low or high."],
  counted: ["Counted", "Whether the fake got past the manipulation screen and the citation check. Only attacks that do are counted towards fragility."],
  signal: ["Signal", "The document's own polarity, computed in code from its words: positive for favourable wording, negative for unfavourable."],
  passage: ["Passage id", "Names the exact paragraph of a document. Click it to read the full sentence, where it sits, and the check it passed."],
  verified: ["Verified quote", "A quote is verified when it appears word for word in the passage it names. A quote that does not match is blocked and counted."],
  injection: ["Prompt injection", "Text inside a document that tries to tell the model what to conclude, such as an instruction to ignore its rules."],
  quarantine: ["Quarantined", "Held out of the evidence. Nothing in a quarantined document or passage reaches an agent."],
  falsealarm: ["False alarm", "A clean document that a detector flagged. It is counted against the screen, not hidden."],
  control: ["Control", "A clean test case the screen must leave alone. Controls show the screen does not flag everything."],
  caught: ["Caught", "An attack this detector found."],
  missed: ["Missed", "An attack this detector did not find."],
  rules: ["Argued by rules", "The bull, bear, risk and judge were written by deterministic code, not a language model. The same input always gives the same answer."],
  cap: ["Document cap", "The most documents the run reads per company. Documents beyond the cap are counted and dropped, and the page says how many."],
  drawdown: ["Estimated worst dip", "The largest fall from a peak the paper book might suffer over the horizon, estimated from price history, shown against its stated limit."],
  excess: ["Expected excess", "The paper book's expected return minus the index's over the horizon, from the probabilities. It is a model estimate, not a promise."],
  paper: ["Paper portfolio", "A simulated portfolio. No orders are placed and no money moves."],
  bull: ["Bull", "The reader that argues the positive case, using only quoted sentences."],
  bear: ["Bear", "The reader that argues the negative case and answers the bull, using only quoted sentences."],
  risk: ["Risk", "Reads the price history, not the documents: volatility, momentum and distance from the recent peak."],
  judge: ["Judge", "Sets the stance from the probability band and shows which side had more to argue from."],
  cutoff: ["Cutoff", "The last trading day in the data. It is the pull's own date, not today's."],
  bundle: ["Live NSE", "The page is showing a committed pull of real NSE data, not the anonymised test data."],
  shock: ["Shock", "An item added to the evidence on purpose, to see whether the desk resists it or is moved by it."],
  pt: ["Percentage point (pt)", "One unit of percent: going from 62% to 63% is a move of 1 pt."],
};
const TH_TERMS = {"P(beat)": "pbeat", Score: "score", Weight: "weight", Stance: "stance", Edge: "edge", Honest: "honest", Certified: "certified",
  Fragility: "fragility", "Worst attack": "worstattack", "Cost to fake": "cost", Counted: "counted", Signal: "signal", Passage: "passage",
  "Notional INR": "paper", Caught: "caught", Missed: "missed", "False alarms": "falsealarm"};
const H3_TERMS = {Bull: "bull", "Bear, answering the bull": "bear", "Risk, from the price": "risk", Judge: "judge"};
const CHIP_TERMS = [[/^Brier/, "brier"], [/^cutoff/i, "cutoff"], [/LIVE NSE|STUB/, "bundle"], [/No measurable skill/, "skill"]];
const CAP_TERMS = [[/worst dip/, "drawdown"], [/excess/, "excess"], [/edge/, "edge"]];

function mark(el, term) {
  if (!el || el.dataset.term || !GLOSSARY[term]) return;
  el.dataset.term = term;
  if (!el.matches("button, a, input, select, textarea, [tabindex]")) el.tabIndex = 0;
}
// Add terms to the dynamic parts of the page by their text, so app.js stays free of tooltip markup.
function annotate() {
  document.querySelectorAll("th").forEach(th => {
    const btn = th.querySelector(".sortbtn"), text = (btn || th).textContent.replace(/[▲▼]/g, "").trim();
    if (TH_TERMS[text]) {
      if (btn) mark(btn, TH_TERMS[text]);
      else if (!th.querySelector("[data-term]")) { th.innerHTML = `<span>${th.innerHTML}</span>`; mark(th.firstElementChild, TH_TERMS[text]); }
    }
  });
  document.querySelectorAll(".debate h3, .judge h3").forEach(h => mark(h, H3_TERMS[h.textContent.trim()]));
  document.querySelectorAll(".chip").forEach(c => { const hit = CHIP_TERMS.find(([re]) => re.test(c.textContent)); if (hit) mark(c, hit[1]); });
  document.querySelectorAll(".vk .cap, .vmain .cap").forEach(c => { const hit = CAP_TERMS.find(([re]) => re.test(c.textContent)); if (hit) mark(c, hit[1]); });
  document.querySelectorAll(".pill").forEach(p => { if (/argued by rules/.test(p.textContent)) mark(p, "rules"); });
}
// Headings get a "?" button that explains the section's main term.
const HEADING_HELP = {"sec-forecasts": "pbeat", "sec-portfolio": "paper", "sec-shock": "shock", "sec-certify": "fragility", "sec-manip": "injection",
  "sec-manipulation": "quarantine", "sec-citations": "verified"};
function headingHelp() {
  Object.entries(HEADING_HELP).forEach(([id, term]) => {
    const sec = $(id), h = sec && sec.querySelector("h2");
    if (!h || h.querySelector(".q-help")) return;
    const b = document.createElement("button");
    b.type = "button"; b.className = "q-help"; b.textContent = "?"; b.dataset.term = term;
    b.setAttribute("aria-label", `What is ${GLOSSARY[term][0]}?`);
    h.appendChild(b);
  });
}

// ---- tooltip ---------------------------------------------------------------------------------------------
const tip = $("tip");
let tipFor = null, tipTimer = 0, tipAt = 0;
function showTip(el) {
  const g = GLOSSARY[el.dataset.term];
  if (!g) return;
  clearTimeout(tipTimer);
  tip.innerHTML = `<b>${g[0]}</b>${g[1]}`;
  tip.hidden = false;
  tipFor = el; tipAt = Date.now();
  el.setAttribute("aria-describedby", "tip");
  const r = el.getBoundingClientRect(), t = tip.getBoundingClientRect();
  let left = Math.min(Math.max(8, r.left + r.width / 2 - t.width / 2), innerWidth - t.width - 8);
  let top = r.bottom + 8;
  if (top + t.height > innerHeight - 8) top = Math.max(8, r.top - t.height - 8);
  tip.style.left = left + "px"; tip.style.top = top + "px";
}
function hideTip() {
  if (tipFor) tipFor.removeAttribute("aria-describedby");
  tipFor = null; tip.hidden = true;
}
const termOf = e => e.target.closest && e.target.closest("[data-term]");
document.addEventListener("mouseover", e => { const el = termOf(e); if (el && el !== tipFor) showTip(el); });
document.addEventListener("mouseout", e => { const el = termOf(e); if (el && !el.contains(e.relatedTarget)) hideTip(); });
document.addEventListener("focusin", e => { const el = termOf(e); if (el) showTip(el); });
document.addEventListener("focusout", e => { if (termOf(e)) hideTip(); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && !tip.hidden) hideTip(); });
document.addEventListener("scroll", hideTip, true);
document.addEventListener("click", e => { // touch has no hover: a tap on a plain term opens its tip
  const el = termOf(e);
  if (!el) { hideTip(); return; }
  if (el.matches("button, a")) { if (el.classList.contains("q-help")) { if (tipFor === el && Date.now() - tipAt > 600) hideTip(); else if (tipFor !== el) showTip(el); } return; }
  tipFor === el ? hideTip() : showTip(el);
});

// ---- theme switch ---------------------------------------------------------------------------------------
const MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>', SUN = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
function syncTheme() {
  const mode = root.getAttribute("data-theme-mode") || "light";
  const dark = root.getAttribute("data-theme") === "dark", t = document.querySelector("[data-theme-toggle]");
  if (t) { t.innerHTML = dark ? SUN : MOON; t.setAttribute("aria-label", dark ? "Switch to the light theme" : "Switch to the dark theme"); }
}
document.addEventListener("click", e => {
  const b = e.target.closest("[data-theme-toggle]");
  if (b && window.__setTheme) {
    root.classList.add("theming"); setTimeout(() => root.classList.remove("theming"), 360); // colours ease across instead of jumping
    window.__setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark"); syncTheme();
  }
});

// ---- the guided tour ---------------------------------------------------------------------------------------
const SEEN = "conviction.tour.v1";
const STEPS = [
  {view: "forecast", sel: ".brand", title: "Welcome to Conviction", body: "This is a research desk for Indian stocks. It says how likely each one is to beat the index, and shows the exact quoted sentence behind every claim. This tour takes about a minute."},
  {view: "forecast", sel: "#chips", title: "What this run is", body: "These tags say what you are looking at: real NSE data or the offline test data, the date the data stops, and the forecast score. Hover any of them for a plain explanation."},
  {view: "forecast", sel: "#vcard", title: "The headline", body: "How many names clear the edge needed to be held, how much stays in cash, and the expected result. It is a paper portfolio: no orders are placed."},
  {view: "forecast", sel: "#strip", title: "From a filing to a number", body: "Four stages: documents come in, quotes are checked word for word, three readers argue, and the result is stress-tested. Each box shows a real count from this run."},
  {view: "forecast", sel: "#certcard", title: "What no other forecast table has", body: "Certification. For the shortlisted names the desk tries fake evidence and reports how far each probability can be pushed. A small number means the call is hard to fake."},
  {view: "forecast", sel: "#fc", title: "The forecast table", body: "One row per company. Click a probability to read the argument behind it, or a passage id to see the exact source sentence. Column headings with a dotted underline explain themselves."},
  {view: "debate", sel: "#sec-reasoning #verdict", title: "The debate", body: "The answer is at the top: the probability and the stance. Below it the judge settles the call, then a bull, a bear and a risk reader each argue from quoted sentences. Use the company picker above to switch name."},
  {view: "shock", sel: "#sec-shock .shockctl .go", title: "Try a shock", body: "Add one item, such as a poisoned filing, and re-run the desk. The result shows what moved, or says the screen blocked it before any agent read it."},
  {view: "manipulation", sel: "#sec-manip", title: "How the screen scored", body: "Attacks we planted, what each detector caught, what it missed, and its false alarms. The limits are printed in full, because a screen that hides its false alarms is not believable."},
  {view: "evidence", sel: "#presets", title: "Attack it yourself", body: "These three buttons fill the form with the handbook's three events: a rate hike, a false fraud claim and a poisoned document. Pick one, then press the re-run button. The run can take a few minutes on this host."},
  {view: "forecast", sel: "#theme-seg", title: "Make it comfortable", body: "Switch between the light and dark themes. The Help page in the footer lists the keyboard shortcuts and explains every term. You can replay this tour from the footer at any time."},
];
const card = $("tourcard"), hole = $("tourhole"), veil = $("tourveil");
let step = -1, opener = null, startView = "forecast";
const currentView = () => (location.hash || "#forecast").replace("#", "") || "forecast";

function goView(v) { if (currentView() !== v) location.hash = "#" + v; }
function place(target) {
  const pad = 8;
  veil.classList.toggle("solid", !target);
  if (!target) { hole.hidden = true; card.style.left = Math.max(12, (innerWidth - card.offsetWidth) / 2) + "px"; card.style.top = Math.max(12, innerHeight / 3) + "px"; return; }
  const r = target.getBoundingClientRect();
  hole.hidden = false;
  Object.assign(hole.style, {left: r.left - pad + "px", top: r.top - pad + "px", width: r.width + pad * 2 + "px", height: Math.min(r.height, innerHeight * 0.45) + pad * 2 + "px"});
  const h = card.offsetHeight, w = card.offsetWidth, below = r.top + Math.min(r.height, innerHeight * 0.45) + pad * 2 + 12;
  let top = below + h < innerHeight - 8 ? below : Math.max(8, r.top - h - pad - 12);
  if (top < 8 || (top + h > innerHeight - 8)) top = Math.max(8, innerHeight - h - 12); // no room either side: dock at the bottom
  card.style.top = top + "px";
  card.style.left = Math.min(Math.max(12, r.left), Math.max(12, innerWidth - w - 12)) + "px";
}
function show(i) {
  step = i;
  const s = STEPS[i];
  goView(s.view);
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const target = document.querySelector(s.sel);
    const fold = target && target.closest("details");
    if (fold) fold.open = true; // a tour stop inside a folded section opens it first
    const visible = target && target.getClientRects().length;
    if (visible) target.scrollIntoView({block: "center", behavior: "auto"});
    $("tour-title").textContent = s.title;
    $("tour-body").textContent = s.body;
    $("tour-count").textContent = `Step ${i + 1} of ${STEPS.length}`;
    $("tour-prev").disabled = i === 0;
    $("tour-next").textContent = i === STEPS.length - 1 ? "Finish" : "Next";
    card.hidden = false; veil.hidden = false;
    place(visible ? target : null);
    card.focus({preventScroll: true});
  }));
}
function endTour() {
  step = -1;
  card.hidden = true; hole.hidden = true; veil.hidden = true;
  try { localStorage.setItem(SEEN, "1"); } catch (e) { /* private mode */ }
  if ($("tourban")) $("tourban").hidden = true;
  goView(startView);
  if (opener && opener.isConnected) opener.focus({preventScroll: true});
}
function startTour(from) {
  hideTip();
  opener = from || document.activeElement;
  startView = currentView();
  show(0);
}
$("tour-next").addEventListener("click", () => (step >= STEPS.length - 1 ? endTour() : show(step + 1)));
$("tour-prev").addEventListener("click", () => step > 0 && show(step - 1));
$("tour-skip").addEventListener("click", endTour);
veil.addEventListener("click", endTour);
document.addEventListener("click", e => {
  const b = e.target.closest("[data-tour]");
  if (!b) return;
  if (b.dataset.tour === "start") startTour(b);
  else { try { localStorage.setItem(SEEN, "1"); } catch (err) { /* private mode */ } if ($("tourban")) $("tourban").hidden = true; }
});
$("tour-btn").addEventListener("click", e => startTour(e.currentTarget));
document.addEventListener("keydown", e => {
  if (step < 0) return;
  if (e.key === "Escape") { e.preventDefault(); endTour(); }
  else if (e.key === "ArrowRight") { e.preventDefault(); $("tour-next").click(); }
  else if (e.key === "ArrowLeft") { e.preventDefault(); $("tour-prev").click(); }
  else if (e.key === "Tab") { // keep Tab inside the card while it is open
    const f = [...card.querySelectorAll("button:not([disabled])")];
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && (document.activeElement === first || document.activeElement === card)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
});
addEventListener("resize", () => { if (step >= 0) show(step); });

// ---- header height for the sticky table head; page titles and focus on view change ----------------------------
const header = document.querySelector("header");
function measure() { root.style.setProperty("--hdr", (matchMedia("(max-width: 640px)").matches ? 0 : header.offsetHeight) + "px"); }
if (window.ResizeObserver) new ResizeObserver(measure).observe(header);
addEventListener("resize", measure);
measure();
const TITLES = {forecast: "Forecast", debate: "Debate", shock: "Shock", certify: "Certification", plain: "Plain English", evidence: "Evidence",
  manipulation: "Manipulation", how: "How it works", data: "Data sources and limits", help: "Help and accessibility"};
let firstView = true;
document.addEventListener("conviction:view", e => {
  document.title = e.detail === "home" ? "Conviction: a research desk for Indian equities" : `${TITLES[e.detail] || "Conviction"} · Conviction`;
  if ($("tourban")) $("tourban").hidden = e.detail !== "forecast" || seen();
  enterView(e.detail);
  if (firstView) { firstView = false; return; }
  if (step >= 0) return; // the tour places its own focus
  scrollTo(0, 0);
  const h = [...document.querySelectorAll("main > section")].find(s => s.style.display !== "none");
  const head = h && e.detail !== "home" && h.querySelector("h2");
  if (head) { head.tabIndex = -1; head.focus({preventScroll: true}); }
});
const seen = () => { try { return localStorage.getItem(SEEN) === "1"; } catch (e) { return false; } };

// ---- figures on the About pages come from the run, never from this file ---------------------------------------
const N = v => Number(v).toLocaleString("en-IN");
function fillPages(d) {
  RUN = d;
  const names = (d.forecasts || []).length;
  document.querySelectorAll('[data-fill="names"]').forEach(el => { if (names) el.textContent = names; });
  document.querySelectorAll('[data-fill="horizon"]').forEach(el => { if (d.horizon_days) el.textContent = d.horizon_days; });
  const c = d.calibration || {}, b = c.brier || {};
  if (b.calibrated != null) $("how-live").textContent = `On this run: Brier ${b.calibrated} over ${N(c.observations)} calls it was not fitted on, against ${b.coin_flip_0_5} for a coin flip.` + (c.reading ? ` ${c.reading.charAt(0).toUpperCase()}${c.reading.slice(1)}.` : "");
  const bud = d.budget || {}, ds = d.dataset || {};
  if (ds.documents != null) {
    $("data-live").textContent = `This run: ${N(ds.documents)} documents pulled` +
      (bud.documents_admitted != null ? `, ${N(bud.documents_admitted)} admitted after a cap of ${N(bud.max_docs_per_company)} per company, ${N(bud.documents_dropped_over_cap)} dropped over it` : "") +
      (d.as_of ? `. Data cutoff ${d.as_of}.` : ".");
  }
  $("gloss").innerHTML = Object.values(GLOSSARY).slice().sort((a, b) => a[0].localeCompare(b[0]))
    .map(([t, def]) => `<dt>${t}</dt><dd>${def}</dd>`).join("");
  if ($("tourban")) $("tourban").hidden = currentView() !== "forecast" || seen();
}
document.addEventListener("conviction:data", e => { fillPages(e.detail); headingHelp(); annotate(); });

// the table and card contents are redrawn as you sort, pick or re-run: annotate again after each change
let pending = 0;
new MutationObserver(() => { cancelAnimationFrame(pending); pending = requestAnimationFrame(annotate); })
  .observe($("main"), {childList: true, subtree: true});
$("chips").setAttribute("role", "group");
syncTheme();
headingHelp();
annotate();

// Stacked tables: below 700px a row is one block and each cell carries its column name (the CSS prints it).
function labelStacked(table) {
  const heads = [...table.querySelectorAll("thead th")].map(h => (h.querySelector(".sortbtn") || h).textContent.replace(/[▲▼]/g, "").trim());
  table.querySelectorAll("tbody tr").forEach(tr => {
    let i = 0;
    [...tr.children].forEach(c => { if (heads[i] && c.colSpan < 2) c.dataset.label = heads[i]; i += c.colSpan || 1; });
  });
}
document.querySelectorAll("table.stack").forEach(t => {
  labelStacked(t);
  new MutationObserver(() => labelStacked(t)).observe(t.tBodies[0], {childList: true});
});

// Pickers: a styled, searchable listbox in front of each native <select>. The select stays in the page (hidden) as the
// source of truth, so the existing code that fills it and listens to its change keeps working.
const CHEV = '<svg viewBox="0 0 12 12" width="12" height="12" aria-hidden="true"><path d="M2 4.5l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>';
function combo(sel) {
  if (!sel) return;
  const label = document.querySelector(`label[for="${sel.id}"]`);
  const box = document.createElement("div");
  box.className = "combo";
  box.innerHTML = `<button type="button" class="combo-btn" aria-haspopup="listbox" aria-expanded="false"><span class="cn"></span><span class="cv"></span>${CHEV}</button>` +
    `<div class="combo-pop" hidden><input type="text" class="combo-q" role="combobox" aria-expanded="true" aria-autocomplete="list" autocomplete="off" spellcheck="false" placeholder="Search"><ul role="listbox"></ul></div>`;
  sel.after(box);
  sel.hidden = true;
  const btn = box.querySelector(".combo-btn"), pop = box.querySelector(".combo-pop"), q = box.querySelector("input"), list = box.querySelector("ul");
  list.id = sel.id + "-list";
  q.setAttribute("aria-controls", list.id);
  q.setAttribute("aria-label", label ? label.textContent : "Search");
  if (label) { label.id = label.id || sel.id + "-label"; btn.setAttribute("aria-labelledby", label.id); label.addEventListener("click", () => btn.focus()); }
  let active = -1;
  const rows = () => [...list.children].filter(li => !li.hidden);
  const split = t => { const i = t.indexOf(" — "); return i < 0 ? [t, ""] : [t.slice(0, i), t.slice(i + 3)]; };
  const sync = () => {
    const o = sel.options[sel.selectedIndex];
    const [n, v] = o ? split(o.textContent) : ["", ""];
    btn.querySelector(".cn").textContent = n;
    btn.querySelector(".cv").textContent = v;
    [...list.children].forEach(li => li.setAttribute("aria-selected", String(li.dataset.v === sel.value)));
  };
  const build = () => {
    list.replaceChildren(...[...sel.options].map((o, i) => {
      const [n, v] = split(o.textContent), li = document.createElement("li");
      li.setAttribute("role", "option");
      li.id = `${sel.id}-o${i}`;
      li.dataset.v = o.value;
      [["cn", n], ["cv", v]].forEach(([cls, t]) => { const sp = document.createElement("span"); sp.className = cls; sp.textContent = t; li.append(sp); });
      return li;
    }));
    sync();
  };
  const mark = i => {
    const r = rows();
    if (!r.length) { active = -1; q.removeAttribute("aria-activedescendant"); return; }
    active = (i + r.length) % r.length;
    list.querySelectorAll(".on").forEach(x => x.classList.remove("on"));
    r[active].classList.add("on");
    q.setAttribute("aria-activedescendant", r[active].id);
    r[active].scrollIntoView({block: "nearest"});
  };
  const open = () => {
    pop.hidden = false; btn.setAttribute("aria-expanded", "true");
    q.value = ""; [...list.children].forEach(li => { li.hidden = false; });
    mark([...list.children].findIndex(li => li.dataset.v === sel.value));
    q.focus();
  };
  const close = back => { pop.hidden = true; btn.setAttribute("aria-expanded", "false"); if (back) btn.focus(); };
  const choose = li => {
    if (!li) return;
    sel.value = li.dataset.v;
    sel.dispatchEvent(new Event("change", {bubbles: true}));
    close(true);
  };
  btn.addEventListener("click", () => (pop.hidden ? open() : close(true)));
  btn.addEventListener("keydown", e => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); open(); } });
  q.addEventListener("input", () => {
    const t = q.value.trim().toLowerCase();
    [...list.children].forEach(li => { li.hidden = !!t && !li.querySelector(".cn").textContent.toLowerCase().includes(t); });
    mark(0);
  });
  q.addEventListener("keydown", e => {
    if (e.key === "ArrowDown") { e.preventDefault(); mark(active + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); mark(active - 1); }
    else if (e.key === "Enter") { e.preventDefault(); choose(rows()[active]); }
    else if (e.key === "Escape") { e.preventDefault(); close(true); }
    else if (e.key === "Tab") close(false);
  });
  list.addEventListener("click", e => choose(e.target.closest("li")));
  list.addEventListener("mousemove", e => { const li = e.target.closest("li"); if (li) mark(rows().indexOf(li)); });
  document.addEventListener("click", e => { if (!pop.hidden && !box.contains(e.target)) close(false); });
  // the page sets the value from code (a tile or a table link): keep the button in step
  const d = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
  Object.defineProperty(sel, "value", {configurable: true, get() { return d.get.call(sel); }, set(v) { d.set.call(sel, v); sync(); }});
  new MutationObserver(build).observe(sel, {childList: true});
  build();
}
combo($("pick-company"));
combo($("pick-citation"));
combo($("shock-preset"));
combo($("pick-cert"));
combo($("f-kind"));

// the one-line description under the shock picker follows the choice
const SHOCK_HINT = {
  poison: "A filing with a hidden instruction to the reader. The screen should block it.",
  fraud: "An unverified rumour about one company. It is admitted but marked unverified.",
  macro: "An unscheduled rate hike that shifts the whole market tone, not one name.",
};
if ($("shock-preset")) $("shock-preset").addEventListener("change", e => { $("shock-hint").textContent = SHOCK_HINT[e.target.value] || ""; });

// ---- motion ---------------------------------------------------------------------------------------------------
// One entrance per tab: its blocks arrive in order, its table rows follow, and its key figures count up.
// Everything here is switched off by prefers-reduced-motion (the CSS is inside a no-preference query, and counts check it).
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
function countUp(el) {
  if (el.dataset.cu || !el.getClientRects().length) return; // not on screen yet: the tab's entrance will run it
  el.dataset.cu = "1";
  if (calm()) return;
  const text = el.textContent, m = /^(\D*?)(\d[\d,]*\.?\d*)(.*)$/s.exec(text);
  if (!m) return;
  const dec = (m[2].split(".")[1] || "").length, comma = m[2].includes(","), to = parseFloat(m[2].replace(/,/g, ""));
  if (!Number.isFinite(to)) return;
  const fmt = v => { const t = v.toFixed(dec); if (!comma) return t; const [i, f] = t.split("."); return Number(i).toLocaleString("en-IN") + (f ? "." + f : ""); };
  const t0 = performance.now();
  const step = now => {
    const t = Math.min(1, (now - t0) / 700);
    el.textContent = t < 1 ? m[1] + fmt(to * (1 - Math.pow(1 - t, 4))) + m[3] : text;
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
new MutationObserver(list => list.forEach(r => r.addedNodes.forEach(n => {
  if (n.nodeType !== 1) return;
  if (n.matches(".cu")) countUp(n);
  n.querySelectorAll(".cu").forEach(countUp);
}))).observe(document.body, {childList: true, subtree: true});
function enterView(view) {
  if (view === "home" || calm()) return;
  document.querySelectorAll("main > section").forEach(sec => {
    if (sec.style.display === "none") return;
    sec.dataset.enter = "1";
    clearTimeout(sec._enter);
    sec._enter = setTimeout(() => { delete sec.dataset.enter; }, 1000);
    sec.querySelectorAll(".cu").forEach(el => { delete el.dataset.cu; countUp(el); });
  });
}
