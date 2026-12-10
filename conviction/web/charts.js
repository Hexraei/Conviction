// Three graphics on a real chart library (Apache ECharts, vendored in vendor/echarts.js, SVG renderer):
// the gauge for the call, the scatter for the calibration history, the treemap for the 25 names.
// Every series is read from the payload the page already holds: the certificate, the walk-forward
// calls and the verified citations. No shape here is hand-drawn and no number is typed in.
(function () {
  "use strict";
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const pct = v => (v == null ? "" : (v * 100).toFixed(1) + "%");
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const rgba = (hex, a) => {  // the chart takes colours, not CSS variables, so the theme's own are read and tinted here
    const m = /^#([0-9a-f]{6})$/i.exec(hex);
    if (!m) return hex;
    const n = parseInt(m[1], 16);
    return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
  };
  const mix = (a, b, t) => {  // a over b at weight t, as one solid colour: the treemap fills ignore alpha
    const x = /^#([0-9a-f]{6})$/i.exec(a), y = /^#([0-9a-f]{6})$/i.exec(b);
    if (!x || !y) return a;
    const m = parseInt(x[1], 16), n = parseInt(y[1], 16), ch = sh => Math.round(((m >> sh) & 255) * t + ((n >> sh) & 255) * (1 - t));
    return `rgb(${ch(16)},${ch(8)},${ch(0)})`;
  };
  const tone = () => ({
    ink: css("--ink"), muted: css("--muted"), line: css("--line"), hair: css("--hair"), panel: css("--panel"),
    accent: css("--accent"), up: css("--up"), down: css("--down"), mono: css("--mono"), sans: css("--sans"),
  });
  const live = [];  // every chart on the page, so a theme change or a resize redraws them all
  function mount(el, height, label, build) {
    if (!window.echarts) { el.innerHTML = '<p class="note">The charting library did not load, so this graphic is not drawn.</p>'; return null; }
    let host = el.querySelector(".ec");
    if (!host) { host = document.createElement("div"); host.className = "ec"; el.prepend(host); }
    host.style.height = height + "px";
    if (el.classList.contains("hero-chart")) host.style.margin = "0 auto"; // centred in the row, not left in a wide empty one
    host.setAttribute("role", "img");
    host.setAttribute("aria-label", label);
    let chart = echarts.getInstanceByDom(host) || echarts.init(host, null, { renderer: "svg" });
    const draw = () => chart.setOption(Object.assign({ animation: false, backgroundColor: "transparent" }, build(tone())), true);
    draw();
    if (!live.some(l => l.chart === chart)) live.push({ chart, draw });
    else live.find(l => l.chart === chart).draw = draw;
    return chart;
  }
  new MutationObserver(() => live.forEach(l => l.draw())).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  addEventListener("resize", () => live.forEach(l => l.chart.resize()));
  // a chart drawn inside a hidden tab has no width yet: measure again when a view is shown
  document.addEventListener("toggle", () => requestAnimationFrame(() => live.forEach(l => l.chart.resize())), true); // a chart inside a folded section is measured when it opens
  document.addEventListener("conviction:view", () => requestAnimationFrame(() => live.forEach(l => l.chart.resize())));

  // 1. The gauge: the honest call on a 0-100% dial, with the band the cheap fakes push it to.
  //    Low is the worst attack, high the mildest, the needle the call with no attack at all.
  function hero(el, d) {
    if (!el) return;
    const cert = (d.certificate || {}).companies || [];
    if (!cert.length) { el.innerHTML = ""; return; }
    const top = cert.slice().sort((a, b) => b.honest - a.honest)[0];
    const probs = (top.attacks || []).map(a => Number(a.probability)).filter(Number.isFinite);
    const lo = probs.length ? Math.min(...probs) : top.certified;
    const hi = probs.length ? Math.max(...probs) : top.honest;
    mount(el, 290, `Decision score for ${top.company}: ${pct(top.honest)} with a band from ${pct(lo)} to ${pct(hi)}`, c => ({
      series: [{
        type: "gauge", startAngle: 180, endAngle: 0, min: 0, max: 100, splitNumber: 4,
        center: ["50%", "56%"], radius: "100%",
        axisLine: { roundCap: false, lineStyle: { width: 16, color: hi > lo ? [[lo, c.hair], [hi, rgba(c.accent, 0.45)], [1, c.hair]] : [[1, c.hair]] } },
        progress: { show: false },
        pointer: { length: "78%", width: 5, itemStyle: { color: c.ink } },
        anchor: { show: true, size: 10, itemStyle: { color: c.ink } },
        axisTick: { show: false },
        splitLine: { length: 12, distance: -14, lineStyle: { color: c.line, width: 1 } },
        axisLabel: { distance: 20, color: c.muted, fontFamily: c.mono, fontSize: 11, formatter: v => v + "%" },
        title: { offsetCenter: [0, "58%"], color: c.ink, fontFamily: c.sans, fontWeight: 700, fontSize: 15 },
        detail: { offsetCenter: [0, "34%"], color: c.ink, fontFamily: c.mono, fontWeight: 700, fontSize: 26, formatter: () => pct(top.honest) },
        data: [{ value: top.honest * 100, name: top.company }],
      }],
      graphic: [{ type: "text", left: "center", top: "28%", style: { text: "chance it beats the index", fill: c.muted, font: `12px ${c.sans}` } }],
    }));
    let note = el.querySelector(".note");
    if (!note) { note = document.createElement("p"); note.className = "note"; el.appendChild(note); }
    note.style.cssText = "max-width:62ch;margin-left:auto;margin-right:auto";
    note.textContent = `The pointer is ${top.company}'s chance it beats the index on the real feed. The band is the same name re-run against every cheap fake in the certificate: ` +
      `${pct(lo)} at the worst of them, ${pct(hi)} at the mildest, ${(top.fragility * 100).toFixed(2)} pt of fragility between the call and its worst case.`;
  }

  // 2. The scatter: one dot per past call the score made, the line the rate that actually landed.
  function dots(el, data, cal) {
    if (!el) return;
    if (!data || !data.points) {  // one fetch, then the same renderer runs again with the history
      if (!el.dataset.loading) {
        el.dataset.loading = "1";
        fetch("/calibration-points.json").then(r => (r.ok ? r.json() : null)).then(j => {
          delete el.dataset.loading;
          if (!j || !j.points) { el.innerHTML = '<p class="note">No per-call history on this run.</p>'; return; }
          window.CAL_POINTS = j; dots(el, j, cal);
        }).catch(() => { delete el.dataset.loading; el.innerHTML = '<p class="note">No per-call history on this run.</p>'; });
      }
      return;
    }
    const pts = data.points || [];
    const buckets = (cal && cal.reliability_buckets) || [];
    if (!pts.length) { el.innerHTML = '<p class="note">No per-call history on this run.</p>'; return; }
    const jitter = i => ((i * 2654435761) % 1000) / 1000 - 0.5; // deterministic, so a redraw is the same picture
    const rate = buckets.map(b => [parseInt(b.bucket, 10) / 100 + 0.1, Number(b.observed_rate), b.n]).sort((a, b) => a[0] - b[0]);
    mount(el, 280, `${pts.length} past calls, each a dot, with the rate that actually landed as the line`, c => ({
      grid: { left: 58, right: 52, top: 16, bottom: 46 },
      tooltip: { trigger: "item", confine: true, textStyle: { fontFamily: c.sans, fontSize: 12, color: c.ink }, backgroundColor: c.panel, borderColor: c.line,
        formatter: p => (p.seriesName === "rate" ? `${pct(p.value[0])} band: ${pct(p.value[1])} landed over ${p.value[2]} calls` : `Score gave ${pct(p.value[0])}: ${p.value[2] ? "beat" : "missed"}`) },
      xAxis: { type: "value", min: 0, max: 1, name: "probability the score gave the name", nameLocation: "middle", nameGap: 28,
        nameTextStyle: { color: c.muted, fontFamily: c.sans, fontSize: 11 }, axisLine: { lineStyle: { color: c.line } }, splitLine: { show: false },
        axisLabel: { color: c.muted, fontFamily: c.mono, fontSize: 11, formatter: v => Math.round(v * 100) + "%" }, interval: 0.5 },
      yAxis: { type: "value", min: -0.15, max: 1.15, interval: 1, axisLine: { show: false }, axisTick: { show: false }, splitLine: { show: false },
        axisLabel: { color: c.muted, fontFamily: c.sans, fontSize: 11, customValues: [0, 1], formatter: v => (v === 1 ? "beat" : "missed") } },
      series: [
        { name: "calls", type: "scatter", symbolSize: 5, itemStyle: { color: rgba(c.muted, 0.45) },
          data: pts.map(([p, o], i) => [p, o + jitter(i) * 0.18, o]),
          markLine: { silent: true, symbol: "none", lineStyle: { color: c.line, type: "dashed", width: 1 }, label: { formatter: "perfect", color: c.muted, fontFamily: c.sans, fontSize: 11, position: "end" },
            data: [[{ coord: [0, 0] }, { coord: [1, 1] }]] } },
        { name: "rate", type: "line", symbolSize: 9, itemStyle: { color: c.accent }, lineStyle: { color: c.accent, width: 2 }, data: rate,
          label: { show: true, position: "top", formatter: p => p.value[2], color: c.accent, fontFamily: c.mono, fontWeight: 700, fontSize: 10 } },
      ],
    }));
    const b = (cal && cal.brier) || {};
    let note = el.querySelector(".note");
    if (!note) { note = document.createElement("p"); note.className = "note"; el.appendChild(note); }
    note.textContent = `Each dot is one call the score made in the walk-forward history and whether that call came true: ` +
      `${pts.length} calls, ${pts.filter(p => p[1]).length} of them right. The line is the rate that actually landed in each band, ` +
      `and the number over each point is how many calls sit behind it. Brier ${b.calibrated == null ? "" : b.calibrated} calibrated ` +
      `against ${b.coin_flip_0_5} for a coin flip.`;
  }

  // 3. The map: the 25 names, tile area the documents behind the name, colour whether it cleared the edge.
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
    el.innerHTML = '<div class="map-wide"></div><ol class="map-list"></ol><p class="note map-legend"></p>';
    const wide = el.querySelector(".map-wide");
    mount(wide, 300, "Documents behind each of the 25 names, coloured by whether it cleared the edge", c => ({
      tooltip: { confine: true, textStyle: { fontFamily: c.sans, fontSize: 12, color: c.ink }, backgroundColor: c.panel, borderColor: c.line,
        formatter: p => `${esc(p.name)}: ${p.value} doc${p.value === 1 ? "" : "s"}${p.data.cleared ? ", in the book" : ""}${p.data.certified ? ", certified" : ""}` },
      series: [{
        type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false }, width: "100%", height: "100%", top: 0, left: 0, right: 0, bottom: 0,
        squareRatio: 1, itemStyle: { gapWidth: 2, borderColor: c.panel, borderWidth: 0 },
        label: { show: true, position: "insideTopLeft", color: c.ink, fontFamily: c.sans, fontWeight: 600, fontSize: 11, padding: [4, 5],
          formatter: p => `{n|${p.name}}\n{d|${p.value} doc${p.value === 1 ? "" : "s"}}`,
          rich: { n: { fontFamily: c.sans, fontWeight: 700, fontSize: 12, color: c.ink, lineHeight: 16 }, d: { fontFamily: c.mono, fontSize: 10, color: c.muted, lineHeight: 14 } } },
        data: items.map(i => ({
          name: i.company, value: i.value, cleared: i.cleared, certified: i.certified,
          itemStyle: { color: mix(i.cleared ? c.up : c.down, c.panel, i.cleared ? 0.22 : 0.14), borderColor: c.accent, borderWidth: i.certified ? 2 : 0 },
        })),
      }],
    }));
    el.querySelector(".map-list").innerHTML = items.slice().sort((a, b) => b.value - a.value).map(i =>
      `<li><b>${esc(i.company)}</b> <span class="mono">${i.value}</span>${i.cleared ? " · in the book" : ""}${i.certified ? " · certified" : ""}</li>`).join("");
    el.querySelector(".map-legend").innerHTML = '<span class="k in"></span> cleared the edge, in the book ' +
      '<span class="k out"></span> below the edge, cash <span class="k mark"></span> certified under attack (outlined). ' +
      'Tile area is the documents that name got a verified quote into.';
  }

  window.Charts = { hero, dots, map };
})();
