import hashlib, hmac, json, os, secrets, shutil, tarfile, time
from pathlib import Path
from .config import _atomic_write, backup_dir, home, load

_META_VERSION = 2
_INTEGRITY_FIELDS = ("version", "backup", "original", "ts", "task_id",
                     "result", "kind", "sha256", "size")

def _backup_key(create: bool = False) -> bytes | None:
    """Local HMAC key for backup metadata. Stored outside the backup dir,
    0600, so editing a .json sidecar alone cannot forge a valid binding."""
    home().mkdir(parents=True, exist_ok=True)
    try: os.chmod(home(), 0o700)
    except OSError: pass
    p = home() / "backup.key"
    if p.is_symlink():
        raise PermissionError("backup integrity key must not be a symlink")
    if not p.exists():
        if not create:
            return None
        try:
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(secrets.token_hex(32)); f.flush(); os.fsync(f.fileno())
    try: os.chmod(p, 0o600)
    except OSError: pass
    try:
        key = bytes.fromhex(p.read_text(encoding="utf-8").strip())
    except (OSError, ValueError) as e:
        raise PermissionError("backup integrity key is unreadable or corrupt") from e
    if len(key) < 32:
        raise PermissionError("backup integrity key is too short")
    return key

def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def _meta_mac(meta: dict, key: bytes) -> str:
    canonical = {field: meta.get(field) for field in _INTEGRITY_FIELDS}
    payload = json.dumps(canonical, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hmac.new(key, payload, hashlib.sha256).hexdigest()

def _verify_meta(backup_path: Path, meta: dict) -> None:
    """Verify content hash + HMAC binding among backup file, original path,
    kind, timestamp and task. Legacy/unsigned metadata is unverifiable and
    therefore refused rather than trusted."""
    if not isinstance(meta, dict) or meta.get("version") != _META_VERSION:
        raise PermissionError("backup metadata has no verifiable integrity record")
    recorded_backup = Path(str(meta.get("backup", ""))).expanduser()
    if recorded_backup.resolve() != backup_path.resolve():
        raise PermissionError("backup metadata does not match the backup file")
    kind = meta.get("kind")
    if kind not in ("file", "dir"):
        raise PermissionError("backup metadata kind is invalid")
    if (kind == "dir") != str(backup_path).endswith(".tar.gz"):
        raise PermissionError("backup metadata kind does not match the backup file")
    if not backup_path.is_file() or backup_path.is_symlink():
        raise PermissionError("backup file is missing or is a symlink")
    if meta.get("size") != backup_path.stat().st_size:
        raise PermissionError("backup file size does not match its metadata")
    if not hmac.compare_digest(str(meta.get("sha256", "")), _file_sha256(backup_path)):
        raise PermissionError("backup file content hash does not match its metadata")
    key = _backup_key(create=False)
    if key is None:
        raise PermissionError("backup integrity key is missing; metadata cannot be verified")
    if not hmac.compare_digest(str(meta.get("integrity", "")), _meta_mac(meta, key)):
        raise PermissionError("backup metadata integrity check failed")

def backup_before(path: str | Path, task_id: str | None = None) -> dict | None:
    """Back up one existing file or directory. Returns None if there is
    nothing to back up; raises OSError if the backup itself fails (callers
    must abort the edit). Directories are archived as .tar.gz."""
    src = Path(path).expanduser()
    if src.is_symlink() or not src.exists(): return None
    d = backup_dir(); d.mkdir(parents=True, exist_ok=True)
    try: os.chmod(d, 0o700)
    except OSError: pass
    stamp = time.strftime("%Y%m%d-%H%M%S")
    if src.is_dir():
        dest = d / f"{stamp}__{src.name}.tar.gz"
        n = 1
        while dest.exists(): n += 1; dest = d / f"{stamp}-{n}__{src.name}.tar.gz"
        with tarfile.open(dest, "w:gz") as tar:
            tar.add(src, arcname=src.name)
        kind = "dir"
    elif src.is_file():
        dest = d / f"{stamp}__{src.name}"
        n = 1
        while dest.exists(): n += 1; dest = d / f"{stamp}-{n}__{src.name}"
        shutil.copy2(src, dest)
        kind = "file"
    else:
        return None
    try: os.chmod(dest, 0o600)
    except OSError: pass
    meta = {"version": _META_VERSION, "backup": str(dest),
            "original": str(src.resolve()), "ts": stamp,
            "task_id": task_id, "result": "ok", "kind": kind,
            "sha256": _file_sha256(dest), "size": dest.stat().st_size}
    meta["integrity"] = _meta_mac(meta, _backup_key(create=True))
    _atomic_write(Path(str(dest) + ".json"),
                  json.dumps(meta, ensure_ascii=False, indent=2))
    return meta

def list_backups() -> list[dict]:
    d = backup_dir()
    if not d.exists(): return []
    out = []
    for m in sorted(d.glob("*.json")):
        try:
            meta = json.loads(m.read_text(encoding="utf-8"))
            backup_path = Path(str(m)[:-len(".json")])
            try:
                _verify_meta(backup_path, meta)
                meta = {**meta, "integrity_valid": True}
            except Exception as e:
                meta = {**meta, "integrity_valid": False,
                        "integrity_error": str(e)}
            out.append(meta)
        except Exception:
            pass
    return out

def _inside(path: Path, root: Path) -> bool:
    try: path.resolve().relative_to(root.resolve()); return True
    except (ValueError, OSError): return False

def restore(backup_path: str, workspace: Path | None = None) -> dict:
    """XB-08: restore only from our backup dir, only onto a target inside the
    workspace. Tampered metadata, path traversal and symlinks are refused.
    Directory backups extract member-by-member with traversal checks."""
    bp = Path(backup_path).expanduser()
    if bp.is_symlink() or not _inside(bp, backup_dir()):
        raise PermissionError("backup file must live inside the XDBridge backup directory")
    meta_file = Path(str(bp) + ".json")
    if meta_file.is_symlink() or not meta_file.exists(): raise FileNotFoundError("backup metadata not found")
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError("backup metadata is corrupt or unverifiable") from e
    _verify_meta(bp, meta)
    ws = workspace if workspace is not None else load().workspace_path
    original = Path(meta["original"]).expanduser()
    if original.is_symlink() or not _inside(original, ws):
        raise PermissionError("restore target is outside the allowed workspace")
    original = original.resolve()
    safety = backup_before(original)  # back up the current version before restoring
    original.parent.mkdir(parents=True, exist_ok=True)
    if meta.get("kind") == "dir" or str(bp).endswith(".tar.gz"):
        with tarfile.open(bp, "r:gz") as tar:
            members = tar.getmembers()
            for m in members:
                target = (original.parent / m.name).resolve()
                if not _inside(target, ws) or m.issym() or m.islnk():
                    raise PermissionError(f"unsafe archive member: {m.name}")
            if original.exists(): shutil.rmtree(original)
            tar.extractall(original.parent, members=members, filter="data")
    else:
        shutil.copy2(bp, original)
    return {"restored": str(original), "from": str(bp), "pre_restore_backup": safety}

def edit_file(path: str, content: str, cfg, task_id: str | None = None) -> dict:
    """Dedicated file-edit interface: core owns backup + atomic write + audit.

    This is the covered path for file edits. Arbitrary programs (python,
    shell redirection, other tools) that write files are NOT auto-backed-up
    unless backup_targets() recognizes the command shape; use edit-file.
    Respects read-only mode; target must stay inside the workspace."""
    from . import logger, events
    import uuid
    task_id = task_id or uuid.uuid4().hex[:8]
    ws = cfg.workspace_path
    p = Path(path).expanduser()
    if not p.is_absolute(): p = ws / p
    if p.is_symlink() or not _inside(p, ws):
        return {"ok": False, "error_code": "path_escape", "task_id": task_id,
                "error": "edit-file target must stay inside the workspace"}
    p = p.resolve()
    if cfg.read_only:
        return {"ok": False, "error_code": "read_only", "task_id": task_id,
                "error": "read-only mode is on; user must turn it off or approve the edit"}
    created = not p.exists()
    try:
        meta = backup_before(p, task_id=task_id)
    except OSError as e:
        return {"ok": False, "error_code": "backup_failed", "task_id": task_id, "error": str(e)}
    events.emit("task_started", task_id, command=f"edit-file {p.name}", human=f"edit {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".xdbridge-tmp.{os.getpid()}")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, p)
    logger.append({"command": f"edit-file {p}", "human": f"edit-file {p.name}",
                   "source": "muse", "decision": "allow", "result": "ok", "task_id": task_id})
    events.emit("task_completed", task_id, command=f"edit-file {p.name}", exit_code=0)
    return {"ok": True, "path": str(p), "created": created, "backup": meta, "task_id": task_id}
