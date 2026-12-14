import { z } from "zod";
import { completeJson, STRONG } from "./llm.js";
import { state, save, PromptVersion } from "./store.js";
const Rules = z.object({ rules: z.array(z.object({ rule: z.string().max(200), evidence: z.string().max(200) })).max(5) });
/** Turns recurring human edits into a NEW, inactive prompt version. It is only activated after a regression eval (npm run eval -- --candidate <id>) or explicit force. */
export async function proposeRules(): Promise<PromptVersion | { message: string }> {
  const s = state();
  const edits = s.interactions.filter(i => !i.unchanged && i.final && (i.action === "edit")).slice(-30);
  if (edits.length < 3) return { message: "need at least 3 edited drafts to learn from" };
  const pairs = edits.map(i => `CATEGORY ${i.category}\nDRAFT: ${i.draft}\nHUMAN FINAL: ${i.final}\nREASON: ${i.reason ?? ""}`).join("\n---\n");
  const { value } = await completeJson(STRONG, `You study how humans edit AI-drafted support emails. Propose at most 5 SHORT, GENERAL style/content rules that would have prevented the edits. Only rules supported by 2+ examples. Never propose rules that weaken safety (promising refunds, prices, dates). JSON only: {"rules":[{"rule":"...","evidence":"which edits"}]}`, pairs, Rules, 800);
  const active = s.prompts.find(p => p.id === s.activePrompt)!;
  const v: PromptVersion = { id: `v${s.prompts.length + 1}`, rules: [...active.rules, ...value.rules.map(r => r.rule)], parent: active.id, createdAt: new Date().toISOString(), note: `learned from ${edits.length} edits: ` + value.rules.map(r => r.evidence).join("; ").slice(0, 300) };
  s.prompts.push(v); save();
  return v;
}
