// One worker owns one Web conversation. No global process settings cross profiles.
import { createInterface } from "node:readline";
import { Buffer } from "node:buffer";
import { createHooks } from "./hooks.mjs";
import { runtime } from "./runtime.mjs";
import { createAgentSession, DefaultResourceLoader, getAgentDir, SessionManager,
  SettingsManager } from "@earendil-works/pi-coding-agent";


const send = event => process.stdout.write(JSON.stringify(event)+"\n");
const hooks = createHooks(send);
const cwd = process.cwd();
const agentDir = getAgentDir();
let session, manager, prefix, before;
let workspace = "", dirty = false, resolveWorkspace;
const bytes = () => Buffer.byteLength(JSON.stringify(session.messages));

// Dynamic evidence is for this request only. Do not append it
// to the native transcript on every turn.
function currentRequest(pi) {
  pi.on("context", async ({messages}) => {
    // Python has persisted the preceding tool events before it handles this request.
    if (dirty) {
      dirty = false;
      workspace = await new Promise(resolve => {
        resolveWorkspace = resolve;
        send({type:"workspace_request"});
      });
    }
    const index = messages.findLastIndex(m => m.role==="user");
    if (index < 0) return;
    const user = messages[index];
    const content = typeof user.content==="string" ? [{type:"text",text:user.content}] : user.content;
    return {messages:messages.with(index,{...user,content:[{type:"text",text:prefix+workspace+"\n本轮问题："},...content]})};
  });
}

async function init(entries) {
  manager = SessionManager.inMemory(cwd,undefined,entries);
  const defaults = SettingsManager.create(cwd,agentDir);
  const settingsManager = SettingsManager.inMemory({
    defaultProvider:defaults.getDefaultProvider(), defaultModel:defaults.getDefaultModel(),
    defaultThinkingLevel:defaults.getDefaultThinkingLevel(),retry:{enabled:runtime.sdk_retry_enabled},
    compaction:defaults.getCompactionSettings()
  });
  const resourceLoader = new DefaultResourceLoader({cwd,agentDir,settingsManager,
    noExtensions:true,noSkills:true,noContextFiles:true,noPromptTemplates:true,noThemes:true,
    additionalExtensionPaths:["tools/agent/extensions/leaders.ts"],extensionFactories:[currentRequest,hooks.install]});
  await resourceLoader.reload();
  const result = await createAgentSession({cwd,agentDir,settingsManager,resourceLoader,
    sessionManager:manager,noTools:"builtin"});
  session = result.session;
  if (result.extensionsResult.errors.length) throw Error("extension");
  await session.bindExtensions({});
  if (process.env.SILICONFLOW_API_KEY) {
    const model = session.modelRuntime.getModel("siliconflow",process.env.SILICONFLOW_MODEL);
    if (!model) throw Error("provider");
    await session.setModel(model);
    session.setThinkingLevel(runtime.thinking_level);
  }
  const tools = session.getActiveToolNames();
  if (!tools.includes("query_data") || tools.includes("trade_review")) throw Error("tools");
  session.subscribe(e => {
    if (e.type==="tool_execution_end") dirty = true;
    if (e.type==="compaction_start") before = bytes();
    if (e.type==="compaction_end") {
      send({type:e.type,result:!!e.result,before,after:bytes(),usage:e.result?.usage,
        tokensBefore:e.result?.tokensBefore,estimatedTokensAfter:e.result?.estimatedTokensAfter,trigger:e.reason,
        reason:e.aborted?"cancelled":e.result?null:"failed"});
    } else if (e.type==="message_update" && ["thinking_start","thinking_end"].includes(e.assistantMessageEvent?.type)) {
      send({type:e.assistantMessageEvent.type});
    } else if (e.type==="message_update" && e.assistantMessageEvent?.type==="text_delta") {
      send({type:"public_text",text:e.assistantMessageEvent.delta});
    } else if (["turn_start","tool_execution_start","tool_execution_end","message_end"].includes(e.type)) {
      send(e);
    }
  });
  send({type:"ready"});
}

async function run(req) {
  hooks.begin(req.interactive,req.goal);
  const active=session.getActiveToolNames().filter(n=>n!=="ask_research_user");
  if(req.interactive)active.push("ask_research_user");
  session.setActiveToolsByName(active);
  prefix = req.prefix;
  workspace = req.workspace || "";
  dirty = false;
  await session.prompt(req.question,{expandPromptTemplates:false});
  // Retain the SDK's branch, compactions and tool call IDs. Python commits this
  // checkpoint together with the public answer only after a complete response.
  send({type:"checkpoint",entries:[manager.getHeader(),...manager.getEntries()]});
}

let running = false;
const input = createInterface({input:process.stdin,crlfDelay:Infinity});
input.on("line",line=>{
  const req = JSON.parse(line);
  if (req.type==="interaction_reply") {hooks.resolve(req);return}
  if (req.type==="cancel") hooks.resolve({allow:false});
  if (req.type==="workspace" || req.type==="cancel") {
    resolveWorkspace?.(req.text || "");
    resolveWorkspace = undefined;
    if (req.type==="workspace") return;
  }
  if (req.type==="cancel") {
    session?.abortCompaction();
    session?.abortRetry();
    void session?.abort();
    return;
  }
  if (running) throw Error("concurrent prompt");
  running = true;
  const job = req.type==="init" ? init(req.entries) : run(req);
  job.catch(err=>{
    if (process.env.LEADER_SDK_DEBUG==="1") console.error(err);
    send({type:"failure",reason:req.type==="init"?"startup":"prompt"});
  }).finally(()=>{running=false});
});
input.on("close",()=>{session?.dispose();process.exit(0)});
