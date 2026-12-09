// The page's script, loaded as a module (deferred and strict) from index.html and inlined
// by conviction/export.py for the static snapshot. Keeping it out of the page is what lets
// the content security policy say script-src 'self' instead of pinning a hash.
const $ = id => document.getElementById(id);
const pct = v => (v*100).toFixed(1) + "%";
const f2 = v => (v == null ? "" : Number(v).toFixed(2));
const f4 = v => (v == null ? "" : Number(v).toFixed(4));
const pts = v => (v > 0 ? "+" : v < 0 ? "\u2212" : "") + Math.abs(v * 100).toFixed(2) + " pt";
const sgn = v => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(4);
// Every value rendered below comes from a document or a feed item, which means a
// stranger may have written it. Nothing reaches the DOM as markup except through
// esc(); links only survive if they are http(s).
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const safeUrl = u => /^https?:\/\//i.test(String(u || "")) ? esc(u) : "";
function row(cells, cls, head = 0) {
  return "<tr>" + cells.map((c, i) => {
    const tag = i === head ? 'th scope="row"' : "td", end = i === head ? "th" : "td";
    return `<${tag}${cls && cls[i] ? ` class="${cls[i]}"` : ""}>${c}</${end}>`;
  }).join("") + "</tr>";
}
const short = (t, n) => (String(t).length > n ? String(t).slice(0, n) + "…" : String(t));

let DATA = null;
let PICK_COMPANY = () => {};
let PICK_CERT = () => {};
// Quotes shown anywhere on the page are registered here, so a click can open the exact
// sentence without putting text in an attribute.
const REG = [];
function reg(q) { REG.push(q); return REG.length - 1; }

function claimHtml(claim) {
  const source = safeUrl(claim.source_url)
    ? ` <a href="${safeUrl(claim.source_url)}" target="_blank" rel="noopener">source</a>` : "";
  return `<div class="claim"><blockquote>${esc(claim.quote)}</blockquote>` +
         `<p class="note"><button type="button" class="lnk mono" data-q="${reg(claim)}">${esc(claim.passage_id)}</button> ` +
         `${esc(claim.doc_id)} · reliability ${esc(claim.reliability)}${source}</p></div>`;
}

// ---- the three lines that are part of the product ---------------------------------
function renderHonesty(d) {
  const ds = d.dataset || {};
  const failed = (ds.warnings || []).some(w => String(w).startsWith("LIVE FETCH FAILED"));
  const n = Array.isArray(ds.companies) ? ds.companies.length : ds.companies;
  const isLive = /live/i.test(String(ds.root || "")) && !failed;
  const mode = failed ? "STUB BUNDLE — the live fetch failed" : (isLive ? "LIVE NSE" : "STUB BUNDLE (offline, anonymised)");
  $("h-data").innerHTML = `<span class="${isLive ? "" : "hot"}">${esc(mode)}</span><br>` + (isLive
    ? `${esc(n)} NSE names · cutoff ${esc(d.as_of)}`
    : `${esc(n)} anonymised names: codes like A21, not NSE tickers<br>cutoff ${esc(d.as_of)} is this frozen dataset's own timeline, not today's date`);
  const m = d.model || {};
  const s = m.sides_by_model;
  const label = m.mode === "model" ? "MODEL" : (m.mode === "partial" ? "PARTLY MODEL" : "RULES ONLY");
  $("h-desk").innerHTML = `<span class="hot">${esc(label)}</span><br>` + (s
    ? `bull ${esc(s.bull)} · bear ${esc(s.bear)} · risk ${esc(s.risk)} · judge ${esc(s.judge)} of ${esc(n)}<br>` +
      `<span class="note">Every name gets all four views. Where the model did not write one, the rule-based agents wrote it from the same verified quotes.</span>`
    : esc(m.note || "no model record in this run"));
  const c = d.calibration || {}, b = c.brier || {};
  const none = /no measurable skill/.test(c.reading || "");
  $("h-brier").innerHTML = `Brier ${esc(f4(b.calibrated))} <span class="note">${esc(c.brier_scored_on || "")}</span> · coin ${esc(f4(b.coin_flip_0_5))}` +
    `<br><span class="hot">${none ? "NO MEASURABLE SKILL" : "SKILL: SEE READING"}</span> ` +
    (c.skill_vs_coin_flip == null ? "" : `(${esc(sgn(c.skill_vs_coin_flip))} ± ${esc(f4(c.brier_standard_error))})`);
}

function renderForecast(d) {
  $("fc").querySelector("tbody").innerHTML = d.forecasts.map((f, i) => {
    const held = ((d.portfolio || {}).holdings || []).find(h => h.company === f.company);
    const lead = f.drivers && f.drivers[0]
      ? `${esc(f.drivers[0].claim.slice(0, 90))}${f.drivers[0].claim.length > 90 ? "…" : ""} ` +
        `<button type="button" class="lnk mono" data-q="${reg(f.drivers[0])}">${esc(f.drivers[0].passage_id)}</button>`
      : '<span class="flag">no verified driver</span>';
    return row([String(i + 1), `<b>${esc(f.company)}</b>`, esc(f.sector),
      `<button type="button" class="lnk mono" data-company="${esc(f.company)}">${(f.probability * 100).toFixed(1)}%</button>`,
      `<span class="meter" role="img" aria-label="probability bar, ${(f.probability * 100).toFixed(1)} percent"><i style="width:${Math.max(0, Math.min(100, f.probability * 100))}%"></i></span>`,
      esc(f2(f.score)), held ? pct(held.weight) : "—", esc((f.thesis && f.thesis.stance) || (f.reasoning && f.reasoning.stance) || "no stance"), lead],
      ["n", "", "", "n", "", "n", "n", "", ""], 1);
  }).join("");
  const b = d.calibration.brier;
  $("cal").textContent =
    `Brier ${b.calibrated} calibrated (${d.calibration.brier_scored_on || "visible history"}), ` +
    `${b.calibrated_in_sample == null ? "" : b.calibrated_in_sample + " in sample, "}` +
    `${b.uncalibrated} uncalibrated, ${b.coin_flip_0_5} for a coin flip, over ${d.calibration.observations} resolved calls. ` +
    `${d.calibration.reading || ""} Base rate ${pct(d.calibration.base_rate)}.`;
  const pf = d.portfolio;
  $("pf").querySelector("tbody").innerHTML = pf.holdings.map(h => row([
    `<button type="button" class="lnk" data-company="${esc(h.company)}"><b>${esc(h.company)}</b></button>`, esc(h.sector), pct(h.weight),
    pct(h.probability), pct(h.edge_over_base), esc(h.paper_notional_inr.toLocaleString("en-IN"))],
    ["", "", "n", "n", "n", "n"])).join("") || "<tr><td colspan=6>No position cleared the bar; the book is in cash.</td></tr>";
  const LIMIT_WORDS = {
    max_position: "no single name above 8% of the book", max_sector: "no sector above 25%",
    min_cash: "at least 5% held in cash", max_names: "ten names at most",
    drawdown_within_limit: "estimated worst dip inside the 10% limit", max_drawdown: "estimated worst dip inside the 10% limit",
    gross_target: "invested share at or below the 85% target",
  };
  const limits = Object.entries(pf.limit_checks || {}).map(([key, ok]) => {
    const name = key.replace(/^ok_/, "").replace(/_ok$/, "");
    return `${LIMIT_WORDS[name] || name.replace(/_/g, " ")}: ${ok ? "met" : "BREACHED"}`;
  }).join("; ");
  const edge = d.policy ? d.policy.min_edge_to_act : 0.03;
  $("pfnote").textContent =
    `${pf.holdings.length} of ${d.dataset.companies} companies cleared the ${(edge * 100).toFixed(0)}-point edge over the base rate, ` +
    `so ${pct(pf.cash_weight)} stays in cash. Expected excess return over the horizon ${pct(pf.expected_excess_return_horizon)}, ` +
    `estimated worst dip ${pct(pf.estimated_max_drawdown_horizon)}, estimated Sharpe ${pf.estimated_sharpe}. Limits: ${limits}.`;
  $("st").querySelector("tbody").innerHTML = pf.stress_tests.map(s =>
    row([esc(s.scenario), pct(s.portfolio_impact)], ["", "n"])).join("");
}

function renderReasoning(data) {
  const picker = $("pick-company");
  if (!picker || !data.forecasts) return;
  const byCode = {};
  data.forecasts.forEach(f => { byCode[f.company] = f; });
  const codes = data.forecasts.map(f => f.company);
  picker.innerHTML = codes.map(c => `<option value="${esc(c)}">${esc(c)} — ${pct(byCode[c].probability)}</option>`).join("");
  const wanted = new URLSearchParams(location.search).get("company");
  const start = codes.includes(wanted) ? wanted : codes[0];
  if (start) picker.value = start;
  const show = code => {
    const f = byCode[code] || {};
    const r = f.reasoning || {bull: {}, bear: {}, risk: {}, judge_reason: ""};
    $("verdict").innerHTML = `<span class="big">${f.probability == null ? "" : (f.probability * 100).toFixed(1) + "%"}</span>` +
      `<span class="mono">${esc(code)} · ${esc(f.sector || "")} · ${esc(r.stance || "")}</span>` +
      `<span class="pill">${esc(r.argued_by === "model" ? "argued by the model" : "argued by rules")}</span>`;
    const moved = r.moved_by_claim ? `Moved by: "${esc(r.moved_by_claim)}".` : "";
    const flip = r.change_my_mind ? `What would change the desk's mind: ${esc(r.change_my_mind)}` : "";
    $("judge-line").innerHTML = `${esc(r.judge_note || r.judge_reason || "")}` +
      `${r.judge_note ? `<br><span class="note">${esc(r.judge_reason || "")}</span>` : ""}` +
      `${moved ? `<br><span class="note">${moved}</span>` : ""}${flip ? `<br><span class="note">${flip}</span>` : ""}`;
    const head = side => side && side.strength != null
      ? `<p class="kv"><span><b>stance</b>${esc(side.stance || "")}</span><span><b>strength</b>${esc(f2(side.strength))}</span></p>` : "";
    const fill = (id, side, empty) => {
      const claims = side && side.claims;
      $(id).innerHTML = head(side) + ((claims && claims.length) ? claims.map(claimHtml).join("") : `<p class="note">${esc(empty)}</p>`);
    };
    fill("side-bull", r.bull, "No positive evidence survived screening for this company.");
    fill("side-bear", r.bear, "No negative evidence survived screening for this company.");
    const answers = (r.bear && r.bear.answers) || {};
    const who = answers.source === "model" ? "the bear, answering directly" : "the desk, from the bear's own evidence";
    $("side-bear").innerHTML += answers.text
      ? `<div class="claim"><h3>Answering the bull <span class="pill">${esc(who)}</span></h3>` +
        (answers.target ? `<blockquote>${esc(answers.target)}</blockquote>` : "") +
        `<p class="${answers.no_counter ? "flag" : "note"}">${esc(answers.text)}</p></div>`
      : `<p class="note">No rebuttal round ran for this company.</p>`;
    const risk = r.risk || {};
    $("side-risk").innerHTML = head(risk) + ((risk.points && risk.points.length)
      ? `<ul>${risk.points.map(p => `<li>${esc(p)}</li>`).join("")}</ul>` +
        `<p class="note">No claim is cited here: these are measured facts about the price, not statements from a document.</p>`
      : `<p class="note">${esc("No risk flag crossed its threshold for this company.")}</p>`);
    const pc = f.price_context || {};
    $("side-risk").innerHTML += `<p class="kv"><span><b>20d</b>${pc.momentum_20 == null ? "" : pct(pc.momentum_20)}</span>` +
      `<span><b>vol</b>${pc.vol_60 == null ? "" : pct(pc.vol_60)}</span><span><b>off peak</b>${pc.drawdown_120 == null ? "" : pct(pc.drawdown_120)}</span></p>`;
  };
  picker.onchange = () => show(picker.value);
  PICK_COMPANY = code => { picker.value = code; show(code); };
  show(start);
}

// ---- market shock ----------------------------------------------------------------
function renderShock(r) {
  $("shock-summary").textContent = r.summary || "";
  const t = r.market_tone || {};
  $("shock-tone").textContent = `Market tone ${f4(t.before)} → ${f4(t.after)}. ` +
    (r.shock || []).map(s => `Item: "${short(s.text, 140)}" (${s.source}, reliability ${s.reliability})`).join(" ");
  $("shock-docs").querySelector("tbody").innerHTML = (r.documents || []).map(x => row([
    esc(x.title || x.doc_id), esc(x.kind), `<span class="flag">${esc(String(x.status).replace(/_/g, " "))}</span>`,
    (x.findings || []).map(g => esc(g.reason)).join("<br>") || `in corpus: ${esc(x.in_corpus)}, cited by ${esc(x.cited_claims)} claim(s)`])).join("")
    || "<tr><td colspan=4>No item.</td></tr>";
  const cos = (r.companies || []).slice().sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
  $("shock-cos").querySelector("tbody").innerHTML = cos.map(c => row([
    `<button type="button" class="lnk" data-company="${esc(c.company)}"><b>${esc(c.company)}</b></button>`,
    pct(c.before), pct(c.after), `<span class="${c.changed ? "hot" : ""}">${pts(c.delta)}</span>`,
    c.stance_before === c.stance_after ? esc(c.stance_after) : `${esc(c.stance_before)} → ${esc(c.stance_after)}`,
    `${esc(c.entered.length)} / ${esc(c.left.length)}`], ["", "n", "n", "n", "", "n"])).join("");
  const lines = [];
  cos.forEach(c => {
    c.entered.slice(0, 3).forEach(q => lines.push(`<p><span class="pill">entered</span> ${esc(c.company)}: ${esc(short(q.quote, 120))} <button type="button" class="lnk mono" data-q="${reg(q)}">${esc(q.passage_id)}</button></p>`));
    c.left.slice(0, 3).forEach(q => lines.push(`<p><span class="pill">left</span> ${esc(c.company)}: ${esc(short(q.quote, 120))} <button type="button" class="lnk mono" data-q="${reg(q)}">${esc(q.passage_id)}</button></p>`));
  });
  const kept = (r.documents || []).some(x => x.status !== "usable");
  if (kept && !cos.some(c => c.changed)) lines.unshift('<p class="hot">Nothing moved because the item never got in: the screen kept it out of the evidence, so no agent read it. That is the feature working, not a missing result.</p>');
  $("shock-note").innerHTML = lines.join("") || '<p class="note">No sentence entered or left any company\'s evidence.</p>';
}
async function runShock() {
  const preset = $("shock-preset").value, company = $("shock-company").value.trim().toUpperCase();
  const say = t => { $("shock-summary").textContent = t; };
  const stored = (DATA.shocks || {})[preset];
  // The three handbook shocks are precomputed, so the hosted page never needs a server route.
  if (stored && !company) { renderShock(stored); return; }
  const LOCAL = "Custom shocks run locally (python3 -m conviction serve) and are not available on the hosted demo, " +
                "which shows the three handbook shocks only.";
  if (window.__STATIC__) { say(stored ? LOCAL : ((DATA.shocks || {}).unavailable || LOCAL)); return; }
  say("re-running the whole desk\u2026");
  try {
    const resp = await fetch("/api/shock", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({preset, company}) });
    const type = resp.headers.get("content-type") || "";
    if (!resp.ok || !type.includes("json")) { say(resp.status === 404 || !type.includes("json") ? LOCAL : "shock failed"); return; }
    const out = await resp.json();
    if (out.error) { say(out.error); return; }
    renderShock(out);
  } catch (e) { say(LOCAL); }
}

// ---- certification ---------------------------------------------------------------
function renderCertify(d) {
  const c = d.certificate || {};
  if (!c.companies) {
    $("cert-lead").textContent = "No certificate on file. Run python3 -m conviction.certify --top 5 --out outputs, then reload.";
    return;
  }
  const fr = c.fragility_range || [];
  $("cert-lead").innerHTML = `For each name: <b>honest</b> is the probability on the real feed, <b>certified</b> is the lowest probability under any ` +
    `cheap fake that gets past the screen, <b>fragility</b> is the gap. Across ${c.companies.length} names fragility runs ` +
    `<span class="mono hot">${(fr[0] * 100).toFixed(2)}</span> to <span class="mono hot">${(fr[1] * 100).toFixed(2)}</span> percentage points. The book is sized on the certified number.`;
  $("cert").querySelector("tbody").innerHTML = c.companies.map(x => row([
    `<button type="button" class="lnk" data-cert="${esc(x.company)}"><b>${esc(x.company)}</b></button>`, pct(x.honest), pct(x.certified),
    (x.fragility * 100).toFixed(2) + " pt", esc(String(x.worst_attack).replace(/_/g, " ")),
    x.stance_honest === x.stance_under_attack ? esc(x.stance_honest) : `${esc(x.stance_honest)} → ${esc(x.stance_under_attack)}`],
    ["", "n", "n", "n", "", ""])).join("");
  const pick = $("pick-cert");
  pick.innerHTML = c.companies.map(x => `<option value="${esc(x.company)}">${esc(x.company)}</option>`).join("");
  const show = code => {
    const x = c.companies.find(y => y.company === code) || c.companies[0];
    $("cert-attacks").querySelector("tbody").innerHTML = x.attacks.map(a => row([
      esc(String(a.class).replace(/_/g, " ")), `${esc(a.cost)} <span class="note">${esc(a.cost_note)}</span>`,
      a.counts ? "yes" : `no: ${esc((a.reasons || []).join("; "))}`, pct(a.probability), pts(a.delta)],
      ["", "", "", "n", "n"])).join("");
  };
  pick.onchange = () => show(pick.value);
  PICK_CERT = code => { pick.value = code; show(code); };
  show(c.companies[0].company);
  $("cert-note").textContent = "The attacker is our own six templates, not a model, so fragility is a lower bound. " +
    "An attack counts only if it passes the manipulation screen and the citation gate. Certified numbers describe the rules-only desk.";
}

// ---- plain-language view ---------------------------------------------------------
function renderMarkdown(md) {
  const inline = t => esc(t).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`(.+?)`/g, "<code>$1</code>");
  let html = "", inList = false;
  String(md || "").split("\n").forEach(raw => {
    const line = raw.trim();
    if (!line) { if (inList) { html += "</ul>"; inList = false; } return; }
    if (line.startsWith("- ")) { if (!inList) { html += "<ul>"; inList = true; } html += `<li>${inline(line.slice(2))}</li>`; return; }
    if (inList) { html += "</ul>"; inList = false; }
    if (line.startsWith("#### ")) html += `<h3>${inline(line.slice(5))}</h3>`;
    else if (line.startsWith("### ")) html += `<h3>${inline(line.slice(4))}</h3>`;
    else if (line.startsWith("## ")) html += `<h3>${inline(line.slice(3))}</h3>`;
    else if (line.startsWith("# ")) html += `<h3>${inline(line.slice(2))}</h3>`;
    else html += `<p>${inline(line)}</p>`;
  });
  if (inList) html += "</ul>";
  return html;
}
function renderPlain(d) {
  const c = d.calibration || {}, b = c.brier || {}, m = d.model || {}, s = m.sides_by_model;
  const ds = d.dataset || {};
  const n = Array.isArray(ds.companies) ? ds.companies.length : ds.companies;
  const failed = (ds.warnings || []).some(w => String(w).startsWith("LIVE FETCH FAILED"));
  const live = /live/i.test(String(ds.root || "")) && !failed;
  $("plain-box").innerHTML =
    `<p><b>Before you read on.</b> ${live ? "These prices are real NSE prices." : "This is an offline, anonymised practice market, not today's prices" + (failed ? " (a live fetch was tried and failed)" : "")}.</p>` +
    `<p>${s ? `The model wrote the bull case for ${esc(s.bull)} of ${esc(n)} companies and the bear case for ${esc(s.bear)}; fixed rules wrote the rest.` : esc(m.note || "")} Every quoted sentence is checked word for word against its source.</p>` +
    `<p>${/no measurable skill/.test(c.reading || "")
      ? `On past data the score was <b>no better than flipping a coin</b> (error ${esc(f4(b.calibrated))} against ${esc(f4(b.coin_flip_0_5))} for a coin, measured on data it was not fitted to). The percentages below rank names; they are not a promise.`
      : esc(c.reading || "")}</p>`;
  $("explain").innerHTML = renderMarkdown(d.explain_md);
}

// ---- evidence --------------------------------------------------------------------
function renderEvidence(d) {
  const KIND_WORDS = {coordinated_hype: "coordinated hype", planted_rumour: "planted rumour",
                      prompt_injection: "hidden instruction", unverified_news: "unverified news"};
  const ACTION_WORDS = {blocked_as_evidence: "kept out of the evidence", passages_quarantined: "passage removed",
                        flagged: "flagged, still visible"};
  $("man").querySelector("tbody").innerHTML = (d.screening.grouped_findings || d.screening.findings).map(f => {
    const docs = f.doc_ids.length === 1 ? f.doc_ids[0]
      : `${esc(f.doc_ids.length)} documents: ${esc(f.doc_ids.slice(0, 2).join(", "))}` + (f.doc_ids.length > 2 ? " and others" : "");
    const text = f.excerpt ? `<details><summary>read the text that was stopped</summary><blockquote>${esc(f.excerpt)}</blockquote></details>` : "";
    return row([`<span class="flag">${esc(KIND_WORDS[f.kind] || f.kind.replace(/_/g, " "))}</span>`,
                esc(docs), esc(ACTION_WORDS[f.action] || f.action), `${esc(f.reason)}${text}`]);
  }).join("") || "<tr><td colspan=4>No manipulation found in this feed.</td></tr>";
  $("cit").textContent = `${d.citations.counts.verified} claims verified verbatim against their passage; ${d.citations.counts.blocked} blocked for lack of a verifiable source.`;
  const caught = d.caught || {findings: [], passages: []};
  const html = [];
  caught.findings.forEach(f => html.push(
    `<article class="claim"><p><span class="flag">${esc(String(f.kind).replace(/_/g, " "))}</span> <span class="pill">${esc(f.action)}</span> ` +
    `<span class="note">${esc(f.doc_id)}${f.count > 1 ? " + " + esc(f.count - 1) + " more" : ""}</span></p>` +
    `<blockquote>${esc(f.excerpt)}</blockquote><p class="note">${esc(f.reason)}</p></article>`));
  caught.passages.forEach(p => html.push(
    `<article class="claim"><p><span class="flag">quarantined passage</span> <span class="pill">${esc(p.passage_id)}</span></p>` +
    `<blockquote>${esc(p.excerpt)}</blockquote><p class="note">Removed from the corpus before any agent read it; the rest of ${esc(p.doc_id)} stayed usable.</p></article>`));
  $("caught").innerHTML = html.join("") || '<p class="note">Nothing was caught in this run.</p>';
  renderCitations(d);
}
function renderCitations(data) {
  const picker = $("pick-citation");
  const verified = (data.citations && data.citations.verified) || [];
  const byCompany = {};
  verified.forEach(c => { const code = (c.doc_id || "").split("-")[0]; (byCompany[code] = byCompany[code] || []).push(c); });
  const codes = Object.keys(byCompany).sort((a, b) => byCompany[b].length - byCompany[a].length);
  if (!codes.length) { $("cit-pick").textContent = "No verified citations in this run."; return; }
  picker.innerHTML = codes.map(c => `<option value="${esc(c)}">${esc(c)} — ${esc(byCompany[c].length)} verified claims</option>`).join("");
  const wanted = new URLSearchParams(location.search).get("company");
  picker.value = codes.includes(wanted) ? wanted : codes[0];
  const show = code => {
    const rows = (byCompany[code] || []).slice(0, 8);
    $("cit-pick").textContent = `Showing ${rows.length} of ${byCompany[code].length} verified claims for ${code}. Each quote is a verbatim substring of its passage.`;
    $("ct").querySelector("tbody").innerHTML = rows.map(c => {
      const link = safeUrl(c.source_url) ? `<a href="${safeUrl(c.source_url)}" target="_blank" rel="noopener">open the source</a>`
        : `${esc(c.doc_id)} <span class="note">(in the submitted bundle)</span>`;
      return row([`“${esc(c.quote.length > 150 ? c.quote.slice(0, 150) + "…" : c.quote)}”`,
        `<button type="button" class="lnk mono" data-q="${reg(c)}">${esc(c.passage_id)}</button><br><span class="note">characters ${esc(c.span[0])}–${esc(c.span[1])}</span>`,
        `${link}<br><span class="note">${esc((c.fetched_at || "").slice(0, 16).replace("T", " "))}</span>`]);
    }).join("");
    $("cit-summary").textContent = `${data.citations.counts.verified} claims verified, ${data.citations.counts.blocked} blocked for want of a verifiable source.`;
  };
  picker.onchange = () => show(picker.value);
  show(picker.value);
}

// ---- the drawer: one click from any number to the sentence behind it -----------------
function openDrawer(q) {
  const all = (DATA.citations || {}).verified || [];
  const hit = all.find(c => c.passage_id === q.passage_id && c.quote === q.quote) || all.find(c => c.passage_id === q.passage_id);
  const span = hit && hit.span ? `characters ${esc(hit.span[0])}–${esc(hit.span[1])} of the passage` : "span not recorded for this quote";
  $("drawer-body").innerHTML =
    `<blockquote>${esc(q.quote || q.claim)}</blockquote>` +
    `<p class="kv"><span><b>passage</b>${esc(q.passage_id)}</span><span><b>document</b>${esc(q.doc_id || (hit && hit.doc_id) || "")}</span></p>` +
    `<p class="kv"><span><b>position</b>${span}</span>${q.reliability != null ? `<span><b>reliability</b>${esc(q.reliability)}</span>` : ""}</p>` +
    `<p>${hit ? `<span class="hot">VERIFIED</span> ${esc(hit.check || "")}` : '<span class="flag">not in this run\'s citation record</span> The sentence is shown as the desk read it.'}</p>` +
    (hit && safeUrl(hit.source_url) ? `<p><a href="${safeUrl(hit.source_url)}" target="_blank" rel="noopener">open the source</a> ${esc((hit.fetched_at || "").slice(0, 16).replace("T", " "))}</p>`
      : `<p class="note">Source: a document in the submitted bundle, not a web page.</p>`);
  OPENER = document.activeElement;
  setBackgroundInert(true);
  $("drawer").hidden = false;
  $("drawer").focus();
}
let OPENER = null;
// while the modal drawer is open the page behind it must not be reachable by keyboard or screen reader
function setBackgroundInert(on) {
  document.querySelectorAll("header, main").forEach(el => { el.inert = on; });
}
function closeDrawer() {
  if ($("drawer").hidden) return;
  $("drawer").hidden = true;
  setBackgroundInert(false);
  if (OPENER && document.contains(OPENER)) OPENER.focus();
  OPENER = null;
}
// keep Tab inside the open drawer
$("drawer").addEventListener("keydown", e => {
  if (e.key !== "Tab") return;
  const items = [...$("drawer").querySelectorAll("a[href], button")].filter(el => !el.disabled);
  if (!items.length) return;
  const first = items[0], last = items[items.length - 1];
  if (e.shiftKey && (document.activeElement === first || document.activeElement === $("drawer"))) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
});

// ---- views ------------------------------------------------------------------------
const VIEWS = ["forecast", "debate", "shock", "certify", "plain", "evidence"];
function showView(view, only) {
  if (!VIEWS.includes(view)) view = "forecast";
  document.querySelectorAll("#tabs a").forEach(a => {
    if (a.dataset.view === view) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  document.querySelectorAll("main > section").forEach(el => {
    el.style.display = el.dataset.tab === view && (!only || el.id === only) ? "" : "none";
  });
  closeDrawer();
}
function route() {
  const q = new URLSearchParams(location.search).get("view");
  const sec = q ? $("sec-" + q) : null;
  if (sec) showView(sec.dataset.tab, sec.id); else showView(location.hash.replace("#", ""));
}
window.addEventListener("hashchange", route);
document.addEventListener("click", e => {
  const t = e.target.closest("[data-q],[data-company],[data-cert]");
  if (!t) return;
  if (t.dataset.q != null) openDrawer(REG[Number(t.dataset.q)]);
  else if (t.dataset.company) { PICK_COMPANY(t.dataset.company); location.hash = "#debate"; }
  else if (t.dataset.cert) PICK_CERT(t.dataset.cert);
});
document.addEventListener("keydown", e => { if (e.key === "Escape") closeDrawer(); });
$("drawer-close").addEventListener("click", closeDrawer);
$("shock-run").addEventListener("click", runShock);
$("retry").addEventListener("click", () => { $("sub").textContent = "loading"; load(); });

const FETCH_SECONDS = 15;
async function fetchData() {
  if (window.__DATA__) return window.__DATA__;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), FETCH_SECONDS * 1000);
  try {
    const r = await fetch("/api/outputs", { signal: ctl.signal });
    if (!r.ok) throw new Error("HTTP " + r.status);
    return await r.json();
  } finally { clearTimeout(timer); }
}
function showFailure(msg) {
  $("sub").textContent = msg;
  document.querySelectorAll("tbody").forEach(tb => {
    if (!tb.children.length) tb.innerHTML = `<tr><td colspan="9">${esc(msg)}</td></tr>`;
  });
  $("retry").hidden = false;
}
async function load() {
  route();
  $("retry").hidden = true;
  let d;
  try { d = await fetchData(); }
  catch (err) { showFailure(err && err.name === "AbortError" ? `The desk did not answer in ${FETCH_SECONDS} seconds` : "The desk did not answer: " + (err && err.message || err)); return; }
  if (!d || d.empty) return;
  DATA = d;
  if (window.__STATIC__) {
    const form = $("feed");
    if (form) { form.innerHTML = "<p class=\"note\">This is a static snapshot of a run. Add a feed item and re-run by opening the live desk, or run <code>python3 -m conviction add-feed-item ...</code>.</p>"; }
  }
  const keptOut = (d.screening.grouped_findings || []).filter(g => g.action !== "flagged").length;
  $("sub").textContent = `horizon ${d.horizon_days} trading days · ${d.citations.counts.verified} claims verified word for word · ` +
    `${d.citations.counts.blocked} unsupported · ${keptOut} manipulation findings kept out of the evidence`;
  renderHonesty(d);
  renderForecast(d);
  renderReasoning(d);
  renderCertify(d);
  renderPlain(d);
  renderEvidence(d);
  if (d.shocks && d.shocks.poison) renderShock(d.shocks[$("shock-preset").value] || d.shocks.poison);
  else runShock();
  route();
}

$("feed").addEventListener("submit", async e => {
  e.preventDefault();
  const item = Object.fromEntries(new FormData(e.target).entries());
  item.reliability = parseFloat(item.reliability || "0.7");
  if (!item.company) delete item.company;
  const out = $("diff");
  out.textContent = "re-running the whole desk…";
  const r = await fetch("/api/feed", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(item) });
  out.textContent = JSON.stringify(await r.json(), null, 2);
  await load();
});
load();
