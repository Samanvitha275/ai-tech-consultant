"""python -m app.demo  -> runs Meeting A, approves, then follow-up C against a running server on :8003."""
import httpx, pathlib, json
def main():
    B = "http://localhost:8003"; T = pathlib.Path("transcripts")
    with httpx.Client(timeout=600) as c:
        pid = c.post(f"{B}/projects", json={"name": "Harbor Crafts demo"}).json()["id"]
        v1 = c.post(f"{B}/projects/{pid}/meetings", json={"title": "Meeting A", "date": "2026-01-12", "transcript": (T / "meeting_A_website_improvements.txt").read_text()}).json()
        print("v1 requirements:", [(r["id"], r["title"], r["feasibility"]["verdict"]) for r in v1["requirements"]], "hours", v1["totals"]["hours"])
        c.post(f"{B}/projects/{pid}/versions/1/approve", json={"reviewer": "Demo Reviewer"})
        v2 = c.post(f"{B}/projects/{pid}/meetings", json={"title": "Meeting C", "date": "2026-01-26", "transcript": (T / "meeting_C_followup_to_A.txt").read_text()}).json()
        print(json.dumps(v2["diff"], indent=1)); print("send unapproved ->", c.post(f"{B}/projects/{pid}/versions/2/send").status_code)

if __name__ == "__main__":
    main()
