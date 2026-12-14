import express from "express";
import { state, save, catState, Interaction } from "./store.js";
import { processEmail } from "./pipeline.js";
import { recordOutcome, unchanged, canEnable, STREAK_TARGET } from "./autonomy.js";
import { proposeRules } from "./learn.js";
import { EmailRec } from "./types.js";

const app = express();
app.use(express.json({ limit: "200kb" }));
app.use(express.static("public"));
const AUDIT_RATE = Number(process.env.AUDIT_RATE ?? 0.2);

function send(e: EmailRec, text: string, by: "human" | "auto") {
  const s = state();
  if (s.outbox.some(o => o.emailId === e.id)) return false; // idempotent: no duplicate sends on retry
  s.outbox.push({ emailId: e.id, text, at: new Date().toISOString(), by }); // SIMULATED delivery
  e.status = "sent"; e.finalText = text; e.sentAt = new Date().toISOString(); e.sentBy = by; return true;
}
function log(e: EmailRec, action: string, final: string, reason?: string) {
  const p = e.processed!, draft = p.draft?.reply ?? "";
  const i: Interaction = { emailId: e.id, category: p.classification.category, draft, final, action, reason, unchanged: unchanged(draft, final), promptVersion: p.promptVersion, models: p.models, at: new Date().toISOString() };
  state().interactions.push(i); return i;
}
const wrap = (f: express.RequestHandler): express.RequestHandler => (req, res, next) => Promise.resolve(f(req, res, next)).catch(err => res.status(500).json({ error: String(err).slice(0, 300) }));

app.get("/api/emails", (_q, r) => r.json(Object.values(state().emails).map(e => ({ id: e.id, subject: e.subject, status: e.status, category: e.processed?.classification.category, flags: e.processed?.guardFlags, split: e.split }))));
app.get("/api/emails/:id", (q, r) => { const e = state().emails[q.params.id!]; e ? r.json(e) : r.status(404).json({ error: "not found" }); });
app.post("/api/emails", (q, r) => { // ingest a new email
  const { subject, body, from } = q.body ?? {}; if (typeof subject !== "string" || typeof body !== "string" || !body.trim()) return void r.status(400).json({ error: "subject and body required" });
  const id = `N${Date.now()}`; state().emails[id] = { id, from: String(from ?? "unknown@example.com"), subject, body, status: "new" }; save(); r.json({ id });
});
app.post("/api/emails/:id/process", wrap(async (q, r) => {
  const e = state().emails[q.params.id!]; if (!e) return void r.status(404).json({ error: "not found" });
  if (e.status === "sent") return void r.status(409).json({ error: "already sent" });
  e.processed = await processEmail(e); e.status = "drafted";
  const p = e.processed, cat = p.classification.category, cs = catState(cat);
  if (cs.enabled && p.autoSendEligible && p.draft) {
    if (Math.random() < AUDIT_RATE) { e.processed.guardFlags.push("audit_sample"); } // a human still reviews a random sample
    else { send(e, p.draft.reply, "auto"); state().audit.push({ emailId: e.id, at: new Date().toISOString(), event: "auto_sent" }); }
  }
  save(); r.json(e);
}));
app.post("/api/emails/:id/review", wrap(async (q, r) => {
  const e = state().emails[q.params.id!]; if (!e?.processed) return void r.status(404).json({ error: "not processed" });
  const { action, finalText, reason } = q.body ?? {};
  const draft = e.processed.draft?.reply ?? "";
  const cat = e.processed.classification.category, audited = e.processed.guardFlags.includes("audit_sample");
  let final = "";
  if (action === "approve") final = draft;
  else if (action === "edit" || action === "reject") { if (typeof finalText !== "string" || !finalText.trim()) return void r.status(400).json({ error: "finalText required" }); final = finalText; }
  else if (action === "escalate") { e.status = "escalated"; log(e, "escalate", "", reason); catState(cat); state().categories[cat] = recordOutcome(catState(cat), cat, { unchanged: false, clean: false, audited }); save(); return void r.json(e); }
  else return void r.status(400).json({ error: "action must be approve|edit|reject|escalate" });
  if (!send(e, final, "human")) return void r.status(409).json({ error: "already sent" });
  const i = log(e, action, final, reason);
  const clean = e.processed.guardFlags.filter(f => f !== "audit_sample").length === 0 && e.processed.kb.status === "answered";
  state().categories[cat] = recordOutcome(catState(cat), cat, { unchanged: i.unchanged && action === "approve", clean, audited });
  save(); r.json(e);
}));
app.get("/api/autonomy", (_q, r) => r.json({ target: STREAK_TARGET, categories: state().categories }));
app.post("/api/autonomy/:cat/enable", (q, r) => {
  const cat = q.params.cat as any, cs = catState(cat);
  if (!canEnable(cs, cat)) return void r.status(403).json({ error: `not eligible (streak ${cs.streak}/${STREAK_TARGET}, or category never allowed)` });
  cs.enabled = true; cs.reason = undefined; save(); r.json(cs);
});
app.post("/api/autonomy/:cat/disable", (q, r) => { const cs = catState(q.params.cat as any); cs.enabled = false; cs.reason = "manually disabled"; save(); r.json(cs); });
app.get("/api/prompts", (_q, r) => r.json({ active: state().activePrompt, versions: state().prompts }));
app.post("/api/learn", wrap(async (_q, r) => r.json(await proposeRules())));
app.post("/api/prompts/:id/activate", (q, r) => {
  const s = state(), v = s.prompts.find(p => p.id === q.params.id); if (!v) return void r.status(404).json({ error: "no such version" });
  if (!v.evalPassed && q.query.force !== "1") return void r.status(403).json({ error: "candidate has not passed regression eval (npm run eval -- --candidate " + v.id + ")" });
  s.activePrompt = v.id; save(); r.json({ active: v.id }); // rollback = activate an older id
});
app.get("/api/outbox", (_q, r) => r.json(state().outbox));
const port = Number(process.env.PORT ?? 8002);
if (process.env.NODE_ENV !== "test") app.listen(port, () => console.log(`Inbox Agent on :${port}`));
export { app };
