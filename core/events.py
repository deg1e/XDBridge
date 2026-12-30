"""Core task events: append-only JSONL the core itself produces.

Types: task_started / task_output / task_waiting_approval / task_completed /
task_failed / task_stopped. Each event carries task_id + timestamp so Muse
can distinguish thinking vs executing vs waiting vs done/failed/stopped when
syncing the panel. No fake percentage progress is ever emitted.

Privacy/capacity: event fields are redacted and length-capped before they
reach disk (task_output can contain arbitrary program output). The active
file rotates by size and only a bounded number of archives is retained, so
syncing recent events never exposes an unbounded raw-output history.
"""
import fcntl, json, os, re, time
from pathlib import Path
from .config import home, load_state

TYPES = ("task_started", "task_output", "task_waiting_approval",
         "task_completed", "task_failed", "task_stopped")

MAX_FIELD_CHARS = 500
DEFAULT_MAX_BYTES = 1024 * 1024
DEFAULT_MAX_ARCHIVES = 3

_SENSITIVE_KEY = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|private[_-]?key|"
    r"authorization|credential|client[_-]?secret)", re.IGNORECASE)
_REDACTIONS = [
    (re.compile(r"(?i)\b(authorization\s*:\s*(?:bearer|basic)\s+)\S+"), r"\1***"),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}"), r"\1***"),
    (re.compile(
        r"(?i)\b(api[_-]?key|access[_-]?token|auth[_-]?token|refresh[_-]?token|"
        r"id[_-]?token|token|password|passwd|secret|client[_-]?secret|"
        r"private[_-]?key|credential)(\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|\S+)"),
     r"\1\2***"),
    (re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://[^/\s:@]+:)[^@\s/]+(@)"), r"\1***\2"),
    (re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{16,}\b"), "***"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "***"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), "***"),
    (re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}\b"), "***"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "***"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "***"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "***"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"), "***"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "***"),
]

def redact_text(text: str) -> str:
    out = str(text)
    for pattern, replacement in _REDACTIONS:
        out = pattern.sub(replacement, out)
    if len(out) > MAX_FIELD_CHARS:
        out = out[:MAX_FIELD_CHARS] + "…[truncated]"
    return out

def _redact_value(value, key: str = ""):
    if key and _SENSITIVE_KEY.search(key):
        return "***"
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {str(k): _redact_value(v, str(k)) for k, v in list(value.items())[:50]}
    if isinstance(value, (list, tuple)):
        return [_redact_value(v) for v in list(value)[:50]]
    return value

def events_path() -> Path:
    return home() / "events.jsonl"

def _archive_path(index: int) -> Path:
    return home() / f"events.jsonl.{index}"

def _max_bytes() -> int:
    try:
        return max(1024, int(os.environ.get("XDBRIDGE_EVENTS_MAX_BYTES", DEFAULT_MAX_BYTES)))
    except ValueError:
        return DEFAULT_MAX_BYTES

def _max_archives() -> int:
    try:
        return max(0, int(os.environ.get("XDBRIDGE_EVENTS_MAX_ARCHIVES", DEFAULT_MAX_ARCHIVES)))
    except ValueError:
        return DEFAULT_MAX_ARCHIVES

def _rotate_locked(incoming_bytes: int) -> None:
    """Rotate before writing if the active file would exceed the cap.
    Caller must hold the events lock. Retains events.jsonl.1..N only."""
    p = events_path()
    if not p.exists() or p.stat().st_size == 0:
        return
    if p.stat().st_size + incoming_bytes <= _max_bytes():
        return
    archives = _max_archives()
    if archives == 0:
        p.unlink()
        return
    oldest = _archive_path(archives)
    if oldest.exists():
        oldest.unlink()
    for index in range(archives - 1, 0, -1):
        src = _archive_path(index)
        if src.exists():
            os.replace(src, _archive_path(index + 1))
    os.replace(p, _archive_path(1))
    for index in range(1, archives + 1):
        archive = _archive_path(index)
        if archive.exists():
            try: os.chmod(archive, 0o600)
            except OSError: pass

def emit(event_type: str, task_id: str, **fields) -> dict:
    if event_type not in TYPES:
        raise ValueError(f"unknown event type {event_type}")
    # A stopped task must not later look active again because a reader thread
    # flushed buffered output after emergency stop.
    if event_type == "task_output":
        try:
            if task_id in (load_state().get("stopped_tasks") or {}):
                return {"type": event_type, "task_id": task_id, "suppressed": True}
        except Exception:
            pass
    home().mkdir(parents=True, exist_ok=True)
    try: os.chmod(home(), 0o700)
    except OSError: pass
    ev = {"type": event_type, "task_id": task_id,
          "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "epoch": time.time(),
          **_redact_value(fields)}
    line = json.dumps(ev, ensure_ascii=False) + "\n"
    lock_path = home() / "events.lock"
    with open(lock_path, "a+", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            _rotate_locked(len(line.encode("utf-8")))
            p = events_path()
            with open(p, "a", encoding="utf-8") as f:
                f.write(line); f.flush(); os.fsync(f.fileno())
            try: os.chmod(p, 0o600)
            except OSError: pass
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)
    return ev

def read_recent(limit: int = 50) -> list[dict]:
    if limit <= 0:
        return []
    paths = [_archive_path(i) for i in range(_max_archives(), 0, -1)]
    paths.append(events_path())
    out = []
    for p in paths:
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try: out.append(json.loads(line))
            except json.JSONDecodeError: continue
    return out[-limit:]
