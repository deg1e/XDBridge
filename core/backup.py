import json, shutil, time
from pathlib import Path
from .config import backup_dir, load

def backup_before(path: str | Path, task_id: str | None = None) -> dict | None:
    """Back up one existing file. Returns None if there is nothing to back up;
    raises OSError if the backup itself fails (callers must abort the edit)."""
    src = Path(path).expanduser()
    if not src.exists() or not src.is_file(): return None
    d = backup_dir(); d.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = d / f"{stamp}__{src.name}"
    n = 1
    while dest.exists(): n += 1; dest = d / f"{stamp}-{n}__{src.name}"
    shutil.copy2(src, dest)
    meta = {"backup": str(dest), "original": str(src.resolve()), "ts": stamp,
            "task_id": task_id, "result": "ok"}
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
    workspace. Tampered metadata, path traversal and symlinks are refused."""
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
    shutil.copy2(bp, original)
    return {"restored": str(original), "from": str(bp), "pre_restore_backup": safety}
