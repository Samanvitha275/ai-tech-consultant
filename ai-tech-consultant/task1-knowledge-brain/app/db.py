import os, sqlite3, time

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages(url TEXT PRIMARY KEY, lastmod TEXT, hash TEXT, status TEXT DEFAULT 'pending',
  attempts INT DEFAULT 0, error TEXT, title TEXT, active INT DEFAULT 1, updated_at REAL);
CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, title TEXT, heading TEXT,
  text TEXT, images TEXT DEFAULT '[]', kind TEXT DEFAULT 'article', created REAL);
CREATE INDEX IF NOT EXISTS ix_chunks_url ON chunks(url);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(text, title, heading, tokenize='porter');
CREATE TABLE IF NOT EXISTS vecs(chunk_id INTEGER PRIMARY KEY, vec BLOB);
CREATE TABLE IF NOT EXISTS images(url TEXT PRIMARY KEY, article_url TEXT, description TEXT, sha TEXT);
CREATE TABLE IF NOT EXISTS escalations(id INTEGER PRIMARY KEY AUTOINCREMENT, question TEXT, reason TEXT, evidence TEXT,
  status TEXT DEFAULT 'open', answer TEXT, reviewer TEXT, expires TEXT, created REAL, resolved REAL);
CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY AUTOINCREMENT, started REAL, finished REAL,
  added INT DEFAULT 0, updated INT DEFAULT 0, removed INT DEFAULT 0, failed INT DEFAULT 0, skipped INT DEFAULT 0);
"""


def conn() -> sqlite3.Connection:
    path = os.getenv("KB_DB", "data/kb.sqlite")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    c = sqlite3.connect(path, timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def add_chunk(c, url, title, heading, text, images="[]", kind="article", vec=None) -> int:
    cur = c.execute("INSERT INTO chunks(url,title,heading,text,images,kind,created) VALUES(?,?,?,?,?,?,?)",
                    (url, title, heading, text, images, kind, time.time()))
    cid = cur.lastrowid
    c.execute("INSERT INTO fts(rowid,text,title,heading) VALUES(?,?,?,?)", (cid, text, title, heading))
    if vec is not None:
        c.execute("INSERT INTO vecs VALUES(?,?)", (cid, vec.tobytes()))
    return cid


def delete_chunks(c, url: str) -> None:
    ids = [r[0] for r in c.execute("SELECT id FROM chunks WHERE url=?", (url,))]
    for i in ids:
        c.execute("DELETE FROM fts WHERE rowid=?", (i,))
        c.execute("DELETE FROM vecs WHERE chunk_id=?", (i,))
    c.execute("DELETE FROM chunks WHERE url=?", (url,))


def purge_expired(c) -> None:
    today = time.strftime("%Y-%m-%d")
    for r in c.execute("SELECT id FROM escalations WHERE status='resolved' AND expires IS NOT NULL AND expires<?", (today,)).fetchall():
        delete_chunks(c, f"expert://{r['id']}")
        c.execute("UPDATE escalations SET status='expired' WHERE id=?", (r["id"],))
    c.commit()
