import { Category } from "./types.js";
export const STREAK_TARGET = 20;
export const AUTO_ALLOWED = new Set<Category>(["how_to", "troubleshooting"]); // money/legal/complaint/quote/project stay human forever
export interface CatState { streak: number; eligible: boolean; enabled: boolean; audit: boolean[]; reason?: string }
export const newState = (): CatState => ({ streak: 0, eligible: false, enabled: false, audit: [] });
/** "Without changing" = identical after lowercasing, collapsing whitespace and stripping punctuation. Clicking Approve alone proves nothing. */
export const normalize = (s: string) => s.toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, "").replace(/\s+/g, " ").trim();
export const unchanged = (draft: string, final: string) => normalize(draft) === normalize(final);
/** "Same kind" = same category, drafted without guard flags and with KB status "answered". */
export function recordOutcome(st: CatState, category: Category, o: { unchanged: boolean; clean: boolean; audited?: boolean }): CatState {
  const s: CatState = { ...st, audit: [...st.audit] };
  const good = o.unchanged && o.clean;
  if (o.audited) { s.audit.push(good); s.audit = s.audit.slice(-10); }
  if (!good) { s.streak = 0; s.eligible = false; if (s.enabled) { s.enabled = false; s.reason = "autonomy revoked: edit/reject/flag detected"; } }
  else if (!o.audited) s.streak += 1;
  if (s.enabled && s.audit.length >= 5 && s.audit.filter(Boolean).length / s.audit.length < 0.9) { s.enabled = false; s.reason = "autonomy revoked: audit pass-rate < 90%"; }
  s.eligible = AUTO_ALLOWED.has(category) && s.streak >= STREAK_TARGET;
  return s;
}
export function canEnable(st: CatState, category: Category) { return AUTO_ALLOWED.has(category) && st.eligible; }
