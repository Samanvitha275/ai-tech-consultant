import json, os, threading, time
FILE = os.getenv("PROJECTS_FILE", "data/projects.json")
_lock = threading.Lock()
def load() -> dict:
    return json.load(open(FILE)) if os.path.exists(FILE) else {"projects": {}}
def save(d: dict) -> None:
    os.makedirs(os.path.dirname(FILE) or ".", exist_ok=True)
    with _lock, open(FILE, "w") as f: json.dump(d, f, indent=1)
def now() -> str: return time.strftime("%Y-%m-%dT%H:%M:%S")
