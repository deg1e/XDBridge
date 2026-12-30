"""Core task events: append-only JSONL the core itself produces.

Types: task_started / task_output / task_waiting_approval / task_completed /
task_failed / task_stopped. Each event carries task_id + timestamp so Muse
can distinguish thinking vs executing vs waiting vs done/failed/stopped when
syncing the panel. No fake percentage progress is ever emitted.
"""
import fcntl, json, os, time
from .config import home

TYPES = ("task_started", "task_output", "task_waiting_approval",
         "task_completed", "task_failed", "task_stopped")

def events_path():
    return home() / "events.jsonl"

def emit(event_type: str, task_id: str, **fields) -> dict:
    if event_type not in TYPES:
        raise ValueError(f"unknown event type {event_type}")
    home().mkdir(parents=True, exist_ok=True)
    ev = {"type": event_type, "task_id": task_id,
          "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "epoch": time.time(), **fields}
    p = events_path()
    with open(p, "a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n"); f.flush(); os.fsync(f.fileno())
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
    try: os.chmod(p, 0o600)
    except OSError: pass
    return ev

def read_recent(limit: int = 50) -> list[dict]:
    p = events_path()
    if not p.exists(): return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try: out.append(json.loads(line))
        except json.JSONDecodeError: continue
    return out[-max(0, limit):] if limit else []
