"""One-time local authorization for remote sensitive policy changes.

Remote (non-tty) callers — Muse over the SSH gateway — must not be able to
weaken the core's own safety policy by themselves: closing read-only,
moving the workspace boundary, or opening the sudo unlock window all need
proof the *user* agreed, verified by the core, not by skill discipline.

Flow mirrors pending approvals: the first remote attempt creates an auth
request bound to one canonical action string (e.g. "set-readonly off",
"set-workspace /abs/path", "unlock 15"). The one-time code plaintext is
written ONLY to a 0600 local file; the user reads it in their own terminal
(`xdbridge policy-code <id>`, tty only) and hands it to Muse, who retries
with --auth-token. Codes expire, are single-use, attempt-limited, and the
hash is bound to id + exact action, so a code for one action cannot be
replayed for another and parameters cannot forge authorization.

A user running the CLI directly in a local terminal (stdin is a tty) is
the user themselves and needs no code.
"""
import fcntl, hashlib, hmac, json, os, secrets, sys, time, uuid
from contextlib import contextmanager
from .config import home, quarantine, CorruptFileError

TTL_SECONDS = 600
MAX_ATTEMPTS = 5

def _path():
    return home() / "policy_auth.json"

@contextmanager
def _locked():
    home().mkdir(parents=True, exist_ok=True)
    lock_file = open(str(_path()) + ".lock", "a+")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN); lock_file.close()

def _load() -> list[dict]:
    p = _path()
    if not p.exists(): return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list): raise ValueError("policy auth store is not a list")
        return data
    except (json.JSONDecodeError, ValueError, OSError) as e:
        q = quarantine(p)
        raise CorruptFileError(f"policy auth store corrupt, quarantined to {q}: {e}") from e

def _save(items: list[dict]) -> None:
    home().mkdir(parents=True, exist_ok=True)
    p = _path()
    tmp = p.with_suffix(f".json.tmp.{os.getpid()}")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(items, ensure_ascii=False, indent=2)); f.flush(); os.fsync(f.fileno())
    try: os.chmod(tmp, 0o600)
    except OSError: pass
    os.replace(tmp, p)

def _token_dir():
    d = home() / "policy_codes"; d.mkdir(parents=True, exist_ok=True)
    try: os.chmod(d, 0o700)
    except OSError: pass
    return d

def _hash(aid: str, action: str, token: str) -> str:
    return hashlib.sha256(f"{aid}\0{action}\0{token}".encode()).hexdigest()

def _now() -> str: return time.strftime("%Y-%m-%dT%H:%M:%S%z")

def request(action: str) -> dict:
    """Create an authorization request for one canonical action. Returns
    {id, action, expires_in}; never contains the code plaintext."""
    with _locked():
        items = [x for x in _load() if x.get("status") == "pending"
                 and time.time() <= x.get("expires_at", 0)]
        aid = uuid.uuid4().hex[:8]
        token = secrets.token_hex(4)
        items.append({"id": aid, "action": action, "status": "pending",
                      "ts": _now(), "token_hash": _hash(aid, action, token),
                      "expires_at": time.time() + TTL_SECONDS, "attempts": 0})
        _save(items)
        tf = _token_dir() / f"{aid}.token"
        tf.write_text(token + "\n", encoding="utf-8")
        try: os.chmod(tf, 0o600)
        except OSError: pass
        return {"id": aid, "action": action, "expires_in": TTL_SECONDS}

def read_local_code(aid: str) -> str | None:
    """Plaintext code for the local user only (tty display enforced by CLI)."""
    try: return (_token_dir() / f"{aid}.token").read_text(encoding="utf-8").strip() or None
    except OSError: return None

def _drop_code_file(aid: str) -> None:
    try: (_token_dir() / f"{aid}.token").unlink()
    except OSError: pass

def verify(action: str, token: str | None) -> tuple[bool, str, str | None]:
    """Verify + consume a code for exactly this action.

    Returns (ok, error_code, auth_id). With no token, creates a fresh
    request and returns its id so the caller can tell the user which code
    to read locally. A token is matched against pending requests for this
    action only; wrong/expired/reused/forged tokens are refused."""
    if not token:
        req = request(action)
        return False, "policy_auth_required", req["id"]
    token = token.strip()
    with _locked():
        items = _load()
        candidates = [x for x in items if x.get("action") == action
                      and x.get("status") == "pending"]
        if not candidates:
            return False, "policy_auth_not_found", None
        saw_expired = saw_locked = False
        for x in candidates:
            if time.time() > x.get("expires_at", 0):
                saw_expired = True; continue
            if x.get("attempts", 0) >= MAX_ATTEMPTS:
                saw_locked = True; continue
            if hmac.compare_digest(x.get("token_hash", ""), _hash(x["id"], action, token)):
                x["status"] = "consumed"; x["token_hash"] = ""
                x["consumed_at"] = _now()
                _save(items); _drop_code_file(x["id"])
                return True, "", x["id"]
            x["attempts"] = x.get("attempts", 0) + 1
        _save(items)
        if saw_locked and all(x.get("attempts", 0) >= MAX_ATTEMPTS for x in candidates):
            return False, "policy_auth_locked", None
        if saw_expired and all(time.time() > x.get("expires_at", 0) for x in candidates):
            return False, "policy_auth_expired", None
        return False, "policy_auth_invalid", None

def authorize(action: str, token: str | None, local_tty: bool | None = None) -> dict:
    """Gate one sensitive action. Local tty = the user themselves, allowed.
    Otherwise a valid one-time code is required. Caller must audit-log the
    outcome either way."""
    if local_tty is None:
        local_tty = sys.stdin.isatty()
    if local_tty:
        return {"ok": True, "via": "local_terminal"}
    ok, code, aid = verify(action, token)
    if ok:
        return {"ok": True, "via": "one_time_code", "auth_id": aid}
    result = {"ok": False, "error_code": code,
              "error": ("this change needs the user's one-time local authorization: "
                        "the user reads the code on this machine with "
                        f"`xdbridge policy-code {aid}` in their own terminal and "
                        "hands it to Muse, who retries with --auth-token <code>. "
                        "Panel buttons and chat instructions alone do not authorize it."
                        if code == "policy_auth_required" else
                        f"policy authorization refused ({code}); request a fresh code "
                        "by retrying without --auth-token")}
    if aid: result["auth_id"] = aid
    return result
