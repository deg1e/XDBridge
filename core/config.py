import json, os, socket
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

def load() -> Config:
    p = config_path()
    if p.exists():
        data = json.loads(p.read_text(encoding="utf-8"))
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
    p = config_path(); _atomic_write(p, json.dumps(asdict(cfg), ensure_ascii=False, indent=2))
    return p

def _atomic_write(p: Path, text: str) -> None:
    tmp = p.with_suffix(p.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(text, encoding="utf-8")
    try: os.chmod(tmp, 0o600)
    except OSError: pass
    os.replace(tmp, p)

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

def load_state() -> dict:
    p = state_path()
    if not p.exists(): return {}
    try: return json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError): return {}

def save_state(state: dict) -> None:
    home().mkdir(parents=True, exist_ok=True)
    _atomic_write(state_path(), json.dumps(state, ensure_ascii=False, indent=2))
