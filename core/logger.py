"""Audit log: dedicated directory ~/.xdbridge/logs/ (700), files 600.
With cryptography available, stored AESGCM-encrypted (key ~/.xdbridge/logs.key, 600);
without it, falls back to plaintext with strict permissions and is_encrypted()
honestly returns False — never pretend to be encrypted.
The hash chain remains verifiable after decryption. The legacy
~/.xdbridge/audit.jsonl is migrated automatically / read compatibly.

Rotation: when the current file audit.jsonl(.enc) hits the entry or size
threshold (default 1000 entries / 1MB; tunable via config log_max_entries /
log_max_bytes, temporarily overridable via XDBRIDGE_LOG_MAX_ENTRIES /
XDBRIDGE_LOG_MAX_BYTES), it is archived as audit-YYYYMMDD-HHMMSS.jsonl(.enc)
still inside logs/; the new file's first prev links to the old file's last
hash, so the chain is continuous across files.
Paged reads decrypt only the needed slice, avoiding full decryption stalls."""
import base64, fcntl, hashlib, json, os, re, time
from contextlib import contextmanager
from pathlib import Path
from .config import log_dir, log_path, encrypted_log_path, legacy_log_path, log_key_path, home, load

GENESIS = "0" * 64
DEFAULT_MAX_ENTRIES = 1000
DEFAULT_MAX_BYTES = 1024 * 1024
_ARCHIVE_RE = re.compile(r"^audit-\d{8}-\d{6}(?:-\d+)?\.jsonl(\.enc)?$")
try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except Exception:
    AESGCM = None

def crypto_available() -> bool: return AESGCM is not None
def is_encrypted() -> bool:
    return crypto_available() and (encrypted_log_path().exists() or not log_path().exists())

def _thresholds() -> tuple[int, int]:
    cfg = load()
    entries = int(os.environ.get("XDBRIDGE_LOG_MAX_ENTRIES") or getattr(cfg, "log_max_entries", DEFAULT_MAX_ENTRIES) or DEFAULT_MAX_ENTRIES)
    nbytes = int(os.environ.get("XDBRIDGE_LOG_MAX_BYTES") or getattr(cfg, "log_max_bytes", DEFAULT_MAX_BYTES) or DEFAULT_MAX_BYTES)
    return max(1, entries), max(1, nbytes)

def _hash(entry: dict) -> str:
    payload = json.dumps(entry, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()

def _ensure_dirs():
    home().mkdir(parents=True, exist_ok=True)
    log_dir().mkdir(parents=True, exist_ok=True)
    for d in (home(), log_dir()):
        try: os.chmod(d, 0o700)
        except OSError: pass

def _key() -> bytes:
    _ensure_dirs(); kp = log_key_path()
    if kp.exists():
        return base64.b64decode(kp.read_text(encoding="utf-8").strip())
    key = AESGCM.generate_key(bit_length=256)
    kp.write_text(base64.b64encode(key).decode(), encoding="utf-8")
    os.chmod(kp, 0o600)
    return key

def _encrypt_line(entry: dict) -> str:
    nonce = os.urandom(12)
    ct = AESGCM(_key()).encrypt(nonce, json.dumps(entry, ensure_ascii=False).encode(), None)
    return base64.b64encode(nonce + ct).decode()

def _decrypt_line(line: str) -> dict:
    raw = base64.b64decode(line)
    pt = AESGCM(_key()).decrypt(raw[:12], raw[12:], None)
    return json.loads(pt.decode())

def _lines(p: Path) -> list[str]:
    if not p.exists(): return []
    return [x for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]

def _decode(p: Path, line: str) -> dict:
    return _decrypt_line(line) if p.name.endswith(".enc") else json.loads(line)

def _read_file(p: Path) -> list[dict]:
    return [_decode(p, x) for x in _lines(p)]

def _current_path() -> Path:
    return encrypted_log_path() if crypto_available() else log_path()

def archive_paths() -> list[Path]:
    """Archive files in ascending time order (sorted by filename timestamp)."""
    if not log_dir().exists(): return []
    def key(p: Path):
        m = re.match(r"^audit-(\d{8}-\d{6})(?:-(\d+))?\.jsonl", p.name)
        return (m.group(1), int(m.group(2) or 0))
    return sorted((p for p in log_dir().iterdir() if _ARCHIVE_RE.match(p.name)), key=key)

def _all_paths() -> list[Path]:
    paths = archive_paths()
    # Compatibility: if encryption is available but the old plaintext current file still exists, read it too (pre-migration)
    for p in (log_path(), encrypted_log_path()):
        if p.exists() and p not in paths:
            paths.append(p)
    return paths

def _migrate_legacy():
    """Migrate the legacy plaintext log into the current file (keeping entries and hash chain); rename the old file as a backup."""
    legacy = legacy_log_path()
    if not legacy.exists() or legacy.stat().st_size == 0: return
    entries = _read_file(legacy)
    _ensure_dirs(); p = _current_path()
    with p.open("a", encoding="utf-8") as f:
        for e in entries:
            f.write((_encrypt_line(e) if p.name.endswith(".enc")
                     else json.dumps(e, ensure_ascii=False)) + "\n")
    os.chmod(p, 0o600)
    legacy.rename(legacy.with_suffix(".jsonl.migrated"))

def read_all(path: Path | None = None) -> list[dict]:
    if path is not None: return _read_file(path)
    _migrate_legacy()
    out: list[dict] = []
    for p in _all_paths():
        out.extend(_read_file(p))
    return out

def count_entries() -> int:
    _migrate_legacy()
    return sum(len(_lines(p)) for p in _all_paths())

def stats() -> dict:
    _migrate_legacy()
    archives = archive_paths()
    return {"log_entries": sum(len(_lines(p)) for p in _all_paths()),
            "log_archives": len(archives),
            "log_encrypted": is_encrypted(),
            "log_dir": str(log_dir())}

def read_page(limit: int = 20, offset: int = 0) -> list[dict]:
    """Latest page: skip the newest offset entries, take the limit before them,
    return in ascending time order. Decrypts only the needed slice."""
    _migrate_legacy()
    limit, offset = max(0, limit), max(0, offset)
    if limit == 0: return []
    need_end = offset + limit  # entries to cover counting from the end
    chunks: list[list[dict]] = []
    covered = 0
    for p in reversed(_all_paths()):
        lines = _lines(p)
        if covered >= need_end: break
        take = lines[-(need_end - covered):] if need_end - covered < len(lines) else lines
        chunks.append([_decode(p, x) for x in take])
        covered += len(lines)
    entries = [e for chunk in reversed(chunks) for e in chunk]
    return entries[:len(entries) - offset] if offset else entries

def last_hash(path: Path | None = None) -> str:
    if path is not None:
        lines = _lines(path)
        return _decode(path, lines[-1])["hash"] if lines else GENESIS
    _migrate_legacy()
    for p in reversed(_all_paths()):
        lines = _lines(p)
        if lines:
            return _decode(p, lines[-1])["hash"]
    return GENESIS

def _archive_name(current: Path) -> Path:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    suffix = ".jsonl.enc" if current.name.endswith(".enc") else ".jsonl"
    candidate = current.parent / f"audit-{stamp}{suffix}"
    n = 1
    while candidate.exists():
        candidate = current.parent / f"audit-{stamp}-{n}{suffix}"
        n += 1
    return candidate

def _maybe_rotate(current: Path) -> Path | None:
    """Archive the current file if it hit a threshold; return the archive path, else None."""
    if not current.exists() or current.stat().st_size == 0: return None
    max_entries, max_bytes = _thresholds()
    if len(_lines(current)) >= max_entries or current.stat().st_size >= max_bytes:
        target = _archive_name(current)
        current.rename(target)
        try: os.chmod(target, 0o600)
        except OSError: pass
        return target
    return None

def rotate_if_needed() -> Path | None:
    _ensure_dirs(); _migrate_legacy()
    return _maybe_rotate(_current_path())

@contextmanager
def _append_lock():
    _ensure_dirs()
    lf = open(log_dir() / ".append.lock", "a+")
    try:
        fcntl.flock(lf, fcntl.LOCK_EX); yield
    finally:
        fcntl.flock(lf, fcntl.LOCK_UN); lf.close()

def append(event: dict, path: Path | None = None) -> dict:
    with _append_lock():
        return _append_locked(event, path)

def _append_locked(event: dict, path: Path | None = None) -> dict:
    if path is not None:  # test/explicit path: plaintext, same rotation (archive in same directory)
        path.parent.mkdir(parents=True, exist_ok=True)
        prev = last_hash(path)
        if path.exists() and path.stat().st_size:
            max_entries, max_bytes = _thresholds()
            if len(_lines(path)) >= max_entries or path.stat().st_size >= max_bytes:
                path.rename(_archive_name(path))
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **event, "prev": prev}
        entry["hash"] = _hash(entry)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry
    _ensure_dirs(); _migrate_legacy()
    prev = last_hash()
    _maybe_rotate(_current_path())
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **event, "prev": prev}
    entry["hash"] = _hash(entry)
    p = _current_path()
    with p.open("a", encoding="utf-8") as f:
        f.write((_encrypt_line(entry) if p.name.endswith(".enc")
                 else json.dumps(entry, ensure_ascii=False)) + "\n")
    try: os.chmod(p, 0o600)
    except OSError: pass
    return entry

def verify(path: Path | None = None) -> tuple[bool, str]:
    """Verify the hash chain across all archives plus the current file (continuous across files)."""
    prev = GENESIS
    for i, entry in enumerate(read_all(path), 1):
        if entry.get("prev") != prev: return False, f"entry {i}: prev mismatch"
        copy = dict(entry); h = copy.pop("hash", "")
        if _hash(copy) != h: return False, f"entry {i}: hash mismatch"
        prev = h
    return True, "ok"
