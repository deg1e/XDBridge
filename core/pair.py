import hashlib, secrets, string, time
from .config import load_state, save_state

TTL = 600  # pairing code valid for 10 minutes, single use

def _hash(code: str) -> str: return hashlib.sha256(code.encode()).hexdigest()

def new_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    code = "".join(secrets.choice(alphabet) for _ in range(6))
    state = load_state()
    state["pair"] = {"hash": _hash(code), "expires": time.time() + TTL, "used": False}
    save_state(state)
    return code

def verify(code: str) -> bool:
    state = load_state(); pair = state.get("pair", {})
    ok = (not pair.get("used")) and time.time() < pair.get("expires", 0) and secrets.compare_digest(pair.get("hash",""), _hash(code.strip().upper()))
    if ok:
        pair["used"] = True; state["pair"] = pair; save_state(state)
    return ok
