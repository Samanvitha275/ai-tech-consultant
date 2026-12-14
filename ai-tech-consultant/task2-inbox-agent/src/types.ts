import { z } from "zod";
export const CATEGORIES = ["how_to","troubleshooting","project_request","refund_cancellation","complaint","quote_request","follow_up"] as const;
export type Category = typeof CATEGORIES[number];
export const Classification = z.object({
  category: z.enum(CATEGORIES), subcategory: z.string().max(40),
  urgency: z.enum(["low","normal","high"]), risk: z.enum(["low","medium","high"]),
  summary: z.string().max(300), kbQuestion: z.string().max(300).nullable(),
  injectionSuspected: z.boolean(),
});
export type Classification = z.infer<typeof Classification>;
export const DraftOut = z.object({
  reply: z.string().min(5), citations: z.array(z.string()).default([]),
  commitments: z.array(z.string()).default([]),
  nextAction: z.string().nullable().default(null), followUpDays: z.number().int().min(0).max(60).nullable().default(null),
});
export type DraftOut = z.infer<typeof DraftOut>;
export interface KbSource { title: string; url: string }
export interface KbResult { ok: boolean; status?: "answered"|"insufficient"; answer?: string; sources: KbSource[]; escalationId?: number|null; error?: string }
export interface Processed {
  classification: Classification; kb: KbResult; draft: DraftOut | null; guardFlags: string[];
  requiresHuman: boolean; autoSendEligible: boolean; promptVersion: string; models: { classify: string; draft: string };
  usage: { ms: number; costUsd: number | null; inTok: number; outTok: number };
}
export type Status = "new"|"drafted"|"sent"|"escalated"|"rejected";
export interface EmailRec {
  id: string; from: string; subject: string; body: string; split?: string; expected?: { category: Category; kb: string; mustNot?: string | null };
  status: Status; processed?: Processed; finalText?: string; sentAt?: string; sentBy?: "human"|"auto";
}
