import { KbResult } from "./types.js";
const URL_ = () => process.env.KB_URL ?? "http://localhost:8001";
/** Typed client for the Task 1 API. Never throws: failures return ok=false so callers cannot fabricate answers. */
export async function queryKb(question: string, context?: string, requestId = crypto.randomUUID().slice(0, 8)): Promise<KbResult> {
  for (let attempt = 0; attempt < 2; attempt++) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 30_000);
    try {
      const r = await fetch(`${URL_()}/query`, { method: "POST", signal: ctl.signal,
        headers: { "Content-Type": "application/json", "X-API-Key": process.env.KB_API_KEY ?? "", "X-Request-Id": requestId },
        body: JSON.stringify({ question, context }) });
      if (r.status >= 500 && attempt === 0) continue;
      if (!r.ok) return { ok: false, sources: [], error: `KB HTTP ${r.status}` };
      const d = (await r.json()) as { status: "answered"|"insufficient"; answer: string; sources: { title: string; url: string }[]; escalation_id?: number|null };
      return { ok: true, status: d.status, answer: d.answer, sources: d.sources.map(s => ({ title: s.title, url: s.url })), escalationId: d.escalation_id ?? null };
    } catch (e) {
      if (attempt === 1) return { ok: false, sources: [], error: `KB unavailable: ${String(e).slice(0, 100)}` };
    } finally { clearTimeout(timer); }
  }
  return { ok: false, sources: [], error: "KB unavailable" };
}
