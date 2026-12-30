import os, signal, subprocess, time
from .config import Config, load_state, save_state, effective_language, load
from .i18n import t
from . import safety, logger, pending, activity, backup

UNLOCK_MINUTES = (5, 15, 30, 45, 60)

def unlock_active() -> bool:
    """XB-01: this is only the panel unlock window. It is NOT proof that the
    OS sudo credential is still cached; that is checked separately."""
    return time.time() < load_state().get("unlock_until", 0)

def sudo_credential_cached() -> bool:
    """True if sudo would succeed without a password right now (sudo -n true)."""
    sudo = safety.resolve_command("sudo")
    if not sudo: return False
    try:
        r = subprocess.run([sudo, "-n", "true"], env=safety.clean_env(),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False

def lock() -> dict:
    """Close the unlock window and clear the cached sudo credential (sudo -k,
    needs no password). Never collects a password."""
    state = load_state(); state["unlock_until"] = 0; save_state(state)
    cleared = False
    sudo = safety.resolve_command("sudo")
    if sudo:
        try:
            subprocess.run([sudo, "-k"], env=safety.clean_env(),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            cleared = not sudo_credential_cached()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return {"locked": True, "sudo_credential_cleared": cleared}

def run(command: str, cfg: Config, approved: bool = False, source: str = "muse") -> dict:
    decision = safety.check(command, cfg, approved=approved, unlock_active=unlock_active())
    display = safety.redact_command(command)  # logs/activity/pending store only the redacted version
    base = {"command": display, "human": decision.human, "source": source, "decision": decision.action, "reason": decision.reason}
    if decision.action != "allow":
        result = {**base, "ok": False, "exit_code": None, "stdout": "", "stderr": decision.reason, "duration_ms": 0}
        if decision.action == "approval" and not approved:
            item = pending.add(display, decision.human, decision.reason, source)
            activity.set_waiting(display, decision.human)
            result["pending_id"] = item["id"]
            logger.append({**base, "result": "blocked_or_awaiting_approval", "pending_id": item["id"]})
        else:
            logger.append({**base, "result": "blocked_or_awaiting_approval"})
            if decision.action == "block":
                activity.set_completed(display, decision.human, "blocked", False)
        return result
    argv = decision.argv
    if argv and os.path.basename(argv[0]) == "sudo":
        if not sudo_credential_cached():
            lang = effective_language(cfg)
            msg = t(lang, "sudo_credential_missing", name=cfg.assistant_name)
            result = {**base, "ok": False, "exit_code": None, "stdout": "", "stderr": msg,
                      "duration_ms": 0, "error_code": "sudo_credential_missing"}
            logger.append({**base, "result": "sudo_credential_missing"})
            activity.set_completed(display, decision.human, "sudo_credential_missing", False)
            return result
        if "-n" not in argv[1:3]: argv = [argv[0], "-n"] + argv[1:]  # never hang on a password prompt
    backups = []
    for target in safety.backup_targets(argv, cfg.workspace_path):
        meta = backup.backup_before(target)
        if meta: backups.append(meta)
    start = time.time()
    activity.set_running(display, decision.human)
    try:
        proc = subprocess.Popen(argv, cwd=cfg.workspace_path, env=safety.clean_env(),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, start_new_session=True)
    except OSError as e:
        result = {**base, "ok": False, "exit_code": None, "stdout": "", "stderr": str(e),
                  "duration_ms": 0, "error_code": "exec_failed", "backups": backups}
        logger.append({**base, "result": "exec_failed"})
        activity.set_completed(display, decision.human, "exec_failed", False)
        return result
    state = load_state(); state["running_pid"] = proc.pid; save_state(state)
    try:
        out, err = proc.communicate(timeout=cfg.timeout_seconds)
        code = proc.returncode
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL); out, err = proc.communicate(); code = 124
        err = (err or "") + "\n" + t(effective_language(cfg), "timeout", seconds=cfg.timeout_seconds)
    finally:
        state = load_state(); state.pop("running_pid", None); save_state(state)
    trunc = lambda s: (s or "")[: cfg.max_output_chars]
    result = {**base, "ok": code == 0, "exit_code": code, "stdout": trunc(out), "stderr": trunc(err),
              "duration_ms": int((time.time() - start) * 1000), "backups": backups}
    logger.append({**base, "result": "ok" if code == 0 else f"exit_{code}", "duration_ms": result["duration_ms"]})
    activity.set_completed(display, decision.human, "ok" if code == 0 else f"exit_{code}", code == 0)
    return result

def stop() -> dict:
    """Emergency stop that really stops: kill the running process group and lock."""
    state = load_state(); pid = state.get("running_pid")
    killed = False
    if pid:
        try: os.killpg(pid, signal.SIGKILL); killed = True
        except (ProcessLookupError, PermissionError): pass
        state.pop("running_pid", None)
    save_state(state); lock()
    activity.set_idle("stopped")
    logger.append({"command": "", "human": t(effective_language(load()), "user_stop"), "source": "user", "decision": "stop", "result": f"killed={killed}"})
    return {"stopped": True, "killed_process": killed, "locked": True}


def approve_pending(pid: str, cfg: Config) -> dict:
    item = pending.get(pid)
    if item is None or item.get("status", "pending") != "pending":
        return {"ok": False, "error": t(effective_language(cfg), "pending_not_found", pid=pid)}
    pending.transition(pid, "approved")
    logger.append({"command": item["command"], "human": item["human"], "source": "user",
                   "decision": "approved", "result": "user_approved", "pending_id": pid})
    pending.transition(pid, "running")
    result = run(item["command"], cfg, approved=True, source=item.get("source", "muse"))
    if result.get("decision") == "approval":
        pending.transition(pid, "pending")  # e.g. sudo still needs unlock; not lost
    else:
        pending.transition(pid, "succeeded" if result.get("ok") else "failed",
                           exit_code=result.get("exit_code"))
    result["pending_id"] = pid
    return result

def reject_pending(pid: str) -> dict:
    item = pending.get(pid)
    if item is None or item.get("status", "pending") != "pending":
        return {"ok": False, "error": t(effective_language(load()), "pending_not_found", pid=pid)}
    pending.transition(pid, "rejected")
    activity.set_completed(item["command"], item["human"], "user_rejected", False)
    logger.append({"command": item["command"], "human": item["human"], "source": "user",
                   "decision": "rejected", "result": "user_rejected", "pending_id": pid})
    return {"ok": True, "rejected": pid, "command": item["command"]}
