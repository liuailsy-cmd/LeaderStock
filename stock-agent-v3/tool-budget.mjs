// Project only the model-facing messages. Keep original tool details for audit.
export function budgetTools(messages) {
  let left = 18000;
  return messages.slice().reverse().map(m => {
    if (m.role !== "toolResult") return m;
    const text = m.content.filter(b=>b.type==="text").map(b=>b.text).join("\n");
    const raw = Buffer.from(text);
    const budget = Math.min(left, 9000);
    if (raw.length <= budget) {
      left -= raw.length;
      return m;
    }
    const n = Math.max(0,Math.floor((budget-120)/2));
    const excerpt = n ? raw.subarray(0,n).toString()+"…[节选，非完整数据，请缩小范围复查]…"+raw.subarray(-n).toString() : "[旧结果省略]";
    left = Math.max(0,left-Buffer.byteLength(excerpt));
    return {...m,content:[{type:"text",text:excerpt}]};
  }).reverse();
}
