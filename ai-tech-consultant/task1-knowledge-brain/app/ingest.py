"""Polite, resumable, incremental ingestion of a help center via its sitemap."""
import asyncio, base64, hashlib, json, os, re, time
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree as ET
import httpx
from bs4 import BeautifulSoup
from . import db, llm
from .embed import embed

SITEMAP = os.getenv("SITEMAP_URL", "https://support.brilliantdirectories.com/support/sitemap.xml")
FILTER = os.getenv("ARTICLE_FILTER", "/solutions/articles/")
UA = f"KnowledgeBrainBot/1.0 (capstone; contact: {os.getenv('CRAWL_CONTACT', 'you@example.com')})"
CONC = int(os.getenv("CRAWL_CONCURRENCY", "2"))
DELAY = float(os.getenv("CRAWL_DELAY", "1.0"))
MAX_TRIES = 4
VISION = os.getenv("VISION", "1") == "1"
MAX_IMG = int(os.getenv("MAX_IMAGES_PER_PAGE", "6"))
MAX_CHARS = 1200
STATE = {"running": False, "total": 0, "done": 0, "failed": 0}


class PermanentError(Exception): ...
class TemporaryError(Exception): ...


def parse_sitemap(xml: str) -> tuple[list[tuple[str, str | None]], list[str]]:
    root = ET.fromstring(xml)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    pages = [(u.findtext("s:loc", "", ns).strip(), (u.findtext("s:lastmod", None, ns) or None)) for u in root.findall("s:url", ns)]
    subs = [s.findtext("s:loc", "", ns).strip() for s in root.findall("s:sitemap", ns)]
    return [p for p in pages if p[0]], subs


def plan_changes(existing: dict, entries: dict) -> tuple[list, list, list]:
    """existing: url->{lastmod,status,active}; entries: url->lastmod. Returns (new, changed, removed)."""
    new = [u for u in entries if u not in existing]
    changed = [u for u, lm in entries.items() if u in existing and (
        not existing[u]["active"] or existing[u]["status"] != "done" or (lm and lm != existing[u]["lastmod"]))]
    removed = [u for u, r in existing.items() if r["active"] and u not in entries]
    return new, changed, removed


async def fetch(client: httpx.AsyncClient, url: str, sem: asyncio.Semaphore) -> httpx.Response:
    async with sem:
        err = "unknown"
        for a in range(MAX_TRIES):
            await asyncio.sleep(DELAY)
            try:
                r = await client.get(url)
                if r.status_code == 200:
                    return r
                if r.status_code in (400, 401, 403, 404, 410):
                    raise PermanentError(f"HTTP {r.status_code}")
                err = f"HTTP {r.status_code}"
                ra = r.headers.get("retry-after", "")
                if ra.isdigit():
                    await asyncio.sleep(min(int(ra), 60))
            except httpx.TransportError as e:
                err = f"network: {type(e).__name__}"
            await asyncio.sleep(min(60, 2 ** (a + 1)))
        raise TemporaryError(err)


async def load_sitemap(client, sem, url=SITEMAP, depth=0) -> dict[str, str | None]:
    r = await fetch(client, url, sem)
    pages, subs = parse_sitemap(r.text)
    out = dict(pages)
    if depth < 2:
        for s in subs:
            out.update(await load_sitemap(client, sem, s, depth + 1))
    return out


HEADS = {"h1", "h2", "h3", "h4"}


def parse_article(html: str, url: str) -> dict:
    s = BeautifulSoup(html, "html.parser")
    for t in s(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
        t.decompose()
    body = s.select_one(".article-body") or s.select_one("article") or s.select_one("main") or s.body or s
    h1 = s.select_one("h1") or s.title
    title = h1.get_text(" ", strip=True) if h1 else url
    sections, cur = [], {"heading": title, "lines": [], "images": []}
    for el in body.find_all(list(HEADS) + ["p", "li", "pre", "table", "img"]):
        if el.name in HEADS:
            if cur["lines"] or cur["images"]:
                sections.append(cur)
            cur = {"heading": el.get_text(" ", strip=True) or title, "lines": [], "images": []}
        elif el.name == "img":
            src = el.get("data-src") or el.get("src") or ""
            if src and not src.startswith("data:"):
                cur["images"].append({"src": urljoin(url, src), "alt": el.get("alt", ""), "context": " ".join(cur["lines"][-2:])[:300]})
        elif el.name == "table":
            rows = [" | ".join(c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])) for tr in el.find_all("tr")]
            cur["lines"].append("\n".join(rows))
        elif el.find_parent("table") or (el.name == "p" and el.find_parent("li")):
            continue
        else:
            t = el.get_text(" ", strip=True)
            if t:
                cur["lines"].append(("- " + t) if el.name == "li" else t)
    if cur["lines"] or cur["images"]:
        sections.append(cur)
    h = hashlib.sha256(json.dumps([(x["heading"], x["lines"], [i["src"] for i in x["images"]]) for x in sections]).encode()).hexdigest()
    return {"title": title, "sections": sections, "hash": h}


def chunk_section(title: str, heading: str, lines: list[str], max_chars: int = MAX_CHARS) -> list[str]:
    prefix, chunks, cur = f"{title} > {heading}\n", [], []
    for ln in lines:
        if cur and sum(len(x) for x in cur) + len(ln) > max_chars:
            chunks.append(prefix + "\n".join(cur))
            cur = cur[-1:]  # one-line overlap
        cur.append(ln)
    if cur:
        chunks.append(prefix + "\n".join(cur))
    return chunks


async def describe_image(client, sem, img: dict) -> str | None:
    try:
        r = await fetch(client, img["src"], sem)
    except (PermanentError, TemporaryError):
        return None
    mt = r.headers.get("content-type", "").split(";")[0]
    if mt not in ("image/png", "image/jpeg", "image/gif", "image/webp") or len(r.content) > 5_000_000:
        return None
    prompt = ("Describe this software UI screenshot for a search index: visible labels, buttons, menu paths, settings, values and steps. "
              "Max 80 words. If text is unreadable say 'unclear' instead of guessing.\n"
              f"Nearby article text: {img['context']}\nAlt text: {img['alt']}")
    blocks = [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(r.content).decode()}},
              {"type": "text", "text": prompt}]
    text, _ = await llm.ask(llm.FAST, "You write factual, concise screenshot descriptions.", blocks, 250)
    return text.strip()


async def process_page(client, sem, url: str, lastmod, force=False) -> str:
    r = await fetch(client, url, sem)
    art = parse_article(r.text, url)
    c = db.conn()
    row = c.execute("SELECT hash FROM pages WHERE url=?", (url,)).fetchone()
    if row and row["hash"] == art["hash"] and not force:
        c.execute("UPDATE pages SET status='done', lastmod=?, active=1, error=NULL, updated_at=? WHERE url=?", (lastmod, time.time(), url))
        c.commit()
        return "skipped"
    # network work first (images), then one transaction => interruption never leaves half-written pages
    img_desc: dict[str, str] = {}
    if VISION:
        n = 0
        for sec in art["sections"]:
            for img in sec["images"]:
                if n >= MAX_IMG:
                    break
                cached = c.execute("SELECT description FROM images WHERE url=?", (img["src"],)).fetchone()
                d = cached["description"] if cached else await describe_image(client, sem, img)
                if d:
                    img_desc[img["src"]] = d
                n += 1
    rows = []
    for sec in art["sections"]:
        for text in chunk_section(art["title"], sec["heading"], sec["lines"]):
            rows.append((sec["heading"], text, json.dumps([i["src"] for i in sec["images"]]), "article"))
        for img in sec["images"]:
            if img["src"] in img_desc:
                rows.append((sec["heading"], f"{art['title']} > {sec['heading']}\nScreenshot shows: {img_desc[img['src']]}",
                             json.dumps([{"url": img["src"], "description": img_desc[img["src"]]}]), "image"))
    vecs = embed([r_[1] for r_ in rows]) if rows else None
    with c:
        db.delete_chunks(c, url)
        for i, (h, t, im, kind) in enumerate(rows):
            db.add_chunk(c, url, art["title"], h, t, im, kind, vecs[i] if vecs else None)
        for src, d in img_desc.items():
            c.execute("INSERT OR REPLACE INTO images VALUES(?,?,?,?)", (src, url, d, ""))
        c.execute("INSERT INTO pages(url,lastmod,hash,status,title,active,updated_at) VALUES(?,?,?,?,?,1,?) "
                  "ON CONFLICT(url) DO UPDATE SET lastmod=?,hash=?,status='done',title=?,active=1,error=NULL,updated_at=?",
                  (url, lastmod, art["hash"], "done", art["title"], time.time(), lastmod, art["hash"], art["title"], time.time()))
    return "updated" if row and row["hash"] else "added"


async def run_ingestion(limit: int | None = None, force: bool = False) -> dict:
    c = db.conn()
    run_id = c.execute("INSERT INTO runs(started) VALUES(?)", (time.time(),)).lastrowid
    c.commit()
    stats = {"added": 0, "updated": 0, "removed": 0, "failed": 0, "skipped": 0}
    sem = asyncio.Semaphore(CONC)
    async with httpx.AsyncClient(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as client:
        rp = RobotFileParser()
        try:
            rr = await client.get(urljoin(SITEMAP, "/robots.txt"))
            rp.parse(rr.text.splitlines() if rr.status_code == 200 else [])
        except httpx.HTTPError:
            rp.parse([])
        entries = {u: lm for u, lm in (await load_sitemap(client, sem)).items() if FILTER in u}
        existing = {r["url"]: dict(r) for r in c.execute("SELECT * FROM pages")}
        new, changed, removed = plan_changes(existing, entries)
        for u in removed:
            with c:
                db.delete_chunks(c, u)
                c.execute("UPDATE pages SET active=0, status='removed', updated_at=? WHERE url=?", (time.time(), u))
            stats["removed"] += 1
        for u in new:
            c.execute("INSERT OR IGNORE INTO pages(url,lastmod,status) VALUES(?,?, 'pending')", (u, entries[u]))
        c.commit()
        todo = (new + changed)[:limit] if limit else new + changed
        STATE.update(total=len(todo), done=0, failed=0)

        async def one(u):
            if not rp.can_fetch(UA, u):
                c2 = db.conn(); c2.execute("UPDATE pages SET status='failed', error='blocked by robots.txt' WHERE url=?", (u,)); c2.commit()
                return "failed"
            try:
                res = await process_page(client, sem, u, entries[u], force)
            except (PermanentError, TemporaryError, Exception) as e:  # failure isolation: one page never stops the job
                c2 = db.conn()
                c2.execute("UPDATE pages SET status='failed', attempts=attempts+1, error=? WHERE url=?", (str(e)[:300], u))
                c2.commit()
                STATE["failed"] += 1
                return "failed"
            finally:
                STATE["done"] += 1
            return res

        for res in await asyncio.gather(*(one(u) for u in todo)):
            stats[res] += 1
    c.execute("UPDATE runs SET finished=?, added=?, updated=?, removed=?, failed=?, skipped=? WHERE id=?",
              (time.time(), stats["added"], stats["updated"], stats["removed"], stats["failed"], stats["skipped"], run_id))
    c.commit()
    return stats


async def safe_run(limit=None, force=False):
    if STATE["running"]:
        return
    STATE["running"] = True
    try:
        print("ingestion finished:", await run_ingestion(limit, force))
    except Exception as e:
        print("ingestion crashed (resumable):", e)
    finally:
        STATE["running"] = False


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    print(asyncio.run(run_ingestion(a.limit, a.force)))
