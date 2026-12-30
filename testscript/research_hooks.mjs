import assert from "node:assert/strict";
import { createHooks } from "../tools/agent/hooks.mjs";
const events=[], handlers={};
const hooks=createHooks(e=>events.push(e));
hooks.install({on:(key,fn)=>handlers[key]=fn,registerTool(){}});
async function begin(question,mode){
 process.env.LEADER_SEARCH_MODE=mode;
 hooks.begin(true,question);
 await handlers.before_agent_start({systemPrompt:""});
}
async function decide(kind,allow){
 await new Promise(setImmediate);
 assert.equal(events.length,1);
 assert.equal(events.shift().kind,kind);
 hooks.resolve({allow});
}
const search=query=>handlers.tool_call({toolName:"search_metaso",input:{query}});
const read=code=>handlers.tool_call({toolName:"query_data",input:{codes:[code]}});
await begin("只分析600519","allow");
assert.equal(await read("600519"),undefined);
assert.equal(await search("600519 业绩"),undefined);
const comparison=read("000001");
await decide("scope",false);
assert.equal((await comparison).block,true);
assert.equal((await read("000001")).block,true);
await begin("仅看600519","allow");
const other=read("000001");
await decide("scope",true);
assert.equal(await other,undefined);
assert.equal(await read("000001"),undefined);
await begin("联网先问我","ask");
const both=Promise.all([search("A 股"),search("公告")]);
await decide("search",true);
assert.deepEqual(await both,[undefined,undefined]);
await begin("联网先问我","ask");
const again=search("公告");
await decide("search",false);
assert.equal((await again).block,true);
assert.equal((await search("公开年报")).block,true);
await begin("只用本地","deny");
assert.equal((await search("公告")).block,true);
await begin("龙头报告","allow");
assert.equal((await search("我的持仓")).block,true);
assert.equal(events.length,0);
