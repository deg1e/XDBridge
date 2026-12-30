"""Keep-awake: prevent auto-sleep while Muse works.

Platform reality (honest limits):
- Linux with systemd: supported via a `systemd-inhibit --what=sleep`
  holder process. No power settings are changed, so turning it off simply
  kills the holder and the user's own sleep setting applies again.
- Windows host / VM guest: the core inside a Linux VM cannot change the
  Windows host's power plan. Reported as unsupported, never faked; the
  host-side setting must be applied by Muse on the host if reachable.
- Anything else: unsupported, explicit failure, nothing changed.
"""
import os, shutil, signal, subprocess, sys
from .config import load_state, update_state, effective_language
from .i18n import t
from . import safety

def _unsupported(cfg, reason: str) -> dict:
    return {"ok": False, "supported": False, "error_code": "keep_awake_unsupported",
            "error": t(effective_language(cfg), "keep_awake_unsupported", reason=reason)}

def status() -> dict:
    pid = load_state().get("keep_awake_pid")
    alive = False
    if pid:
        try: os.kill(pid, 0); alive = True
        except OSError: alive = False
    return {"keep_awake": alive, "pid": pid if alive else None}

def set_keep_awake(on: bool, cfg) -> dict:
    if not on:
        pid = load_state().get("keep_awake_pid")
        stopped = False
        if pid:
            try: os.kill(pid, signal.SIGTERM); stopped = True
            except OSError: pass
            update_state(lambda s: s.pop("keep_awake_pid", None))
        return {"ok": True, "supported": True, "keep_awake": False, "holder_stopped": stopped}
    if sys.platform != "linux":
        return _unsupported(cfg, f"platform {sys.platform}; apply it on the host instead")
    inhibit = safety.resolve_command("systemd-inhibit") or shutil.which("systemd-inhibit", path=safety.TRUSTED_PATH)
    if not inhibit:
        return _unsupported(cfg, "systemd-inhibit not found (non-systemd Linux or Windows host unreachable from the VM)")
    if status()["keep_awake"]:
        return {"ok": True, "supported": True, "keep_awake": True, "already_on": True}
    try:
        proc = subprocess.Popen(
            [inhibit, "--what=sleep", "--who=XDBridge",
             "--why=Muse is working on this machine", "sleep", "infinity"],
            env=safety.clean_env(), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        return _unsupported(cfg, str(e))
    update_state(lambda s: s.__setitem__("keep_awake_pid", proc.pid))
    return {"ok": True, "supported": True, "keep_awake": True, "pid": proc.pid}
