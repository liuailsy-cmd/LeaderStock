import { budgetTools } from "../../tool-budget.mjs";
import { execFile } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Type } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const root = fileURLToPath(new URL("../../", import.meta.url));
const local = resolve(root, "../.venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const python = process.env.LEADER_PYTHON || (existsSync(local) ? local : "python");
const date = Type.String({pattern:"^\\d{4}-\\d{2}-\\d{2}$"});
const code = Type.String({pattern:"^[034689][0-9]{5}$"});
const list = (item = code) => Type.Array(item, {minItems:1, maxItems:30, uniqueItems:true});
const codes = list();
const history = {
  codes: list(Type.String({pattern:"^([034689][0-9]{5}|sh000001|sz399001|sz399006|sh000300)$"})),
  start: Type.Optional(date)
};
const period = Type.Optional(Type.String({enum:["day","week","month"]}));
const report = Type.Optional(Type.String({pattern:"^[0-9]{4}(0331|0630|0930|1231)$",description:"报告期 YYYYMMDD"}));
const weight = Type.Optional(Type.Number({minimum:0}));
const tools = [
  ["search_metaso","秘塔网页检索。仅传公开关键词，day 过滤晚于研究日和日期未知的结果，返回来源链接。",{query:Type.String({minLength:1,maxLength:180})}],
  ["get_realtime_quotes","实时行情。指定 day 或离线时只返回全市场收盘快照和涨跌家数。", {codes:Type.Optional(codes)}],
  ["get_history_kline","不复权 OHLCV，start 至 day，默认一年，最多两年。", {...history, period}],
  ["get_sector_stocks","行业强度、概念列表，或按 sector 精确查成分。概念仅最新。", {
    kind:Type.Optional(Type.String({enum:["industry","concept"]})), sector:Type.Optional(Type.String()),
    offset:Type.Optional(Type.Integer({minimum:0}))}],
  ["calculate_ta_indicators","批量 MA、MACD、RSI、BOLL、放量突破，复用日线。", {...history, period}],
  ["get_financial_metrics","报告期 ROE、净利润增速和营收，按公告日过滤。",{codes,report}],
  ["get_money_flow","个股主力、大单、龙虎榜、机构及市场北向历史。",{codes}],
  ["track_market_hotspots","最新财经新闻、政策报道、微博热股和高频词。",{}],
  ["analyze_limit_up","指定收盘日涨停、炸板、连板高度及封板率。",{}],
  ["multi_factor_screening","全市场或指定池百分位排名。默认涨幅40、财务30、主力30，权重缺项按零。",{
    codes:Type.Optional(codes), report, min_roe:Type.Optional(Type.Number()),
    weights:Type.Optional(Type.Object({technical:weight, financial:weight, flow:weight},{additionalProperties:false}))}],
  ["run_backtest","逐股日线回测，次日开盘买入，再次日开盘退出。首板需最近30日内区间。",{
    ...history, strategy:Type.Optional(Type.String({enum:["breakout","first_limit","macd"]})),
    cost_bps:Type.Optional(Type.Number({minimum:0,maximum:9999}))}],
  ["risk_filter","ST、退市、预亏、减持与问询等公告检查。unknown 不得视作通过。",{codes}],
  ["trade_review","归档用户真实成交，分解市场、相对收益和执行费用，返回历史复盘。",{
    trades:Type.Array(Type.Object({code,buy_day:date,sell_day:date,buy:Type.Number({exclusiveMinimum:0}),
      sell:Type.Number({exclusiveMinimum:0}),qty:Type.Integer({minimum:1}),fees:weight},{additionalProperties:false}),
      {minItems:1,maxItems:20})}]
] as const;

export default function leaders(pi: ExtensionAPI) {
  pi.on("context", async event => ({messages:budgetTools(event.messages)}));
  const id = process.env.SILICONFLOW_MODEL;
  const baseUrl = process.env.SILICONFLOW_BASE_URL || "https://api.siliconflow.cn/v1";
  if (id && process.env.SILICONFLOW_API_KEY && ["https://api.siliconflow.cn/v1","https://api.siliconflow.com/v1"].includes(baseUrl)) {
    pi.registerProvider("siliconflow", {
      name:"硅基流动", baseUrl, api:"openai-completions", apiKey:"$SILICONFLOW_API_KEY",
      models:[{id, name:id, input:["text"], reasoning:false, contextWindow:65536, maxTokens:4096,
        cost:{input:0,output:0,cacheRead:0,cacheWrite:0},
        compat:{supportsStore:false, supportsDeveloperRole:false, supportsReasoningEffort:false}}]
    });
    pi.on("before_provider_request", (event,ctx) => {
      if (ctx.model?.provider==="siliconflow" && id.startsWith("deepseek-ai/DeepSeek-V4") && event.payload && typeof event.payload==="object")
        return {...event.payload,enable_thinking:false};
    });
  }
  const guide = process.env.LEADER_SKILLS ?? readFileSync(resolve(root, ".pi/skills/leader-analysis/SKILL.md"), "utf8");
  pi.on("before_agent_start", async event => ({
    systemPrompt: event.systemPrompt + "\n仅对 A 股龙头研究、筛选、回测及复盘执行以下 Skill。\n" + guide
  }));
  for (const [name, description, fields] of tools) {
    if (name === "search_metaso" && process.env.LEADER_SEARCH === "0") continue;
    pi.registerTool({
      name, label:name, description,
      parameters: Type.Object({
        offline:Type.Optional(Type.Boolean({description:"只读本地行情，不请求上游"})),
        day:Type.Optional(date), limit:Type.Optional(Type.Integer({minimum:1, maximum:600})), ...fields
      }, {additionalProperties:false}),
      async execute(_id, params, signal) {
        const text = await new Promise<string>((accept, reject) => {
          const child = execFile(python, ["-X","utf8","engine.py",name],
            {cwd:root,signal,timeout:180000,maxBuffer:8*1024*1024,windowsHide:true},
            (err, stdout, stderr) => {
              if (err) reject(new Error(stderr.slice(-900) || err.message));
              else accept(stdout.trim());
            });
          child.stdin?.on("error",reject);
          const webSearch = name==="search_metaso" && process.env.LEADER_SEARCH==="1";
          const input = webSearch ? {...params,offline:false,day:process.env.LEADER_DAY || params.day}
            : process.env.LEADER_WEB_OFFLINE === "1" ? {...params, offline:true} : params;
          child.stdin?.end(JSON.stringify(input));
        });
        return {content:[{type:"text",text}], details:JSON.parse(text)};
      }
    });
  }
}
