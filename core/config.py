import fcntl, json, os, socket, time, uuid
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from pathlib import Path

def home() -> Path:
    return Path(os.environ.get("XDBRIDGE_HOME", Path.home() / ".xdbridge")).expanduser()

@dataclass
class Config:
    workspace: str = str(Path.home() / "agent-workspace")
    read_only: bool = True
    timeout_seconds: int = 60
    max_output_chars: int = 20000
    device_name: str = ""
    paired: bool = False
    assistant_name: str = "Muse"
    language: str = ""  # zh/en; empty = detect from LANG/LC_ALL at init
    log_max_entries: int = 1000  # per-log-file entry threshold; rotate/archive when reached
    log_max_bytes: int = 1024 * 1024  # per-log-file size threshold (1MB)

    @property
    def workspace_path(self) -> Path:
        return Path(self.workspace).expanduser().resolve()

def config_path() -> Path: return home() / "config.json"
def log_dir() -> Path: return home() / "logs"
def log_path() -> Path: return log_dir() / "audit.jsonl"
def encrypted_log_path() -> Path: return log_dir() / "audit.jsonl.enc"
def legacy_log_path() -> Path: return home() / "audit.jsonl"
def log_key_path() -> Path: return home() / "logs.key"
def pending_path() -> Path: return home() / "pending.json"
def state_path() -> Path: return home() / "state.json"
def backup_dir() -> Path: return home() / "backups"

def system_info() -> dict:
    """Hostname follows the system; OS name/version come from /etc/os-release."""
    info = {"hostname": socket.gethostname(), "os_name": "", "os_version": ""}
    p = Path(os.environ.get("XDBRIDGE_OS_RELEASE", "/etc/os-release"))
    try:
        data = {}
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip().strip('"').strip("'")
        info["os_name"] = data.get("NAME", "")
        info["os_version"] = data.get("VERSION_ID", "")
    except OSError:
        pass
    return info

def effective_language(cfg: "Config") -> str:
    from .i18n import normalize
    return cfg.language if cfg.language in ("zh", "en") else normalize(None)

class CorruptFileError(RuntimeError):
    """A state/config/queue file is corrupt. It is quarantined, never silently reset."""

def quarantine(p: Path) -> Path:
    dest = p.with_name(p.name + ".corrupt-" + time.strftime("%Y%m%d%H%M%S"))
    n = 1
    while dest.exists(): n += 1; dest = p.with_name(p.name + f".corrupt-{time.strftime('%Y%m%d%H%M%S')}-{n}")
    os.replace(p, dest)
    return dest

def load() -> Config:
    p = config_path()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(data, dict): raise ValueError("config is not an object")
        except (json.JSONDecodeError, ValueError, OSError) as e:
            q = quarantine(p)
            raise CorruptFileError(f"config file corrupt, quarantined to {q}: {e}") from e
        return Config(**{k: v for k, v in data.items() if k in Config.__dataclass_fields__})
    return Config()

def save(cfg: Config) -> Path:
    home().mkdir(parents=True, exist_ok=True)
    try: os.chmod(home(), 0o700)
    except OSError: pass
    log_dir().mkdir(parents=True, exist_ok=True)
    try: os.chmod(log_dir(), 0o700)
    except OSError: pass
    cfg.workspace_path.mkdir(parents=True, exist_ok=True)
    p = config_path()
    lock_file = open(str(p) + ".lock", "a+")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        _atomic_write(p, json.dumps(asdict(cfg), ensure_ascii=False, indent=2))
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN); lock_file.close()
    return p

def _atomic_write(p: Path, text: str) -> None:
    tmp = p.with_suffix(p.suffix + f".tmp.{os.getpid()}.{uuid.uuid4().hex[:6]}")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text); f.flush(); os.fsync(f.fileno())
    try: os.chmod(tmp, 0o600)
    except OSError: pass
    os.replace(tmp, p)
    try:  # fsync the directory so the rename itself is durable
        dfd = os.open(p.parent, os.O_DIRECTORY); os.fsync(dfd); os.close(dfd)
    except OSError: pass

def set_workspace(cfg: "Config", raw_path: str) -> dict:
    """Change the workspace: must be an absolute path (~ allowed); created if missing.
    Returns {old, new, created}. On validation failure raises ValueError with
    args[0] as the error code: not_absolute / not_a_dir / root_not_allowed."""
    expanded = Path(raw_path).expanduser()
    if not expanded.is_absolute():
        raise ValueError("not_absolute")
    target = expanded.resolve()
    if target == Path(target.anchor):
        raise ValueError("root_not_allowed")
    created = not target.exists()
    if not created and not target.is_dir():
        raise ValueError("not_a_dir")
    target.mkdir(parents=True, exist_ok=True)
    old = cfg.workspace
    cfg.workspace = str(target)
    save(cfg)
    return {"old": old, "new": str(target), "created": created}

def set_read_only(cfg: "Config", enabled: bool) -> dict:
    """Toggle read-only mode and persist it. Returns {old, new}."""
    old = cfg.read_only
    cfg.read_only = bool(enabled)
    save(cfg)
    return {"old": old, "new": cfg.read_only}

@contextmanager
def _state_locked():
    home().mkdir(parents=True, exist_ok=True)
    lock_file = open(str(state_path()) + ".lock", "a+")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(lock_file, fcntl.LOCK_UN); lock_file.close()

def load_state() -> dict:
    p = state_path()
    if not p.exists(): return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(data, dict): raise ValueError("state is not an object")
        return data
    except (json.JSONDecodeError, ValueError, OSError) as e:
        q = quarantine(p)
        raise CorruptFileError(f"state file corrupt, quarantined to {q}: {e}") from e

def save_state(state: dict) -> None:
    home().mkdir(parents=True, exist_ok=True)
    _atomic_write(state_path(), json.dumps(state, ensure_ascii=False, indent=2))

def update_state(mutator) -> dict:
    """Locked read-modify-write of state.json; mutator(state) edits in place."""
    with _state_locked():
        state = load_state()
        mutator(state)
        save_state(state)
        return state
