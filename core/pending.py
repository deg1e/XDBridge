"""Pending-approval queue (XB-04/XB-05): file-locked, atomic writes, explicit
state machine so a crash never loses an approval.

States: pending -> approved -> running -> succeeded | failed
        pending -> rejected
Finished items are kept (audit) but list_pending() returns only items still
awaiting a decision. All read-modify-write cycles hold an exclusive flock and
publish via write-temp + fsync + os.replace, so concurrent writers cannot
tear or drop entries."""
import fcntl, hashlib, hmac, json, os, secrets, time, uuid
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

TOKEN_TTL_SECONDS = 1800
MAX_TOKEN_ATTEMPTS = 5

def _token_dir():
    d = home() / "approvals"; d.mkdir(parents=True, exist_ok=True)
    try: os.chmod(d, 0o700)
    except OSError: pass
    return d

def _token_hash(pid: str, command: str, token: str) -> str:
    return hashlib.sha256(f"{pid}\0{command}\0{token}".encode()).hexdigest()

def add(command: str, human: str, reason: str, source: str = "muse") -> dict:
    """Create a pending item plus a one-time approval token.

    Trust model: Muse (via MCP) can create pending items but must not be
    able to approve its own. The token plaintext is written ONLY to a 0600
    local file for the user sitting at the machine (read it with
    `xdbridge approval-code <id>` in their own terminal, or approve locally
    with `xdbridge approve <id>` + tty confirmation). Only the token hash,
    bound to pending_id + exact command, is stored in the queue. The item
    returned here never contains the token."""
    with _locked():
        items = _load()
        pid = uuid.uuid4().hex[:8]
        token = secrets.token_hex(4)  # 8 hex chars, user-typable
        item = {"id": pid, "command": command, "human": human,
                "reason": reason, "source": source, "ts": _now(),
                "status": "pending", "history": [{"status": "pending", "ts": _now()}],
                "approval_token_hash": _token_hash(pid, command, token),
                "approval_expires_at": time.time() + TOKEN_TTL_SECONDS,
                "approval_attempts": 0}
        items.append(item); _save(items)
        tf = _token_dir() / f"{pid}.token"
        tf.write_text(token + "\n", encoding="utf-8")
        try: os.chmod(tf, 0o600)
        except OSError: pass
        return {k: v for k, v in item.items() if k != "approval_token_hash"}

def read_local_token(pid: str) -> str | None:
    """Plaintext token for the local user only (terminal display)."""
    tf = home() / "approvals" / f"{pid}.token"
    try: return tf.read_text(encoding="utf-8").strip() or None
    except OSError: return None

def _drop_token_file(pid: str) -> None:
    try: (home() / "approvals" / f"{pid}.token").unlink()
    except OSError: pass

def verify_approval_token(pid: str, token: str | None) -> tuple[bool, str]:
    """Verify + consume a one-time approval token. Returns (ok, error_code)."""
    if not token:
        return False, "approval_token_required"
    with _locked():
        items = _load()
        for x in items:
            if x["id"] != pid: continue
            if x.get("status", "pending") != "pending":
                return False, "pending_not_found"
            if time.time() > x.get("approval_expires_at", 0):
                return False, "approval_token_expired"
            if x.get("approval_attempts", 0) >= MAX_TOKEN_ATTEMPTS:
                return False, "approval_token_locked"
            expect = x.get("approval_token_hash", "")
            if not hmac.compare_digest(expect, _token_hash(pid, x["command"], token.strip())):
                x["approval_attempts"] = x.get("approval_attempts", 0) + 1
                _save(items)
                return False, "approval_token_invalid"
            x["approval_token_hash"] = ""  # consumed, single use
            x["approval_verified_at"] = _now()
            _save(items)
            _drop_token_file(pid)
            return True, ""
        return False, "pending_not_found"

def list_all() -> list[dict]:
    with _locked():
        return [{k: v for k, v in x.items() if k != "approval_token_hash"} for x in _load()]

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
