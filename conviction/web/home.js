// The homepage: six criteria, each number read from the same run the tab behind it reads.
// Nothing here is typed in. A figure the run does not carry prints "see the tab" and links to it.
const $ = id => document.getElementById(id);
const n0 = v => Number(v).toLocaleString("en-IN");
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
// The count runs once per page load. Moving between tabs and back never repeats it.
let counted = false;
const HOLD_MS = 600; // the skeleton stays long enough to be read as a skeleton, even when the run arrives at once
const num = v => typeof v === "number" && isFinite(v);

// each reader returns {to, fmt, unit} or null when the run does not carry the figure
const READERS = {
  forecast(d) {
    const b = (d.calibration || {}).brier || {};
    if (!num(b.calibrated) || !num(b.coin_flip_0_5)) return null;
    const none = /no measurable skill/.test((d.calibration || {}).reading || "");
    return {to: b.calibrated, fmt: v => v.toFixed(4),
            unit: `Brier score, against ${b.coin_flip_0_5.toFixed(4)} for a coin flip.${none ? " No measurable skill." : ""}`};
  },
  citations(d) {
    const c = (d.citations || {}).counts || {};
    if (!num(c.verified)) return null;
    return {to: c.verified, fmt: v => n0(Math.round(v)),
            unit: `claims cited and verified, ${n0(c.blocked || 0)} blocked.`};
  },
  manipulation(d) {
    const dr = (d.drills || {}).drills || {};
    if (!num(dr.passed) || !num(dr.total)) return null;
    const by = ((d.drills || {}).cases || {}).by_attack || {};
    const classes = Object.keys(by).filter(k => k !== "control").length;
    return {to: dr.passed, fmt: v => `${Math.round(v)} of ${n0(dr.total)}`,
            unit: `handbook drills passed${classes ? `, across ${classes} attack classes run` : ""}.`};
  },
  risk(d) {
    const p = d.portfolio || {};
    if (!num(p.estimated_max_drawdown_horizon)) return null;
    const cash = num(p.cash_weight) ? `, ${(p.cash_weight * 100).toFixed(0)}% of the book in cash` : "";
    return {to: p.estimated_max_drawdown_horizon * 100, fmt: v => `−${v.toFixed(1)}%`,
            unit: `estimated worst dip${cash}.`};
  },
  ux() {
    const tabs = document.querySelectorAll('#tabs a:not([data-view="home"])').length;
    if (!tabs) return null;
    return {to: tabs, fmt: v => String(Math.round(v)), unit: "tabs, one of them a plain-English version."};
  },
  engineering() { return null; }, // the run carries no test or dependency count, so the page does not claim one
};

function paint(li, got, animate) {
  const cv = li.querySelector(".cv");
  li.classList.remove("loading"); // the shimmer stops the moment content lands
  if (!got) { cv.innerHTML = '<span class="cn miss">see the tab</span>'; return; }
  const final = got.fmt(got.to);
  cv.innerHTML = `<span class="cn"><span aria-hidden="true" class="cnt">${animate ? got.fmt(0) : final}</span><span class="sr">${final}</span></span>` +
    `<span class="cu">${got.unit}</span>`;
  if (!animate) return;
  const el = cv.querySelector(".cnt"), t0 = performance.now(), ms = 420;
  const step = now => {
    const t = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - t, 4); // fast start, long settle
    el.textContent = got.fmt(got.to * e);
    if (t < 1) requestAnimationFrame(step); else el.textContent = final;
  };
  requestAnimationFrame(step);
}

function fill(d) {
  const home = $("sec-home");
  if (!home) return;
  // count up only on the first paint of a session, and only if the page is on screen
  const animate = !REDUCED && !counted && home.style.display !== "none";
  if (animate) counted = true;
  home.querySelectorAll("#crit li").forEach(li => paint(li, READERS[li.dataset.crit](d), animate));
  const names = (d.forecasts || []).length;
  $("home-n").textContent = names ? `${names} ` : "";
  const cutoff = d.as_of ? new Date(d.as_of + "T00:00:00Z").toLocaleDateString("en-GB", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"}) : "";
  $("homefoot").firstChild.textContent =
    (cutoff ? `Cutoff ${cutoff}. ` : "") +
    "Every score is tested against a coin flip and reported either way. The book is paper only, with no real orders. ";
}

function fail() {
  document.querySelectorAll("#crit li").forEach(li => paint(li, null, false));
}

// the wordmark arrives letter by letter, then its rule draws; the hero lines and criteria rows follow
const wm = $("sec-home") && $("sec-home").querySelector(".wordmark");
if (wm && !REDUCED) {
  const word = wm.textContent;
  wm.setAttribute("aria-label", word);
  wm.replaceChildren(...[...word].map((ch, i) => {
    const s = document.createElement("span");
    s.textContent = ch; s.setAttribute("aria-hidden", "true"); s.style.setProperty("--i", i);
    return s;
  }));
  wm.classList.add("letters");
}

const later = fn => { const wait = REDUCED ? 0 : Math.max(0, HOLD_MS - performance.now()); wait ? setTimeout(fn, wait) : fn(); };
document.addEventListener("conviction:data", e => later(() => fill(e.detail)));
document.addEventListener("conviction:fail", () => later(fail));
if (window.__DATA__) later(() => fill(window.__DATA__)); // a static snapshot can deliver its run before this module loads
