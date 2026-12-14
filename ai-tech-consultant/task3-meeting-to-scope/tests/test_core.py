import os, tempfile
os.environ["PROJECTS_FILE"] = os.path.join(tempfile.mkdtemp(), "p.json")
from fastapi.testclient import TestClient
from app import pipeline as P, store
from app.main import app
from app.models import Requirement, Task

def test_split_keeps_overlap_and_all_text():
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(400))
    ch = P.split_transcript(text, size=2000)
    assert len(ch) > 5 and all(f"line {i} " in "\n".join(ch) for i in range(400))

def test_quote_verification_flags_invented_quotes():
    r = Requirement(id="REQ-001", title="t", description="d", status="confirmed", quotes=["we need filters"])
    r2 = Requirement(id="REQ-002", title="t", description="d", status="confirmed", quotes=["totally invented"])
    P.verify_quotes([r, r2], "Client: Yes, We need filters!")
    assert not r.flags and r2.flags == ["quote_not_found"] and r2.status == "unclear"

def test_totals_and_task_ordering():
    ts = P.validate_tasks([Task(req_id="R", name="a", low=5, likely=2, high=3)])
    assert (ts[0].low, ts[0].likely, ts[0].high) == (2, 3, 5)
    assert P.totals(ts)["hours"]["likely"] == 3

def test_diff_against_baseline():
    base = [{"id": "REQ-001"}, {"id": "REQ-002"}, {"id": "REQ-003"}]
    new = [Requirement(id="REQ-001", title="a", description="", baseline_id="REQ-001"),
           Requirement(id="REQ-002", title="b", description="", baseline_id="REQ-002", changed_fields=["scope"]),
           Requirement(id="REQ-004", title="new", description="")]
    d = P.diff(base, new, [{"id": "REQ-003", "quote": "drop it"}], {"delivery_date": "2026-03-01"}, {"delivery_date": "2026-04-01"}, [])
    assert [x["id"] for x in d["added"]] == ["REQ-004"] and [x["id"] for x in d["modified"]] == ["REQ-002"]
    assert d["removed"][0]["id"] == "REQ-003" and d["unchanged"] == ["REQ-001"] and d["date_change"]["to"] == "2026-04-01"
    assert d["out_of_scope_quote_extra"][0]["id"] == "REQ-004"

def test_send_blocked_until_approved_and_followup_needs_approved_baseline():
    c = TestClient(app)
    pid = c.post("/projects", json={"name": "t"}).json()["id"]
    d = store.load(); d["projects"][pid]["versions"].append({"n": 1, "status": "draft", "requirements": [], "tasks": [], "constraints": {}}); store.save(d)
    assert c.post(f"/projects/{pid}/versions/1/send").status_code == 403
    r = c.post(f"/projects/{pid}/meetings", json={"title": "m", "date": "2026-01-01", "transcript": "x" * 40})
    assert r.status_code == 409
    assert c.post(f"/projects/{pid}/versions/1/approve", json={"reviewer": "Sam"}).status_code == 200
    assert c.post(f"/projects/{pid}/versions/1/send").json()["sent"] is True

def test_input_validation():
    c = TestClient(app)
    pid = c.post("/projects", json={"name": "t"}).json()["id"]
    assert c.post(f"/projects/{pid}/meetings", json={"title": "m", "date": "bad", "transcript": "x" * 40}).status_code == 422
