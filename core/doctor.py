"""Install/health diagnosis: one entry, honest per-item status.

Each check is ok / warn / error / not_configured with a plain-language detail
and a next step. Checks verify real function, not mere existence: backup
metadata is HMAC-verified, the approval queue is actually read, the audit
log is written/read/chain-verified, the gateway file must be executable,
SSH must really be running, and managed SSH keys are matched by registered
fingerprint (never by comment text) with their restriction verified.
Not-logged-in Tailscale is not_configured, not a failure; unencrypted logs
are warn, never reported as encrypted.
"""
import os, shutil, socket, stat, sys
from pathlib import Path
from . import health, logger, pending, backup, keys
from .config import load, home, backup_dir, CorruptFileError

def _item(name, status, detail, next_step=""):
    return {"check": name, "status": status, "detail": detail, "next_step": next_step}

def _perm(path: Path) -> int | None:
    try: return stat.S_IMODE(path.stat().st_mode)
    except OSError: return None

def diagnose(cfg=None, runner=None) -> dict:
    cfg = cfg or load()
    items = []
    items.append(_item("core", "ok", f"core importable, home={home()}"))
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
    ws = cfg.workspace_path
    items.append(_item("workspace", "ok" if ws.is_dir() and os.access(ws, os.W_OK) else "error",
                       f"{ws} {'writable' if ws.is_dir() and os.access(ws, os.W_OK) else 'missing or not writable'}"))
    try:
        queue = pending.list_pending()
        items.append(_item("approval_queue", "ok",
                           f"queue readable, {len(queue)} pending (one-time local approval codes)"))
    except CorruptFileError as e:
        items.append(_item("approval_queue", "error", f"queue unreadable: {e}",
                           "inspect the quarantined file; do not delete audit data blindly"))
    bd = backup_dir()
    if not bd.is_dir():
        items.append(_item("backup", "not_configured", f"backup dir {bd} does not exist yet",
                           "created on first backup / install"))
    else:
        problems = []
        if (_perm(bd) or 0) & 0o077: problems.append(f"backup dir permissions {oct(_perm(bd))} (want 0700)")
        key_path = home() / "backup.key"
        backups = backup.list_backups()
        if backups and not key_path.exists():
            problems.append("backup.key missing: existing backup metadata cannot be verified")
        elif key_path.exists() and (_perm(key_path) or 0) & 0o077:
            problems.append(f"backup.key permissions {oct(_perm(key_path))} (want 0600)")
        invalid = [b for b in backups if not b.get("integrity_valid", True)]
        if invalid:
            problems.append(f"{len(invalid)}/{len(backups)} backup(s) fail integrity verification")
        items.append(_item("backup", "warn" if problems else "ok",
                           "; ".join(problems) if problems else
                           f"{bd} (0700), key 0600, {len(backups)} backup(s) integrity-verified",
                           "fix permissions / investigate invalid backups" if problems else ""))
    try:
        logger.append({"command": "doctor", "human": "doctor log probe",
                       "source": "doctor", "decision": "doctor_probe", "result": "ok"})
        entries = logger.read_all()
        chain_ok, chain_msg = logger.verify()
        stats = logger.stats()
        if not chain_ok:
            items.append(_item("logs", "error", f"hash chain verification failed: {chain_msg}",
                               "treat the audit log as tampered/corrupt; investigate before trusting it"))
        elif not stats["log_encrypted"]:
            items.append(_item("logs", "warn",
                               f"{len(entries)} entries readable, chain ok, but NOT encrypted (plaintext, strict permissions)",
                               "install python3-cryptography for encrypted logs"))
        else:
            items.append(_item("logs", "ok",
                               f"{len(entries)} entries, encrypted, write/read/chain-verify ok"))
    except Exception as e:
        items.append(_item("logs", "error", f"log write/read/verify failed: {e}"))
    items.append(_item("pairing", "ok" if cfg.paired else "not_configured",
                       "paired with Muse" if cfg.paired else "not paired yet",
                       "" if cfg.paired else "run xdbridge pair-code and confirm in Muse"))
    gw = Path.home() / ".local" / "bin" / "xdbridge-gateway"
    if gw.is_file() and os.access(gw, os.X_OK):
        items.append(_item("gateway", "ok", f"{gw} exists and is executable"))
    elif gw.exists():
        items.append(_item("gateway", "error", f"{gw} exists but is NOT executable",
                           "chmod +x ~/.local/bin/xdbridge-gateway or re-run bash install.sh"))
    else:
        items.append(_item("gateway", "not_configured", f"{gw} not installed",
                           "re-run bash install.sh"))
    try:
        audit = keys.audit_authorized_keys()
    except CorruptFileError as e:
        audit = None
        items.append(_item("ssh_key_restriction", "error", f"managed key registry corrupt: {e}",
                           "inspect the quarantined registry file"))
    if audit is not None:
        if audit["registered"] == 0:
            detail = "no Muse key fingerprint registered: doctor cannot identify the managed key"
            if audit["legacy_unregistered"]:
                detail += (f"; {audit['legacy_unregistered']} authorized_keys line(s) mention "
                           "xdbridge but are unregistered (comment match is not proof of restriction)")
            items.append(_item("ssh_key_restriction", "not_configured", detail,
                               "in a local terminal: xdbridge register-key '<Muse public key line>'"))
        elif not audit["ak_exists"] or not audit["entries"]:
            items.append(_item("ssh_key_restriction", "warn",
                               f"{audit['registered']} key(s) registered but none found in authorized_keys: "
                               "Muse cannot connect (or the key was revoked)",
                               "add the restrict,command= line printed by install.sh"))
        else:
            unsafe = [e for e in audit["entries"] if not e["safe"]]
            notes = []
            if audit["duplicates"]:
                notes.append(f"{len(audit['duplicates'])} managed key(s) duplicated in authorized_keys")
            if audit["legacy_unregistered"]:
                notes.append(f"{audit['legacy_unregistered']} unregistered line(s) mention xdbridge")
            if unsafe:
                items.append(_item("ssh_key_restriction", "warn",
                                   "; ".join([f"managed key {e['fingerprint'][:19]} unsafe: {e['reason']}"
                                              for e in unsafe] + notes),
                                   "replace with: restrict,command=\"~/.local/bin/xdbridge-gateway\" <key>"))
            else:
                items.append(_item("ssh_key_restriction", "warn" if notes else "ok",
                                   f"{len(audit['entries'])} managed key entries restricted "
                                   "(restrict + gateway forced command, matched by fingerprint)"
                                   + ("; " + "; ".join(notes) if notes else "")))
    summary = {s: sum(1 for i in items if i["status"] == s)
               for s in ("ok", "warn", "error", "not_configured")}
    return {"ok": summary["error"] == 0, "summary": summary, "checks": items}
