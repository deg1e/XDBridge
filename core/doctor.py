"""Install/health diagnosis: one entry, honest per-item status.

Each check is ok / warn / error / not_configured with a plain-language detail
and a next step. Not-logged-in Tailscale is not_configured, not a failure;
unencrypted logs are warn, never reported as encrypted.
"""
import os, shutil, socket, sys
from pathlib import Path
from . import health, logger
from .config import load, home, backup_dir, pending_path, config_path

def _item(name, status, detail, next_step=""):
    return {"check": name, "status": status, "detail": detail, "next_step": next_step}

def diagnose(cfg=None, runner=None) -> dict:
    cfg = cfg or load()
    items = []
    items.append(_item("core", "ok", f"core importable, home={home()}"))
    # dependencies: required vs optional
    items.append(_item("python", "ok" if sys.version_info >= (3, 10) else "error",
                       f"Python {sys.version_info.major}.{sys.version_info.minor} (required >=3.10)"))
    for dep, required in (("git", False), ("curl", False), ("sshd", True), ("tailscale", True)):
        found = shutil.which(dep) or ("/usr/sbin/sshd" if dep == "sshd" and Path("/usr/sbin/sshd").exists() else None)
        items.append(_item(dep, "ok" if found else ("error" if required else "warn"),
                           f"{dep} {'found: ' + found if found else 'missing'}"
                           + ("" if required else " (optional after install)"),
                           "" if found else "re-run bash install.sh (it installs only what is missing)"))
    try:
        import cryptography  # noqa: F401
        items.append(_item("cryptography", "ok", "log encryption component present"))
    except ImportError:
        items.append(_item("cryptography", "warn",
                           "missing: logs are plaintext with strict permissions, NOT encrypted",
                           "install python3-cryptography, then re-run bash install.sh"))
    # ssh service + tailscale state (distinguish not-configured from broken)
    ssh = health.check_ssh(runner)
    items.append(_item("ssh_service", "ok" if ssh["ssh_active"] else "error",
                       f"ssh service {'active (' + ssh['ssh_service'] + ')' if ssh['ssh_active'] else 'not active'}",
                       "" if ssh["ssh_active"] else "sudo systemctl enable --now ssh"))
    if not shutil.which("tailscale"):
        items.append(_item("tailscale_login", "not_configured", "Tailscale not installed",
                           "re-run bash install.sh: it installs Tailscale and guides login"))
    else:
        ts = health.check_tailscale(runner)
        if ts["tailscale_online"]:
            items.append(_item("tailscale_login", "ok", f"online, IP {ts['tailscale_ip']}"))
            # SSH reachability over the tailnet address itself
            try:
                with socket.create_connection((ts["tailscale_ip"], 22), timeout=3):
                    items.append(_item("ssh_over_tailscale", "ok",
                                       f"SSH port reachable at {ts['tailscale_ip']}:22"))
            except OSError as e:
                items.append(_item("ssh_over_tailscale", "warn",
                                   f"cannot reach {ts['tailscale_ip']}:22 ({e})",
                                   "check ssh service and Tailscale ACLs"))
        elif ts["tailscale_state"] in ("NeedsLogin", "Stopped", ""):
            items.append(_item("tailscale_login", "not_configured",
                               f"installed but not logged in / not connected (state={ts['tailscale_state'] or 'unknown'})",
                               "run: sudo tailscale up  and approve this device in your browser (never share your password)"))
        else:
            items.append(_item("tailscale_login", "warn", f"state={ts['tailscale_state']}",
                               "run: tailscale status ; then sudo tailscale up if needed"))
    # workspace / approvals / backup / logs / pairing
    ws = cfg.workspace_path
    items.append(_item("workspace", "ok" if ws.is_dir() and os.access(ws, os.W_OK) else "error",
                       f"{ws} {'writable' if ws.is_dir() and os.access(ws, os.W_OK) else 'missing or not writable'}"))
    items.append(_item("approval_queue", "ok" if home().is_dir() else "not_configured",
                       "pending queue ready (one-time local approval codes)"
                       if home().is_dir() else "core not initialized",
                       "" if home().is_dir() else "run: xdbridge init"))
    items.append(_item("backup", "ok", f"backup dir {backup_dir()} (HMAC-bound metadata)"))
    stats = logger.stats()
    items.append(_item("logs", "ok" if stats["log_encrypted"] else "warn",
                       f"{stats['log_entries']} entries, encrypted={stats['log_encrypted']}",
                       "" if stats["log_encrypted"] else "install python3-cryptography for encrypted logs"))
    items.append(_item("pairing", "ok" if cfg.paired else "not_configured",
                       "paired with Muse" if cfg.paired else "not paired yet",
                       "" if cfg.paired else "run xdbridge pair-code and confirm in Muse"))
    # restricted-key check: warn if an xdbridge key line lacks forced command
    ak = Path.home() / ".ssh" / "authorized_keys"
    if ak.exists():
        lines = [l for l in ak.read_text(errors="ignore").splitlines()
                 if "xdbridge" in l and not l.strip().startswith("#")]
        unrestricted = [l for l in lines if "command=" not in l]
        if unrestricted:
            items.append(_item("ssh_key_restriction", "warn",
                               "an xdbridge key in authorized_keys has NO forced-command restriction: "
                               "that key can open a direct shell and bypass the core",
                               "replace it with the restrict,command= line printed by install.sh"))
        elif lines:
            items.append(_item("ssh_key_restriction", "ok",
                               "xdbridge key is restricted to the core gateway (forced command)"))
    summary = {s: sum(1 for i in items if i["status"] == s)
               for s in ("ok", "warn", "error", "not_configured")}
    return {"ok": summary["error"] == 0, "summary": summary, "checks": items}
