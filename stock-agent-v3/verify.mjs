import assert from "node:assert/strict";
import { discoverAndLoadExtensions, loadSkills } from "@earendil-works/pi-coding-agent";

const cwd = process.cwd();
const agentDir = cwd + "/.test-pi";
const resources = await discoverAndLoadExtensions([], cwd, agentDir);
assert.deepEqual(resources.errors, []);
const { skills } = loadSkills({ cwd, agentDir, skillPaths: [], includeDefaults: true });
assert(skills.some(s => s.name === "leader-analysis"));
const ext = resources.extensions.find(e => e.tools.has("run_backtest"));
assert.equal(ext.tools.size, 13);
assert(ext.tools.has("search_metaso"));
const result = await ext.tools.get("get_history_kline").definition.execute("test", {
  offline: true, codes: ["sh000001"], start: "2026-12-21", day: "2026-12-25"
});
assert.equal(result.details.data.sh000001.length, 5);
assert.equal(result.details.sources[0].cached_rows, 5);
const codes = ["600519"];
const cases = {
  get_realtime_quotes: {codes},
  get_sector_stocks: {},
  calculate_ta_indicators: {codes},
  get_financial_metrics: {codes},
  get_money_flow: {codes},
  track_market_hotspots: {},
  analyze_limit_up: {},
  multi_factor_screening: {codes},
  run_backtest: {codes, strategy:"macd"},
  risk_filter: {codes},
};
for (const [name, params] of Object.entries(cases)) {
  const { details } = await ext.tools.get(name).definition.execute("test", {
    offline:true, day:"2026-12-25", limit:2, ...params
  });
  assert(details.data);
  console.log(name, details.sources.length);
}
// Keep the integration check read-only for the user's review history.
const review = ext.tools.get("trade_review").definition;
assert(review.parameters.required.includes("trades"));
await assert.rejects(review.execute("test", { offline:true, trades:[
  {code:"600519", buy_day:"2026-12-25", sell_day:"2026-12-21", buy:1, sell:1, qty:1}
]}), /交易日期/);
console.log("pi loaded leader-analysis and exercised all 12 tools.");
