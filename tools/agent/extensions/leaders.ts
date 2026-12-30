import { referenceIndex } from "./references.ts";
import { runtime } from "../runtime.mjs";
import { tools, date } from "./contracts.ts";
import { registerSiliconFlow } from "../providers/siliconflow.ts";
import { execFile } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { Type } from "@earendil-works/pi-ai";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const root = fileURLToPath(new URL("../../../", import.meta.url));
const local = resolve(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const python = process.env.LEADER_PYTHON || (existsSync(local) ? local : "python");
export default function leaders(pi: ExtensionAPI) {
  registerSiliconFlow(pi);
  const guide = process.env.LEADER_SKILLS ?? ["research-report", "leader-analysis", "practical-experience"].map(name => readFileSync(resolve(root, "skills", name, "SKILL.md"), "utf8")).join("\n\n");
  const index=referenceIndex();
  pi.on("before_agent_start", async event => {
    index.reset();
    return {
    systemPrompt: event.systemPrompt + "\n根据本轮需求选用以下技能，自主决定研究方法和呈现方式。\n" + guide +
      "\n工具结果中的 references 是本轮来源索引。具体事实句末用对应的 [编号] 标注，如 [1][2]，表格可在表后注明。网页保留文件名和披露日期。只用本轮实际返回且直接支持该事实的编号，不沿用历史编号，不给推测编造引用。"
    };
  });
  for (const [name, description, fields] of tools) {
    if (name === "search_metaso" && process.env.LEADER_SEARCH === "0") continue;
    pi.registerTool({
      name, label:name, description,
      parameters: Type.Object({
        day:Type.Optional(date), limit:Type.Optional(Type.Integer({minimum:1, maximum:600})), ...fields
      }, {additionalProperties:false}),
      async execute(_id, params, signal) {
        if (name === "search_metaso" && process.env.LEADER_DAY && params.day && params.day > process.env.LEADER_DAY)
          throw new Error("搜索日期超出研究截止日");
        const text = await new Promise<string>((accept, reject) => {
          const child = execFile(python, ["-X","utf8","-m","tools",name],
            {cwd:root,signal,timeout:runtime.tool_timeout_seconds*1000,maxBuffer:8*1024*1024,windowsHide:true},
            (err, stdout, stderr) => {
              if (err) reject(new Error(stderr.slice(-900) || err.message));
              else accept(stdout.trim());
            });
          child.stdin?.on("error",reject);
          const input = name === "search_metaso" ? {...params, offline:false, day:params.day || process.env.LEADER_DAY || undefined} : {...params, offline:true};
          child.stdin?.end(JSON.stringify(input));
        });
        const details=JSON.parse(text);
        const references=index.collect(name,params,details);
        if(references.length)details.references=references;
        return {content:[{type:"text",text:references.length?JSON.stringify(details):text}],details};
      }
    });
  }
}
