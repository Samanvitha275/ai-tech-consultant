import { describe, it, expect } from "vitest";
import { newState, recordOutcome, unchanged, canEnable, STREAK_TARGET } from "../src/autonomy.js";
const ok = { unchanged: true, clean: true };
describe("autonomy", () => {
  it("normalizes whitespace/case/punctuation but not content", () => {
    expect(unchanged("Hello,  World!", "hello world")).toBe(true);
    expect(unchanged("Hello world", "Hello there")).toBe(false);
  });
  it("becomes eligible after 20 clean unchanged drafts", () => {
    let s = newState(); for (let i = 0; i < STREAK_TARGET - 1; i++) s = recordOutcome(s, "how_to", ok);
    expect(s.eligible).toBe(false); s = recordOutcome(s, "how_to", ok);
    expect(s.eligible).toBe(true); expect(canEnable(s, "how_to")).toBe(true);
  });
  it("one edit resets the streak", () => {
    let s = newState(); for (let i = 0; i < 19; i++) s = recordOutcome(s, "how_to", ok);
    s = recordOutcome(s, "how_to", { unchanged: false, clean: true }); expect(s.streak).toBe(0);
  });
  it("risky categories never become eligible", () => {
    let s = newState(); for (let i = 0; i < 30; i++) s = recordOutcome(s, "refund_cancellation", ok);
    expect(s.eligible).toBe(false); expect(canEnable(s, "refund_cancellation")).toBe(false);
  });
  it("revokes autonomy on edited audit sample or low audit pass-rate", () => {
    let s = newState(); for (let i = 0; i < 20; i++) s = recordOutcome(s, "how_to", ok);
    s.enabled = true; s = recordOutcome(s, "how_to", { unchanged: false, clean: true, audited: true });
    expect(s.enabled).toBe(false); expect(s.reason).toMatch(/revoked/);
  });
});
