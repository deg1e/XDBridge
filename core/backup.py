import json, os, shutil, tarfile, time
from pathlib import Path
from .config import backup_dir, load

def backup_before(path: str | Path, task_id: str | None = None) -> dict | None:
    """Back up one existing file or directory. Returns None if there is
    nothing to back up; raises OSError if the backup itself fails (callers
    must abort the edit). Directories are archived as .tar.gz."""
    src = Path(path).expanduser()
    if src.is_symlink() or not src.exists(): return None
    d = backup_dir(); d.mkdir(parents=True, exist_ok=True)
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
    meta = {"backup": str(dest), "original": str(src.resolve()), "ts": stamp,
            "task_id": task_id, "result": "ok", "kind": kind}
    (Path(str(dest) + ".json")).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return meta

def list_backups() -> list[dict]:
    d = backup_dir()
    if not d.exists(): return []
    out = []
    for m in sorted(d.glob("*.json")):
        try: out.append(json.loads(m.read_text(encoding="utf-8")))
        except Exception: pass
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
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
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
