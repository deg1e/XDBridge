import json, shutil, time
from pathlib import Path
from .config import backup_dir

def backup_before(path: str | Path) -> dict | None:
    src = Path(path).expanduser()
    if not src.exists() or not src.is_file(): return None
    d = backup_dir(); d.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = d / f"{stamp}__{src.name}"
    n = 1
    while dest.exists(): n += 1; dest = d / f"{stamp}-{n}__{src.name}"
    shutil.copy2(src, dest)
    meta = {"backup": str(dest), "original": str(src.resolve()), "ts": stamp}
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

def restore(backup_path: str) -> dict:
    meta_file = Path(backup_path + ".json")
    if not meta_file.exists(): raise FileNotFoundError("backup metadata not found")
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    original = Path(meta["original"])
    safety = backup_before(original)  # back up the current version before restoring
    original.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(backup_path, original)
    return {"restored": str(original), "from": backup_path, "pre_restore_backup": safety}
