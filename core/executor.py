import fcntl, os, signal, subprocess, threading, time, uuid
from contextlib import contextmanager
from .config import Config, load_state, save_state, update_state, effective_language, load, home
from .i18n import t
from . import safety, logger, pending, activity, backup, events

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

def unlock(minutes: int, cfg: Config) -> dict:
    """Open the temporary-unlock window ONLY if the real OS sudo credential
    is already cached (user typed `sudo -v` by hand in their own terminal).
    No flag can substitute for that check; the password never passes here."""
    lang = effective_language(cfg)
    if minutes not in UNLOCK_MINUTES:
        return {"ok": False, "error_code": "unlock_tier",
                "error": t(lang, "unlock_tiers", tiers="/".join(str(x) for x in UNLOCK_MINUTES), minutes=minutes)}
    if not sudo_credential_cached():
        return {"ok": False, "error_code": "sudo_credential_missing",
                "error": t(lang, "unlock_auth", name=cfg.assistant_name)}
    update_state(lambda s: s.__setitem__("unlock_until", time.time() + minutes * 60))
    logger.append({"command": "", "human": t(lang, "unlock_log", minutes=minutes),
                   "source": "user", "decision": "unlock", "result": "ok"})
    return {"ok": True, "unlocked_minutes": minutes,
            "message": t(lang, "unlock_done", minutes=minutes, name=cfg.assistant_name)}

def lock() -> dict:
    """Close the unlock window and clear the cached sudo credential (sudo -k,
    needs no password). Never collects a password."""
    update_state(lambda s: s.__setitem__("unlock_until", 0))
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

@contextmanager
def _exec_lock():
    """Serial execution (MVP): only one command runs at a time, so running_pid
    and shared state can never be overwritten by a concurrent task.
    Yields True if acquired, False if another task is already running."""
    home().mkdir(parents=True, exist_ok=True)
    lock_file = open(str(home() / "exec.lock"), "a+")
    try:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield True
        except BlockingIOError:
            yield False
    finally:
        try: fcntl.flock(lock_file, fcntl.LOCK_UN)
        except OSError: pass
        lock_file.close()

def run(command: str, cfg: Config, source: str = "muse", _approved_pending_id: str | None = None) -> dict:
    # Approval cannot be forged by a boolean: it must reference a pending item
    # the user actually approved, bound to this exact command. Only
    # approve_pending() passes _approved_pending_id, after the state machine
    # moved that item to approved/running. CLI/MCP have no approval flag.
    approved = False
    if _approved_pending_id:
        item = pending.get(_approved_pending_id)
        approved = bool(item and item.get("status") in ("approved", "running")
                        and item.get("command") == safety.redact_command(command))
    task_id = _approved_pending_id or uuid.uuid4().hex[:8]
    decision = safety.check(command, cfg, approved=approved, unlock_active=unlock_active())
    display = safety.redact_command(command)  # logs/activity/pending store only the redacted version
    base = {"command": display, "human": decision.human, "source": source, "decision": decision.action, "reason": decision.reason, "task_id": task_id}
    if decision.action != "allow":
        result = {**base, "ok": False, "exit_code": None, "stdout": "", "stderr": decision.reason, "duration_ms": 0}
        if decision.action == "approval" and not approved:
            item = pending.add(display, decision.human, decision.reason, source)
            activity.set_waiting(display, decision.human)
            events.emit("task_waiting_approval", task_id, command=display, pending_id=item["id"])
            result["pending_id"] = item["id"]
            result["approval"] = ("user must approve locally: run `xdbridge approve "
                                  f"{item['id']}` in their own terminal, or read the one-time code "
                                  f"with `xdbridge approval-code {item['id']}` and give it to Muse; "
                                  "Muse cannot approve its own pending items")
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
    with _exec_lock() as acquired:
        if not acquired:
            result = {**base, "ok": False, "exit_code": None, "stdout": "",
                      "stderr": t(effective_language(cfg), "busy"),
                      "duration_ms": 0, "error_code": "busy"}
            logger.append({**base, "result": "busy"})
            return result
        return _execute(argv, cfg, base, display, decision, task_id)

def _proc_starttime(pid: int):
    try:
        return int(Path(f"/proc/{pid}/stat").read_text().rsplit(") ", 1)[1].split()[19])
    except (OSError, IndexError, ValueError):
        return None

from pathlib import Path

def _register_task(task_id, proc, display):
    def mut(st):
        tasks = st.setdefault("running_tasks", {})
        tasks[task_id] = {"pid": proc.pid, "pgid": proc.pid, "command": display,
                          "started_at": time.time(), "proc_starttime": _proc_starttime(proc.pid)}
        st["running_pid"] = proc.pid
    update_state(mut)

def _unregister_task(task_id):
    def mut(st):
        tasks = st.get("running_tasks", {})
        tasks.pop(task_id, None)
        if tasks: st["running_pid"] = next(iter(tasks.values()))["pid"]
        else: st.pop("running_pid", None)
    update_state(mut)

def _mark_stopped(task_ids) -> None:
    """Remember terminal stopped tasks so executor finalization and buffered
    output cannot overwrite emergency-stop state with failed/completed."""
    now = time.time()
    def mut(st):
        stopped = st.setdefault("stopped_tasks", {})
        for tid in task_ids:
            stopped[tid] = now
        # Bound state growth; a day is far longer than any finalization race.
        for tid, ts in list(stopped.items()):
            if not isinstance(ts, (int, float)) or now - ts > 86400:
                stopped.pop(tid, None)
    update_state(mut)

def _stop_state(task_id, started_at: float) -> tuple[bool, bool]:
    """Return (was_stopped, stop_event_already_emitted)."""
    state = load_state()
    recorded = task_id in (state.get("stopped_tasks") or {})
    requested = state.get("stop_requested_at", 0) or 0
    return recorded or requested > started_at, recorded

def reconcile_orphans() -> list[dict]:
    """After a core crash, running_tasks may point at dead/reused PIDs.
    Detect and clear them, emitting task_stopped; never kill a reused PID."""
    state = load_state(); tasks = state.get("running_tasks", {})
    orphans = []
    for tid, info in list(tasks.items()):
        pid = info.get("pid")
        alive = False
        if pid:
            try:
                os.kill(pid, 0); alive = _proc_starttime(pid) == info.get("proc_starttime")
            except (ProcessLookupError, PermissionError):
                alive = False
        if not alive:
            orphans.append({"task_id": tid, "pid": pid, "command": info.get("command", "")})
    if orphans:
        def mut(st):
            t = st.get("running_tasks", {})
            for o in orphans: t.pop(o["task_id"], None)
            if not t: st.pop("running_pid", None)
        update_state(mut)
        _mark_stopped([o["task_id"] for o in orphans])
        for o in orphans:
            events.emit("task_stopped", o["task_id"], command=o["command"], reason="orphan_reconciled")
    return orphans

def _execute(argv, cfg, base, display, decision, task_id) -> dict:
    start = time.time()
    coverage = safety.backup_coverage(argv, cfg.workspace_path)
    base = {**base, "backup_coverage": coverage}
    backups = []
    for target in safety.backup_targets(argv, cfg.workspace_path):
        try:
            meta = backup.backup_before(target, task_id=task_id)
        except OSError as e:
            result = {**base, "ok": False, "exit_code": None, "stdout": "",
                      "stderr": t(effective_language(cfg), "backup_failed", err=e),
                      "duration_ms": 0, "error_code": "backup_failed", "backups": backups}
            logger.append({**base, "result": "backup_failed"})
            activity.set_completed(display, decision.human, "backup_failed", False)
            events.emit("task_failed", task_id, command=display, reason="backup_failed")
            return result
        if meta: backups.append(meta)
    was_stopped, _ = _stop_state(task_id, start)
    if was_stopped:
        _mark_stopped([task_id])
        result = {**base, "ok": False, "exit_code": None, "stdout": "", "stderr": "",
                  "duration_ms": int((time.time() - start) * 1000),
                  "error_code": "stopped", "backups": backups}
        logger.append({**base, "result": "stopped", "duration_ms": result["duration_ms"]})
        activity.set_completed(display, decision.human, "stopped", False)
        events.emit("task_stopped", task_id, command=display, reason="emergency_stop")
        return result
    activity.set_running(display, decision.human)
    events.emit("task_started", task_id, command=display)
    try:
        proc = subprocess.Popen(argv, cwd=cfg.workspace_path, env=safety.clean_env(),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, start_new_session=True)
    except OSError as e:
        result = {**base, "ok": False, "exit_code": None, "stdout": "", "stderr": str(e),
                  "duration_ms": 0, "error_code": "exec_failed", "backups": backups}
        logger.append({**base, "result": "exec_failed"})
        activity.set_completed(display, decision.human, "exec_failed", False)
        events.emit("task_failed", task_id, command=display, reason="exec_failed")
        return result
    _register_task(task_id, proc, display)
    # Stop race: if stop() fired while we were starting, kill ourselves.
    if load_state().get("stop_requested_at", 0) > start:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError): pass
    out_lines, err_lines = [], []
    def reader(stream, sink, label):
        for line in stream:
            sink.append(line)
            events.emit("task_output", task_id, stream=label, line=line.rstrip("\n")[:500])
    threads = [threading.Thread(target=reader, args=(proc.stdout, out_lines, "stdout"), daemon=True),
               threading.Thread(target=reader, args=(proc.stderr, err_lines, "stderr"), daemon=True)]
    for th in threads: th.start()
    try:
        proc.wait(timeout=cfg.timeout_seconds); code = proc.returncode
    except subprocess.TimeoutExpired:
        try: os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError): pass
        proc.wait(); code = 124
    for th in threads: th.join(timeout=2)
    _unregister_task(task_id)
    out, err = "".join(out_lines), "".join(err_lines)
    was_stopped, stop_event_emitted = _stop_state(task_id, start)
    if code == 124 and not was_stopped:
        err = (err or "") + "\n" + t(effective_language(cfg), "timeout", seconds=cfg.timeout_seconds)
    trunc = lambda s: (s or "")[: cfg.max_output_chars]
    if was_stopped:
        # Emergency stop is terminal. The killed process commonly exits -9;
        # that must not turn the final event/activity/log state into failed.
        _mark_stopped([task_id])
        result = {**base, "ok": False, "exit_code": code, "stdout": trunc(out),
                  "stderr": trunc(err), "duration_ms": int((time.time() - start) * 1000),
                  "error_code": "stopped", "backups": backups}
        logger.append({**base, "result": "stopped", "duration_ms": result["duration_ms"]})
        activity.set_completed(display, decision.human, "stopped", False)
        if not stop_event_emitted:
            events.emit("task_stopped", task_id, command=display,
                        reason="emergency_stop", exit_code=code)
        return result
    result = {**base, "ok": code == 0, "exit_code": code, "stdout": trunc(out), "stderr": trunc(err),
              "duration_ms": int((time.time() - start) * 1000), "backups": backups}
    logger.append({**base, "result": "ok" if code == 0 else f"exit_{code}", "duration_ms": result["duration_ms"]})
    activity.set_completed(display, decision.human, "ok" if code == 0 else f"exit_{code}", code == 0)
    events.emit("task_completed" if code == 0 else "task_failed", task_id,
                command=display, exit_code=code)
    return result

def stop() -> dict:
    """Emergency stop that really stops: kill every registered process group
    (children included via pgid), stamp stop_requested_at so a task starting
    concurrently kills itself, then lock. Clearing stop never re-runs tasks."""
    update_state(lambda st: st.__setitem__("stop_requested_at", time.time()))
    state = load_state()
    tasks = dict(state.get("running_tasks", {}))
    if state.get("running_pid") and not tasks:
        tasks = {"legacy": {"pid": state["running_pid"], "command": ""}}
    if tasks:
        _mark_stopped(tasks.keys())
    killed = []
    for tid, info in tasks.items():
        pid = info.get("pid")
        if not pid: continue
        # PID-reuse guard: only kill if starttime matches what we registered.
        if info.get("proc_starttime") is not None and _proc_starttime(pid) != info["proc_starttime"]:
            continue
        try:
            os.killpg(pid, signal.SIGKILL); killed.append(tid)
            events.emit("task_stopped", tid, command=info.get("command", ""), reason="emergency_stop")
        except (ProcessLookupError, PermissionError):
            pass
    def mut(st):
        st["running_tasks"] = {}; st.pop("running_pid", None)
    update_state(mut)
    lock()
    activity.set_idle("stopped")
    logger.append({"command": "", "human": t(effective_language(load()), "user_stop"), "source": "user", "decision": "stop", "result": f"killed={killed}"})
    return {"stopped": True, "killed_process": bool(killed), "killed_tasks": killed, "locked": True}

def approve_pending(pid: str, cfg: Config, token: str | None = None,
                    local_confirmed: bool = False) -> dict:
    # Approval trust: MCP callers must present the one-time token the user
    # read on the local machine; local CLI passes local_confirmed only after
    # an interactive tty confirmation. Muse cannot self-approve.
    if not local_confirmed:
        ok, err = pending.verify_approval_token(pid, token)
        if not ok:
            return {"ok": False, "error_code": err, "pending_id": pid,
                    "error": "approval requires the one-time code shown on the local machine "
                             f"(`xdbridge approval-code {pid}` in the user's own terminal), "
                             "or local approval via `xdbridge approve " + pid + "`"}
    item = pending.get(pid)
    if item is None or item.get("status", "pending") != "pending":
        return {"ok": False, "error": t(effective_language(cfg), "pending_not_found", pid=pid)}
    pending.transition(pid, "approved")
    logger.append({"command": item["command"], "human": item["human"], "source": "user",
                   "decision": "approved", "result": "user_approved", "pending_id": pid})
    pending.transition(pid, "running")
    result = run(item["command"], cfg, source=item.get("source", "muse"), _approved_pending_id=pid)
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
