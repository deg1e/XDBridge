"""Managed SSH key registry + authorized_keys parsing for doctor.

Doctor must not guess which authorized_keys lines are XDBridge's by looking
for "xdbridge" in the comment (a renamed comment would hide an unrestricted
key — a security false negative). Instead, install guidance has the user
register Muse's public key once (`xdbridge register-key '<pubkey line>'`,
local terminal only); the core stores its OpenSSH SHA256 fingerprint.
Doctor then matches authorized_keys entries by fingerprint, whatever the
comment says, and verifies each managed entry really carries
`restrict` + a forced command pointing at the xdbridge gateway.
"""
import base64, binascii, hashlib, json, os, re
from pathlib import Path
from .config import home, _atomic_write, quarantine, CorruptFileError

KEY_TYPES = ("ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256",
             "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521",
             "sk-ssh-ed25519@openssh.com", "sk-ecdsa-sha2-nistp256@openssh.com")

def fingerprint(blob_b64: str) -> str | None:
    """OpenSSH SHA256 fingerprint (SHA256:<base64, no padding>) or None."""
    try:
        raw = base64.b64decode(blob_b64, validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(raw) < 16:
        return None
    return "SHA256:" + base64.b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")

def _registry_path() -> Path:
    return home() / "managed_keys.json"

def load_registry() -> list[dict]:
    p = _registry_path()
    if not p.exists(): return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, list): raise ValueError("managed key registry is not a list")
        return data
    except (json.JSONDecodeError, ValueError, OSError) as e:
        q = quarantine(p)
        raise CorruptFileError(f"managed key registry corrupt, quarantined to {q}: {e}") from e

def register(pubkey_line: str) -> dict:
    """Register one public key line (options prefix allowed, ignored).
    Returns {fingerprint, key_type, already_registered}."""
    entry = parse_line(pubkey_line)
    if entry is None or not entry["fingerprint"]:
        raise ValueError("not a valid OpenSSH public key line")
    items = load_registry()
    for x in items:
        if x.get("fingerprint") == entry["fingerprint"]:
            return {"fingerprint": entry["fingerprint"], "key_type": entry["key_type"],
                    "already_registered": True}
    items.append({"fingerprint": entry["fingerprint"], "key_type": entry["key_type"],
                  "comment": entry["comment"]})
    home().mkdir(parents=True, exist_ok=True)
    _atomic_write(_registry_path(), json.dumps(items, ensure_ascii=False, indent=2))
    return {"fingerprint": entry["fingerprint"], "key_type": entry["key_type"],
            "already_registered": False}

def parse_line(line: str) -> dict | None:
    """Parse one authorized_keys / pubkey line into
    {options, key_type, blob, comment, fingerprint} or None."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    m = re.search(r"(?<![\w@.-])(" + "|".join(re.escape(t) for t in KEY_TYPES) + r")\s+([A-Za-z0-9+/=]{20,})(?:\s+(.*))?$", line)
    if not m:
        return None
    options = line[:m.start()].strip()
    return {"options": options, "key_type": m.group(1), "blob": m.group(2),
            "comment": (m.group(3) or "").strip(),
            "fingerprint": fingerprint(m.group(2))}

def _option_flags(options: str) -> list[str]:
    """Split authorized_keys options on commas outside quotes."""
    flags, cur, quoted = [], "", False
    for ch in options:
        if ch == '"':
            quoted = not quoted; cur += ch
        elif ch == "," and not quoted:
            flags.append(cur.strip()); cur = ""
        else:
            cur += ch
    if cur.strip(): flags.append(cur.strip())
    return flags

def restriction_status(entry: dict, gateway_name: str = "xdbridge-gateway") -> tuple[bool, str]:
    """(is_safely_restricted, reason). Safe means: `restrict` present AND a
    forced command whose program basename is the xdbridge gateway. A wrong
    forced command or missing restrict is NOT safe."""
    flags = _option_flags(entry.get("options", ""))
    has_restrict = "restrict" in flags
    command = None
    for f in flags:
        if f.startswith("command="):
            command = f[len("command="):].strip().strip('"')
    if command is None:
        return False, "no forced command (direct shell possible)"
    prog = command.split()[0] if command.split() else ""
    if Path(prog).name != gateway_name:
        return False, f"forced command is not the xdbridge gateway ({prog or 'empty'})"
    if not has_restrict:
        return False, "forced command present but `restrict` missing (forwarding/pty not disabled)"
    return True, "restrict + gateway forced command"

def audit_authorized_keys(ak_path: Path | None = None) -> dict:
    """Match authorized_keys against the fingerprint registry.

    Returns {registered: n, entries: [{fingerprint, safe, reason, comment}],
    duplicates: [fingerprints seen >1 time], legacy_unregistered: lines that
    mention xdbridge but are not registered (heuristic, reported separately
    and never treated as proof of safety), ak_exists: bool}."""
    ak = ak_path or (Path.home() / ".ssh" / "authorized_keys")
    registry = load_registry()
    known = {x["fingerprint"] for x in registry if x.get("fingerprint")}
    result = {"registered": len(known), "entries": [], "duplicates": [],
              "legacy_unregistered": 0, "ak_exists": ak.exists()}
    if not ak.exists():
        return result
    seen: dict[str, int] = {}
    for line in ak.read_text(errors="ignore").splitlines():
        entry = parse_line(line)
        if entry is None or not entry["fingerprint"]:
            continue
        if entry["fingerprint"] in known:
            seen[entry["fingerprint"]] = seen.get(entry["fingerprint"], 0) + 1
            safe, reason = restriction_status(entry)
            result["entries"].append({"fingerprint": entry["fingerprint"],
                                      "safe": safe, "reason": reason,
                                      "comment": entry["comment"]})
        elif "xdbridge" in line:
            result["legacy_unregistered"] += 1
    result["duplicates"] = [fp for fp, n in seen.items() if n > 1]
    return result
