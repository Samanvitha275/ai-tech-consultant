import os, tempfile
os.environ["EMBEDDINGS"] = "0"
os.environ["KB_DB"] = os.path.join(tempfile.mkdtemp(), "t.sqlite")
from app import db, ingest, retrieval

SITEMAP = """<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://x.com/support/solutions/articles/1-a</loc><lastmod>2026-01-01</lastmod></url>
<url><loc>https://x.com/other</loc></url></urlset>"""
HTML = """<html><body><nav>MENU</nav><h1>Set up payments</h1><div class="article-body"><p>Open Settings.</p><h2>Refunds</h2><ul><li>Click Refund</li></ul><img src="/a.png" alt="refund button"></div></body></html>"""


def test_parse_sitemap():
    pages, subs = ingest.parse_sitemap(SITEMAP)
    assert pages[0] == ("https://x.com/support/solutions/articles/1-a", "2026-01-01") and subs == []


def test_parse_article_and_chunk():
    a = ingest.parse_article(HTML, "https://x.com/a")
    assert a["title"] == "Set up payments" and "MENU" not in str(a)
    assert [s["heading"] for s in a["sections"]] == ["Set up payments", "Refunds"]
    assert a["sections"][1]["images"][0]["src"] == "https://x.com/a.png"
    assert all(c.startswith("Set up payments > ") for c in ingest.chunk_section("Set up payments", "Refunds", ["a" * 800, "b" * 800]))
    assert len(ingest.chunk_section("T", "H", ["a" * 800, "b" * 800])) == 2


def test_plan_changes():
    ex = {"a": {"lastmod": "1", "status": "done", "active": 1}, "b": {"lastmod": "1", "status": "done", "active": 1},
          "c": {"lastmod": "1", "status": "failed", "active": 1}}
    new, changed, removed = ingest.plan_changes(ex, {"a": "1", "b": "2", "c": "1", "d": "1"})
    assert (new, sorted(changed), removed) == (["d"], ["b", "c"], [])
    assert ingest.plan_changes(ex, {"a": "1"})[2] == ["b", "c"]


def test_removed_article_not_retrievable_and_idempotent():
    c = db.conn()
    for _ in range(2):  # re-ingesting must not duplicate
        db.delete_chunks(c, "u1")
        db.add_chunk(c, "u1", "Refunds", "How refunds work", "Open Settings then click Refund to refund a member payment")
    c.commit()
    assert len(retrieval.search("how do I refund a payment")) == 1
    db.delete_chunks(c, "u1"); c.commit()
    assert retrieval.search("how do I refund a payment") == []
