import { readFileSync } from "node:fs";

// Managed workers inherit the validated settings of their Python parent.
// Direct pi extension launches use the same project file.
export const runtime = Object.freeze(JSON.parse(process.env.LEADER_RUNTIME_JSON ??
  readFileSync(new URL("./runtime.json", import.meta.url), "utf8").replace(/^\uFEFF/, "")));
