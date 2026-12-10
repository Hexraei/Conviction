// Three graphics, each drawn as SVG from numbers the run already carries.
// No animation, no gradient, no colour that is not carrying meaning.
// Every series here is read from the payload: the certificate for the gauge and its band,
// the walk-forward calls for the dot plot, the verified citations for the tile areas.
(function () {
  "use strict";
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = v => (v == null ? "" : (v * 100).toFixed(1) + "%");
  const svg = (w, h, body, label) =>
    `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="${esc(label)}">${body}</svg>`;

  // 1. The gauge: the honest call on a 0-100% arc, with the band the cheap fakes push it to.
  //    Low is the worst attack, high the mildest, the needle the call with no attack at all.
  function hero(el, d) {
    if (!el) return;
    const cert = (d.certificate || {}).companies || [];
    if (!cert.length) { el.innerHTML = ""; return; }
    const top = cert.slice().sort((a, b) => b.honest - a.honest)[0];
    const probs = (top.attacks || []).map(a => Number(a.probability)).filter(Number.isFinite);
    const lo = probs.length ? Math.min(...probs) : top.certified;
    const hi = probs.length ? Math.max(...probs) : top.honest;
    const W = 360, H = 210, cx = W / 2, cy = 172, r = 124;
    const ang = p => Math.PI * (1 - Math.max(0, Math.min(1, p)));
    const pt = (p, rad) => [cx + rad * Math.cos(ang(p)), cy - rad * Math.sin(ang(p))];
    const arc = (from, to, rad, width, cls) => {
      const [x1, y1] = pt(from, rad), [x2, y2] = pt(to, rad);
      const large = to - from > 0.5 ? 1 : 0;
      return `<path class="${cls}" d="M${x1.toFixed(1)} ${y1.toFixed(1)} A${rad} ${rad} 0 ${large} 1 ${x2.toFixed(1)} ${y2.toFixed(1)}" fill="none" stroke-width="${width}"/>`;
    };
    const ticks = [0, 0.25, 0.5, 0.75, 1].map(p => {
      const [x1, y1] = pt(p, r - 11), [x2, y2] = pt(p, r + 11);
      return `<line class="g-tick" x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke-width="1"/>`;
    }).join("");
    const [mx, my] = pt(top.honest, r - 6);
    const [nx, ny] = pt(top.honest, r - 32);
    const endLab = (p, text, anchor) => {
      const [x, y] = pt(p, r + 22);
      return `<text class="g-lab" x="${x.toFixed(1)}" y="${(y + 4).toFixed(1)}" text-anchor="${anchor}">${esc(text)}</text>`;
    };
    const body =
      arc(0, 1, r, 16, "g-track") +
      (hi > lo ? arc(lo, hi, r, 16, "g-band") : "") + ticks +
      `<line class="g-needle" x1="${mx.toFixed(1)}" y1="${my.toFixed(1)}" x2="${nx.toFixed(1)}" y2="${ny.toFixed(1)}" stroke-width="5" stroke-linecap="round"/>` +
       +
      `<text class="g-call" x="${cx}" y="${cy - 16}" text-anchor="middle">chance it beats the index</text>` +
      `<text class="g-name" x="${cx}" y="${cy - 58}" text-anchor="middle">${esc(top.company)}</text>` +
      endLab(0, "0%", "end") + endLab(1, "100%", "start") +
      `<text class="g-lab" x="${cx}" y="${(cy - r - 8).toFixed(1)}" text-anchor="middle">50%</text>` +
      `<text x="${cx}" y="${cy - 34}" text-anchor="middle" font-family="ui-monospace,monospace" font-size="26" font-weight="700" fill="#141a22">${pct(top.honest)}</text>`;
    el.innerHTML = svg(W, H, body, `Decision score for ${top.company}: ${pct(top.honest)} with a band from ${pct(lo)} to ${pct(hi)}`) +
      `<p class="note">The pointer is ${esc(top.company)}'s chance it beats the index on the real feed. The band is the same name re-run against every cheap fake in the certificate: ` +
      `${pct(lo)} at the worst of them, ${pct(hi)} at the mildest, ${(top.fragility * 100).toFixed(2)} pt of fragility between the call and its worst case.</p>`;
  }

  // 2. The dot plot: one dot per past call the score made, the line the rate that actually landed.
  function dots(el, data, cal) {
    if (!el) return;
    if (!data || !data.points) {  // one fetch, then the same renderer runs again with the history
      if (!el.dataset.loading) {
        el.dataset.loading = "1";
        fetch("/calibration-points.json").then(r => (r.ok ? r.json() : null)).then(j => {
          delete el.dataset.loading; window.CAL_POINTS = j; dots(el, j, cal);
        }).catch(() => { delete el.dataset.loading; el.innerHTML = '<p class="note">No per-call history on this run.</p>'; });
      }
      return;
    }
    const pts = (data && data.points) || [];
    const buckets = (cal && cal.reliability_buckets) || [];
    if (!pts.length) { el.innerHTML = `<p class="note">No per-call history on this run.</p>`; return; }
    const W = 560, H = 260, L = 58, R = 16, T = 16, B = 44;
    const x = p => L + p * (W - L - R);
    const y = v => T + (1 - v) * (H - T - B);
    const jitter = i => ((i * 2654435761) % 1000) / 1000 - 0.5; // deterministic, so a redraw is the same picture
    const dot = pts.map(([p, o], i) =>
      `<circle class="d-dot" cx="${x(p).toFixed(1)}" cy="${(y(o) + jitter(i) * 18).toFixed(1)}" r="2.7"/>`).join("");
    const rate = buckets.map(b => {
      const lo = parseInt(b.bucket, 10) / 100;
      return [lo + 0.1, Number(b.observed_rate), b.n];
    }).sort((a, b) => a[0] - b[0]);
    const line = rate.map(([p, r], i) => `${i ? "L" : "M"}${x(p).toFixed(1)} ${y(r).toFixed(1)}`).join(" ");
    const dotsOnLine = rate.map(([p, r, n]) =>
      `<circle class="d-rate" cx="${x(p).toFixed(1)}" cy="${y(r).toFixed(1)}" r="4.5"/>` +
      `<text class="d-n" x="${x(p).toFixed(1)}" y="${(y(r) - 9).toFixed(1)}" text-anchor="middle">${n}</text>`).join("");
    const axis =
      `<line class="d-axis" x1="${L}" y1="${y(0)}" x2="${W - R}" y2="${y(0)}"/>` +
      `<line class="d-axis" x1="${L}" y1="${T}" x2="${L}" y2="${y(0)}"/>` +
      [0, 0.5, 1].map(p => `<text class="d-lab" x="${x(p).toFixed(1)}" y="${H - 22}" text-anchor="middle">${(p * 100).toFixed(0)}%</text>`).join("") +
      `<text class="d-lab" x="${W / 2}" y="${H - 6}" text-anchor="middle">probability the score gave the name</text>` +
      `<text class="d-lab" x="${L - 10}" y="${y(1) + 4}" text-anchor="end">beat</text>` +
      `<text class="d-lab" x="${L - 10}" y="${y(0) + 4}" text-anchor="end">missed</text>` +
      `<line class="d-perfect" x1="${x(0)}" y1="${y(0)}" x2="${x(1)}" y2="${y(1)}"/>` +
      `<text class="d-lab" x="${x(0.86)}" y="${y(0.72)}">perfect</text>`;
    const b = (cal && cal.brier) || {};
    el.innerHTML = svg(W, H, axis + dot + `<path class="d-line" d="${line}" fill="none"/>` + dotsOnLine,
      `${pts.length} past calls, each a dot, with the rate that actually landed as the line`) +
      `<p class="note">Each dot is one call the score made in the walk-forward history and whether that call came true: ` +
      `${pts.length} calls, ${pts.filter(p => p[1]).length} of them right. The line is the rate that actually landed in each band, ` +
      `and the number over each point is how many calls sit behind it. Brier ${b.calibrated == null ? "" : b.calibrated} calibrated ` +
      `against ${b.coin_flip_0_5} for a coin flip.</p>`;
  }

  // 3. The map: the 25 names, tile area the documents behind the name, colour whether it cleared the edge.
  function squarify(items, W, H) {
    const total = items.reduce((t, i) => t + i.value, 0) || 1;
    const scale = (W * H) / total;
    let rest = items.map(i => ({ ...i, area: i.value * scale })).sort((a, b) => b.area - a.area);
    const out = [];
    let x = 0, y = 0, w = W, h = H;
    while (rest.length) {
      const row = [];
      const short = Math.min(w, h);
      let best = Infinity;
      for (const it of rest) {
        const trial = row.concat([it]);
        const sum = trial.reduce((t, i) => t + i.area, 0);
        const side = sum / short;
        const worst = Math.max(...trial.map(i => Math.max(i.area / side / side, (side * side) / i.area)));
        if (worst > best) break;
        best = worst;
        row.push(it);
      }
      const sum = row.reduce((t, i) => t + i.area, 0);
      const horiz = w >= h;
      const depth = sum / (horiz ? h : w);
      let pos = 0;
      for (const it of row) {
        const len = it.area / depth;
        out.push(horiz
          ? { ...it, x, y: y + pos, w: depth, h: len }
          : { ...it, x: x + pos, y, w: len, h: depth });
        pos += len;
      }
      if (horiz) { x += depth; w -= depth; } else { y += depth; h -= depth; }
      rest = rest.slice(row.length);
    }
    return out;
  }

  function map(el, d) {
    if (!el) return;
    const cert = new Set(((d.certificate || {}).companies || []).map(c => c.company));
    const held = new Set(((d.portfolio || {}).holdings || []).map(h => h.company));
    const docs = {};
    for (const v of ((d.citations || {}).verified || [])) {
      const name = v.company || String(v.doc_id || "").split("-")[0];
      if (!name) continue;
      (docs[name] = docs[name] || new Set()).add(v.doc_id);
    }
    const items = (d.forecasts || []).map(f => ({
      company: f.company, value: Math.max(1, (docs[f.company] || new Set()).size),
      cleared: held.has(f.company), certified: cert.has(f.company),
    }));
    if (!items.length) { el.innerHTML = ""; return; }
    const W = 560, H = 300;
    const tiles = squarify(items, W, H).map(t => {
      const small = t.w < 62 || t.h < 34;
      const big = t.w > 92 && t.h > 52;
      return `<g class="tile ${t.cleared ? "in" : "out"}${t.certified ? " cert" : ""}">` +
        `<rect x="${t.x.toFixed(1)}" y="${t.y.toFixed(1)}" width="${Math.max(0, t.w - 2).toFixed(1)}" height="${Math.max(0, t.h - 2).toFixed(1)}" rx="2"/>` +
        (small ? "" : `<text class="t-name${big ? " big" : ""}" x="${(t.x + 5).toFixed(1)}" y="${(t.y + (big ? 20 : 15)).toFixed(1)}">${esc(t.company)}</text>` +
          `<text class="t-n" x="${(t.x + 5).toFixed(1)}" y="${(t.y + (big ? 36 : 27)).toFixed(1)}">${t.value} doc${t.value === 1 ? "" : "s"}</text>`) +
        (t.certified && !small ? `<circle class="t-mark" cx="${(t.x + t.w - 10).toFixed(1)}" cy="${(t.y + t.h - 10).toFixed(1)}" r="3.5"/>` : "") +
        `</g>`;
    }).join("");
    const legend = `<p class="note map-legend"><span class="k in"></span> cleared the edge, in the book ` +
      `<span class="k out"></span> below the edge, cash <span class="k mark"></span> certified under attack. ` +
      `Tile area is the documents that name got a verified quote into.</p>`;
    const list = items.slice().sort((a, b) => b.value - a.value).map(i =>
      `<li><b>${esc(i.company)}</b> <span class="mono">${i.value}</span>${i.cleared ? " · in the book" : ""}${i.certified ? " · certified" : ""}</li>`).join("");
    el.innerHTML = `<div class="map-wide">${svg(W, H, tiles, "Documents behind each of the 25 names, coloured by whether it cleared the edge")}</div>` +
      `<ol class="map-list">${list}</ol>` + legend;
  }

  window.Charts = { hero, dots, map };
})();
