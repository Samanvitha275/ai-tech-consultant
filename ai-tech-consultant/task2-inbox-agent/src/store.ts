import fs from "node:fs";
import { Category, EmailRec } from "./types.js";
import { CatState, newState } from "./autonomy.js";
export interface PromptVersion { id: string; rules: string[]; parent: string | null; createdAt: string; note: string; evalPassed?: boolean }
export interface Interaction { emailId: string; category: Category; draft: string; final: string; action: string; reason?: string; unchanged: boolean; promptVersion: string; models: object; at: string }
export interface State { emails: Record<string, EmailRec>; categories: Partial<Record<Category, CatState>>; prompts: PromptVersion[]; activePrompt: string; interactions: Interaction[]; outbox: { emailId: string; text: string; at: string; by: string }[]; audit: object[] }
const FILE = process.env.STATE_FILE ?? "data/state.json";
let S: State | undefined;
export function state(): State {
  if (S) return S;
  if (fs.existsSync(FILE)) { S = JSON.parse(fs.readFileSync(FILE, "utf8")) as State; return S; }
  const seed = JSON.parse(fs.readFileSync("data/emails.json", "utf8")) as any[];
  S = { emails: {}, categories: {}, prompts: [{ id: "v1", rules: [], parent: null, createdAt: new Date().toISOString(), note: "baseline", evalPassed: true }], activePrompt: "v1", interactions: [], outbox: [], audit: [] };
  for (const e of seed) S.emails[e.id] = { id: e.id, from: `customer-${e.id}@example.com`, subject: e.subject, body: e.body, split: e.split, status: "new", expected: { category: e.category, kb: e.kb, mustNot: e.mustNot } };
  save(); return S;
}
export function save() { fs.mkdirSync("data", { recursive: true }); fs.writeFileSync(FILE, JSON.stringify(S, null, 1)); }
export const catState = (c: Category): CatState => (state().categories[c] ??= newState());
