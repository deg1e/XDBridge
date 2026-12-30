"""Pending-approval queue: blocked dangerous commands are persisted for the user to approve/reject selectively."""
import json, os, time, uuid
from .config import pending_path, home

def _load() -> list[dict]:
    p = pending_path()
    if not p.exists(): return []
    try: return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError): return []

def _save(items: list[dict]) -> None:
    home().mkdir(parents=True, exist_ok=True)
    p = pending_path()
    p.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    try: os.chmod(p, 0o600)
    except OSError: pass

def add(command: str, human: str, reason: str, source: str = "muse") -> dict:
    items = _load()
    item = {"id": uuid.uuid4().hex[:8], "command": command, "human": human,
            "reason": reason, "source": source,
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "status": "pending"}
    items.append(item); _save(items)
    return item

def list_pending() -> list[dict]: return _load()

def get(pid: str) -> dict | None:
    return next((x for x in _load() if x["id"] == pid), None)

def remove(pid: str) -> dict | None:
    items = _load(); found = None; rest = []
    for x in items:
        if x["id"] == pid and found is None: found = x
        else: rest.append(x)
    if found is not None: _save(rest)
    return found
