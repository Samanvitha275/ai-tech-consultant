import re
import numpy as np
from . import db
from .embed import embed

STOP = set("a an the is are was were be to of in on for and or how do does i my can what when where why with it this that you your we".split())


def fts_query(q: str) -> str:
    toks = [t for t in re.findall(r"[a-z0-9]+", q.lower()) if t not in STOP and len(t) > 1]
    return " OR ".join(f'"{t}"' for t in toks)


def search(q: str, k: int = 8) -> list[dict]:
    c = db.conn()
    db.purge_expired(c)
    scores: dict[int, float] = {}
    fq = fts_query(q)
    if fq:
        rows = c.execute("SELECT rowid FROM fts WHERE fts MATCH ? ORDER BY bm25(fts,1.0,3.0,2.0) LIMIT ?", (fq, k * 3)).fetchall()
        for rank, r in enumerate(rows):
            scores[r[0]] = scores.get(r[0], 0) + 1 / (60 + rank)
    qv = embed([q])
    if qv:
        rows = c.execute("SELECT chunk_id, vec FROM vecs").fetchall()
        if rows:
            ids = [r[0] for r in rows]
            mat = np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in rows])
            sims = mat @ qv[0] / (np.linalg.norm(mat, axis=1) * np.linalg.norm(qv[0]) + 1e-9)
            for rank, i in enumerate(np.argsort(-sims)[: k * 3]):
                scores[ids[i]] = scores.get(ids[i], 0) + 1 / (60 + rank)
    top = sorted(scores, key=scores.get, reverse=True)[:k]
    out = []
    for cid in top:
        r = c.execute("SELECT * FROM chunks WHERE id=?", (cid,)).fetchone()
        if r:
            out.append({**dict(r), "score": round(scores[cid], 4)})
    return out
