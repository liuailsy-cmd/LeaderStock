import assert from "node:assert/strict";
import { discoverAndLoadExtensions, loadSkills } from "@earendil-works/pi-coding-agent";

import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { execFileSync } from "node:child_process";
const dir = mkdtempSync(tmpdir()+"/leader-replay-");
process.on("exit",()=>rmSync(dir,{recursive:true,force:true}));
process.env.LEADER_MARKET_DB = dir+"/market.sqlite";
execFileSync(process.env.LEADER_PYTHON || "python", ["-m","testscript.fixtures_market",process.env.LEADER_MARKET_DB]);
const cwd = process.cwd();
assert(import.meta.resolve("@earendil-works/pi-coding-agent").endsWith("/pi-main/packages/coding-agent/src/index.ts"));
const agentDir = dir + "/agent";
const resources = await discoverAndLoadExtensions(["tools/agent/extensions/leaders.ts"], cwd, agentDir);
assert.deepEqual(resources.errors, []);
const { skills } = loadSkills({ cwd, agentDir, skillPaths: [cwd+"/skills"], includeDefaults: false });
assert(skills.some(s => s.name === "leader-analysis"));
assert(skills.some(s => s.name === "research-report"));
assert(skills.some(s => s.name === "practical-experience"));
const ext = resources.extensions.find(e => e.tools.has("run_backtest"));
assert.equal(ext.tools.size, 9);
assert(ext.tools.has("search_metaso"));
const codes = ["600519"], start = "2020-12-21";
const cases = {
  get_data_catalog:{dataset:"quotes"}, get_trading_calendar:{start}, search_securities:{codes},
  query_data:{dataset:"limit_up"}, calculate_statistics:{values:[1,2,3]},
  calculate_indicators:{codes,start}, calculate_expression:{expression:"x+1",variables:{x:1}},
  run_backtest:{codes,start,signal:"close > 0"}
};
for (const [name, params] of Object.entries(cases)) {
  const { details } = await ext.tools.get(name).definition.execute("test", {
    day:"2020-12-25", limit:2, ...params
  });
  assert(details.success && details.data);
  assert.deepEqual(details.errors,[]);
  console.log(name, details.sources.length);
}
