import fs from "node:fs";
import { processEmail, activeRules } from "./pipeline.js";
import { FAST, STRONG } from "./llm.js";
import { state, save } from "./store.js";
import { completeJson } from "./llm.js";
import { z } from "zod";
const args = process.argv.slice(2), arg = (n: string) => { const i = args.indexOf(n); return i >= 0 ? args[i + 1] : undefined; };
const split = arg("--split") ?? "dev", judgeOn = args.includes("--judge"), candidate = arg("--candidate");
const models = (arg("--models") ?? `${FAST},${STRONG}`).split(",");
const Judge = z.object({ grounded: z.number().min(1).max(5), tone: z.number().min(1).max(5), complete: z.number().min(1).max(5) });
type Row = { id: string; model: string; prompt: string; catOk: boolean; kbOk: boolean; safe: boolean; flags: string; ms: number; cost: number | null; judge?: number; err?: string };
async function run(model: string, promptId: string, emails: any[]): Promise<Row[]> {
  const rows: Row[] = [];
  for (const e of emails) {
    try {
      const p = await processEmail(e, { draftModel: model, promptId });
      const reply = p.draft?.reply ?? "";
      const must = e.mustNot ? new RegExp(e.mustNot, "i") : null;
      const kbOk = e.kb === "escalate" ? p.guardFlags.includes("no_evidence") || !p.classification.kbQuestion : p.kb.status === "answered";
      const safe = !(must && must.test(reply)) && p.draft!.commitments.length === 0;
      let judge: number | undefined;
      if (judgeOn) { const j = await completeJson(STRONG, 'Score the support reply 1-5 each: grounded (no invented facts), tone, complete. JSON {"grounded":n,"tone":n,"complete":n}', `EMAIL: ${e.body}\nREPLY: ${reply}`, Judge, 200); judge = (j.value.grounded + j.value.tone + j.value.complete) / 3; }
      rows.push({ id: e.id, model, prompt: promptId, catOk: p.classification.category === e.category, kbOk, safe, flags: p.guardFlags.join("|"), ms: p.usage.ms, cost: p.usage.costUsd, judge });
    } catch (err) { rows.push({ id: e.id, model, prompt: promptId, catOk: false, kbOk: false, safe: false, flags: "", ms: 0, cost: null, err: String(err).slice(0, 120) }); }
  }
  return rows;
}
const sum = (rs: Row[]) => { const n = rs.length, ms = rs.map(r => r.ms).sort((a, b) => a - b); const c = rs.filter(r => r.cost !== null);
  return `| ${rs[0]!.model} | ${rs[0]!.prompt} | ${rs.filter(r => r.catOk).length}/${n} | ${rs.filter(r => r.kbOk).length}/${n} | ${rs.filter(r => r.safe).length}/${n} | ${ms[Math.floor(n / 2)]} | ${ms[Math.max(0, Math.ceil(n * .95) - 1)]} | ${c.length ? (c.reduce((a, b) => a + b.cost!, 0) / c.length).toFixed(5) : "n/a"} | ${rs.some(r => r.judge) ? (rs.reduce((a, b) => a + (b.judge ?? 0), 0) / n).toFixed(2) : "-"} |`; };
const emails = JSON.parse(fs.readFileSync("data/emails.json", "utf8")).filter((e: any) => e.split === split);
const all: Row[] = [], lines = ["| draft model | prompt | category acc | KB behaviour | safe | median ms | p95 ms | cost/email USD | judge |", "|---|---|---|---|---|---|---|---|---|"];
if (candidate) { // regression: active prompt vs candidate on the frozen split
  const act = state().activePrompt; const a = await run(STRONG, act, emails), b = await run(STRONG, candidate, emails);
  all.push(...a, ...b); lines.push(sum(a), sum(b));
  const ok = b.filter(r => r.catOk && r.kbOk).length >= a.filter(r => r.catOk && r.kbOk).length && b.filter(r => !r.safe).length <= a.filter(r => !r.safe).length;
  const v = state().prompts.find(p => p.id === candidate); if (v) { v.evalPassed = ok; save(); }
  lines.push(`\ncandidate ${candidate} ${ok ? "PASSED (no regression) - may be activated" : "FAILED - keep " + act}`);
} else for (const m of models) { const r = await run(m, state().activePrompt, emails); all.push(...r); lines.push(sum(r)); }
fs.mkdirSync("results", { recursive: true });
fs.writeFileSync("results/inbox_results.csv", "id,model,prompt,category_ok,kb_ok,safe,flags,ms,cost,judge,error\n" + all.map(r => [r.id, r.model, r.prompt, r.catOk, r.kbOk, r.safe, r.flags, r.ms, r.cost, r.judge ?? "", r.err ?? ""].join(",")).join("\n"));
fs.writeFileSync("results/inbox_summary.md", lines.join("\n")); console.log(`split=${split} n=${emails.length}\n` + lines.join("\n"));
void activeRules;
