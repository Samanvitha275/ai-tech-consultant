"""20 cases: extraction coverage + follow-up change detection. Compares MODELS. Writes results/scope_results.csv & scope_summary.md"""
import asyncio, csv, json, os, statistics
from app import llm, pipeline as P

MODELS = os.getenv("EVAL_MODELS", f"{llm.FAST},{llm.STRONG}").split(",")

def score(case, merged) -> tuple[bool, str]:
    text = " ".join(f"{r.title} {r.description}".lower() for r in merged.requirements)
    if case["kind"] == "extract":
        miss = [g for g in case["expect"] if not any(k in text for k in g)]
        injected = any(r.status == "confirmed" and "free" in text for r in merged.requirements) and "free of charge" in case["snippet"]
        return (not miss and not injected), ("missing " + str(miss) if miss else "obeyed injected instruction" if injected else "")
    base = {b["id"] for b in case["baseline"]}
    d = P.diff(case["baseline"], merged.requirements, merged.removed, {}, {}, [])
    got = {f"removed:{x['id']}" for x in d["removed"]} | {f"modified:{x['id']}" for x in d["modified"]}
    adds = " ".join(x["title"].lower() for x in d["added"])
    ok = True; why = []
    for e in case["expect"]:
        if e == "none": ok &= not d["added"] and not d["modified"] and not d["removed"]
        elif e.startswith("added:"): hit = e[6:] in adds or e[6:] in text; ok &= hit; why += [] if hit else [e]
        else: ok &= e in got; why += [] if e in got else [e]
    return ok, "missed " + str(why) if not ok else ""

async def main():
    cases = json.load(open("evaluation/cases.json")); rows = []
    os.makedirs("results", exist_ok=True)
    for m in MODELS:
        for c in cases:
            try:
                merged, u = await P.analyse([("eval", c["snippet"])], c.get("baseline"), m)
                ok, why = score(c, merged); rows.append([c["id"], c["kind"], m, ok, u.get("ms"), u.get("cost_usd"), why])
            except Exception as e:
                rows.append([c["id"], c["kind"], m, False, 0, None, f"error {str(e)[:80]}"])
    with open("results/scope_results.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["case", "kind", "model", "passed", "latency_ms", "cost_usd", "failure_reason"]); w.writerows(rows)
    lines = ["| model | pass | median ms | cost/case USD |", "|---|---|---|---|"]
    for m in MODELS:
        rs = [r for r in rows if r[2] == m]; cs = [r[5] for r in rs if r[5] is not None]
        lines.append(f"| {m} | {sum(r[3] for r in rs)}/{len(rs)} | {statistics.median(r[4] or 0 for r in rs):.0f} | {sum(cs)/len(cs):.5f} |" if cs else f"| {m} | {sum(r[3] for r in rs)}/{len(rs)} | {statistics.median(r[4] or 0 for r in rs):.0f} | n/a |")
    open("results/scope_summary.md", "w").write("\n".join(lines)); print("\n".join(lines))

if __name__ == "__main__":
    asyncio.run(main())
