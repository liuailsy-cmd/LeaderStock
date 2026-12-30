import { runtime } from "../runtime.mjs";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export function registerSiliconFlow(pi: ExtensionAPI) {
  const id = process.env.SILICONFLOW_MODEL;
  const baseUrl = process.env.SILICONFLOW_BASE_URL || "https://api.siliconflow.cn/v1";
  if (id && process.env.SILICONFLOW_API_KEY && ["https://api.siliconflow.cn/v1","https://api.siliconflow.com/v1"].includes(baseUrl)) {
    pi.registerProvider("siliconflow", {
      name:"硅基流动", baseUrl, api:"openai-completions", apiKey:"$SILICONFLOW_API_KEY",
      models:[{id, name:id, input:["text"], reasoning:true, contextWindow:runtime.context_window_tokens, maxTokens:runtime.max_output_tokens,
        cost:{input:0,output:0,cacheRead:0,cacheWrite:0},
        compat:{supportsStore:false, supportsDeveloperRole:false, supportsReasoningEffort:true}}]
    });
    pi.on("before_provider_request", (event,ctx) => {
      if (ctx.model?.provider==="siliconflow" && id.startsWith("deepseek-ai/DeepSeek-V4") && event.payload && typeof event.payload==="object")
        return {...event.payload,enable_thinking:runtime.thinking_level!=="off"};
    });
  }
}
