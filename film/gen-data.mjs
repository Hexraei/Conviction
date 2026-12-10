// Pulls every figure in the film from the repo's own run, and fails if the approved copy no longer matches it.
import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";

const load = (name) => JSON.parse(readFileSync(new URL(`../outputs/live/${name}.json`, import.meta.url)));
const forecast = load("forecast");
const portfolio = load("portfolio");
const citations = load("citations");
const manipulation = load("manipulation");

const probs = Object.fromEntries(forecast.forecasts.map((f) => [f.company, f.probability]));
const weights = Object.fromEntries(portfolio.holdings.map((h) => [h.company, (h.weight * 100).toFixed(1)]));
const baseRate = forecast.calibration.base_rate;
const verdicts = manipulation.cases.map((c) => c.verdict);
const count = (v) => verdicts.filter((x) => x === v).length;

assert.equal(forecast.as_of, "2026-12-08");
assert.equal(Object.keys(probs).length, 25);
assert.equal(Object.keys(weights).length, 10);
assert.equal(forecast.calibration.brier.calibrated, 0.2675);
assert.equal(citations.counts.verified, 340);
assert.equal(citations.counts.blocked, 0);
assert.equal((portfolio.invested_weight * 100).toFixed(1), "57.6");
assert.equal((portfolio.cash_weight * 100).toFixed(1), "42.4");
assert.deepEqual(
  Object.entries(probs).sort((a, b) => b[1] - a[1]).filter(([c]) => weights[c]).map(([c]) => weights[c]),
  ["8.0", "7.0", "7.0", "6.8", "7.0", "5.4", "4.2", "4.8", "3.0", "4.4"],
);
assert.equal(manipulation.corpus.documents, 3231);
assert.equal(verdicts.length, 29);
assert.deepEqual(["caught", "cleaned", "flagged", "clean", "missed"].map(count), [18, 1, 3, 6, 1]);
assert.equal(manipulation.detectors.reduce((t, d) => t + d.false_alarms, 0), 8);
for (const [passage, quote] of [
  ["SBIN-NSE-18#p7", "SME Advances grew by 21.02% YoY"],
  ["SBIN-NSE-18#p5", "Operating Profit for Q3FY26 up by 39.54% YoY to ₹32,862 crores."],
]) {
  assert.ok(citations.verified.some((c) => c.passage_id === passage && c.quote.includes(quote)), passage);
}

writeFileSync(
  new URL("./src/data.json", import.meta.url),
  JSON.stringify({ probs, weights, baseRate, edge: 0.03, verdicts }, null, 1) + "\n",
);
