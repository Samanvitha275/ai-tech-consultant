import Anthropic from "@anthropic-ai/sdk";
import { z } from "zod";
export const FAST = process.env.MODEL_FAST ?? "claude-haiku-5-5";
export const STRONG = process.env.MODEL_STRONG ?? "claude-sonnet-5-5";
const PRICES: Record<string,[number,number]> = JSON.parse(process.env.PRICES_USD_PER_MTOK || "{}");
let client: Anthropic | undefined;
export interface Usage { model: string; inTok: number; outTok: number; ms: number; costUsd: number | null }
export const sumUsage = (u: Usage[]) => ({ ms: u.reduce((a,b)=>a+b.ms,0), inTok: u.reduce((a,b)=>a+b.inTok,0), outTok: u.reduce((a,b)=>a+b.outTok,0),
  costUsd: u.some(x=>x.costUsd===null) ? null : u.reduce((a,b)=>a+(b.costUsd??0),0) });
export async function complete(model: string, system: string, user: string, maxTokens = 1200): Promise<{ text: string; usage: Usage }> {
  client ??= new Anthropic({ maxRetries: 3, timeout: 60_000 });
  const t = Date.now();
  const r = await client.messages.create({ model, max_tokens: maxTokens, system, messages: [{ role: "user", content: user }] });
  const text = r.content.map(b => (b.type === "text" ? b.text : "")).join("");
  const p = PRICES[model];
  return { text, usage: { model, inTok: r.usage.input_tokens, outTok: r.usage.output_tokens, ms: Date.now()-t,
    costUsd: p ? (r.usage.input_tokens*p[0] + r.usage.output_tokens*p[1]) / 1e6 : null } };
}
export function parseJson<T>(text: string, schema: z.ZodType<T, z.ZodTypeDef, unknown>): T {
  const m = text.match(/\{[\s\S]*\}/);
  if (!m) throw new Error("no JSON in model output");
  return schema.parse(JSON.parse(m[0]));
}
export async function completeJson<T>(model: string, system: string, user: string, schema: z.ZodType<T, z.ZodTypeDef, unknown>, maxTokens = 1200) {
  const usages: Usage[] = [];
  let lastErr = "";
  for (let i = 0; i < 2; i++) {
    const { text, usage } = await complete(model, system, i ? `${user}\n\nYour previous output was invalid (${lastErr}). Return ONLY valid JSON.` : user, maxTokens);
    usages.push(usage);
    try { return { value: parseJson(text, schema), usages }; } catch (e) { lastErr = String(e).slice(0, 200); }
  }
  throw new Error(`invalid model JSON after retry: ${lastErr}`);
}
