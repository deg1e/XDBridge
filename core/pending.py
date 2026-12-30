"""Pending-approval queue (XB-04/XB-05): file-locked, atomic writes, explicit
state machine so a crash never loses an approval.

States: pending -> approved -> running -> succeeded | failed
        pending -> rejected
Finished items are kept (audit) but list_pending() returns only items still
awaiting a decision. All read-modify-write cycles hold an exclusive flock and
publish via write-temp + fsync + os.replace, so concurrent writers cannot
tear or drop entries."""
import fcntl, json, os, time, uuid
from contextlib import contextmanager
from .config import pending_path, home, quarantine, CorruptFileError

STATES = ("pending", "approved", "running", "succeeded", "failed", "rejected")
TRANSITIONS = {
    "pending": {"approved", "rejected"},
    "approved": {"running", "pending"},
    "running": {"succeeded", "failed", "pending"},
    "succeeded": set(), "failed": set(), "rejected": set(),
}

@contextmanager
def _locked():
    home().mkdir(parents=True, exist_ok=True)
    lock_file = open(str(pending_path()) + ".lock", "a+")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN); lock_file.close()

def _load() -> list[dict]:
    p = pending_path()
    if not p.exists(): return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list): raise ValueError("pending queue is not a list")
        return data
    except (json.JSONDecodeError, ValueError, OSError) as e:
        q = quarantine(p)
        raise CorruptFileError(f"pending queue corrupt, quarantined to {q}: {e}") from e

def _save(items: list[dict]) -> None:
    home().mkdir(parents=True, exist_ok=True)
    p = pending_path()
    tmp = p.with_suffix(f".json.tmp.{os.getpid()}")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(items, ensure_ascii=False, indent=2)); f.flush(); os.fsync(f.fileno())
    try: os.chmod(tmp, 0o600)
    except OSError: pass
    os.replace(tmp, p)

def _now() -> str: return time.strftime("%Y-%m-%dT%H:%M:%S%z")

def add(command: str, human: str, reason: str, source: str = "muse") -> dict:
    with _locked():
        items = _load()
        item = {"id": uuid.uuid4().hex[:8], "command": command, "human": human,
                "reason": reason, "source": source, "ts": _now(),
                "status": "pending", "history": [{"status": "pending", "ts": _now()}]}
        items.append(item); _save(items)
        return item

def list_all() -> list[dict]:
    with _locked(): return _load()

def list_pending() -> list[dict]:
    return [x for x in list_all() if x.get("status", "pending") == "pending"]

def get(pid: str) -> dict | None:
    return next((x for x in list_all() if x["id"] == pid), None)

def transition(pid: str, new_status: str, **extra) -> dict | None:
    """Move an item through the state machine; invalid moves raise ValueError."""
    with _locked():
        items = _load()
        for x in items:
            if x["id"] == pid:
                cur = x.get("status", "pending")
                if new_status not in TRANSITIONS.get(cur, set()):
                    raise ValueError(f"invalid transition {cur} -> {new_status}")
                x["status"] = new_status; x.update(extra)
                x.setdefault("history", []).append({"status": new_status, "ts": _now()})
                _save(items); return x
        return None

def remove(pid: str) -> dict | None:
    """Hard-delete (cleanup/tests only; normal flow uses transitions)."""
    with _locked():
        items = _load(); found = None; rest = []
        for x in items:
            if x["id"] == pid and found is None: found = x
            else: rest.append(x)
        if found is not None: _save(rest)
        return found
