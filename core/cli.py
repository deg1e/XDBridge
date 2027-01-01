import argparse, json, sys, time
from .config import load, save, home, system_info, effective_language, set_workspace, set_read_only, CorruptFileError
from .i18n import detect_language, t
from . import executor, logger, pair, backup, pending, activity, health, sync, keepawake, events, doctor, policy_auth, keys

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="xdbridge", description="XDBridge local core (community open source, unofficial)")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--assistant-name", default=None, help="your Muse's name, e.g. Muse")
    i.add_argument("--language", choices=["zh", "en"], default=None, help="UI language zh/en; auto-detected from LANG/LC_ALL if omitted")
    sub.add_parser("status"); sub.add_parser("doctor", help="full install/health diagnosis: ok/warn/error/not_configured per item"); sub.add_parser("stop"); sub.add_parser("lock"); sub.add_parser("activity")
    sub.add_parser("pair-code"); sub.add_parser("backups"); sub.add_parser("pending")
    ac = sub.add_parser("approval-code", help="show the one-time approval code (local terminal only)"); ac.add_argument("id")
    pc = sub.add_parser("policy-code", help="show the one-time policy authorization code (local terminal only)"); pc.add_argument("id")
    rk = sub.add_parser("register-key", help="register Muse's SSH public key fingerprint for doctor (local terminal only)"); rk.add_argument("pubkey")
    ev = sub.add_parser("events", help="recent core task events"); ev.add_argument("-n", "--limit", type=int, default=50)
    ef = sub.add_parser("edit-file", help="covered file edit: core backs up, writes atomically, audits; content from stdin"); ef.add_argument("path")
    ap = sub.add_parser("approve", help="approve a pending item: locally (tty confirmation) or with the one-time --token the user read on this machine"); ap.add_argument("id"); ap.add_argument("--token", default=None)
    rj = sub.add_parser("reject"); rj.add_argument("id")
    r = sub.add_parser("run", help="run one command through guardrails; dangerous commands enter the pending queue (approval cannot be passed as a flag)")
    r.add_argument("command")
    l = sub.add_parser("log"); l.add_argument("--verify", action="store_true")
    l.add_argument("-n", "--limit", type=int, default=20, help="show the latest N entries (default 20)")
    l.add_argument("--offset", type=int, default=0, help="skip the latest N entries before showing (pagination)")
    u = sub.add_parser("unlock", help="open the sudo unlock window; remote callers also need the user's one-time --auth-token"); u.add_argument("--minutes", type=int, default=15)
    u.add_argument("--auth-token", default=None, help="one-time policy authorization code the user read locally (xdbridge policy-code <id>)")
    u.add_argument("--local-auth", action="store_true", help="deprecated and ignored: unlock now verifies the real sudo credential cache (run sudo -v yourself first)")
    b = sub.add_parser("backup"); b.add_argument("path")
    rs = sub.add_parser("restore"); rs.add_argument("backup_path")
    v = sub.add_parser("pair-verify"); v.add_argument("code")
    h = sub.add_parser("health", help="connection health check and self-heal (proxy/Tailscale/SSH)")
    h.add_argument("--heal", action="store_true", help="try to recover automatically when offline (passwordless actions only)")
    h.add_argument("--watch", action="store_true", help="watchdog loop: log state changes and self-heal")
    h.add_argument("--interval", type=int, default=60, help="watch check interval in seconds (minimum 5)")
    sw = sub.add_parser("set-workspace", help="change the workspace (absolute path; created if missing); remote callers need the user's one-time --auth-token"); sw.add_argument("path")
    sw.add_argument("--auth-token", default=None)
    sr = sub.add_parser("set-readonly", help="toggle read-only mode: on = writes need approval, off = ordinary workspace writes run directly (dangerous commands still need approval)")
    sr.add_argument("state", choices=["on", "off"])
    sr.add_argument("--auth-token", default=None, help="required remotely for 'off': one-time code the user read locally")
    sy = sub.add_parser("sync", help="export one JSON snapshot (device/activity/health/pending/recent logs, bilingual) for Muse to push to the Space panel")
    sy.add_argument("-n", "--limit", type=int, default=20, help="recent log entries to include (default 20)")
    ka = sub.add_parser("keep-awake", help="prevent auto-sleep (Linux/systemd only; unsupported platforms fail explicitly)")
    ka.add_argument("state", choices=["on", "off"])
    a = p.parse_args(argv)
    try:
        return _dispatch(a)
    except CorruptFileError as e:
        print(json.dumps({"ok": False, "error_code": "corrupt_file", "error": str(e)}, ensure_ascii=False))
        return 2

def _dispatch(a) -> int:
    cfg = load()
    name = cfg.assistant_name

    if a.cmd == "init":
        if a.assistant_name: cfg.assistant_name = a.assistant_name; name = a.assistant_name
        cfg.language = a.language or (cfg.language if cfg.language in ("zh", "en") else detect_language())
        save(cfg); print(json.dumps({"ok": True, "home": str(home()), "workspace": cfg.workspace,
            "read_only": cfg.read_only, "assistant_name": name, "language": cfg.language, **system_info()}, ensure_ascii=False))
    elif a.cmd == "status":
        print(json.dumps({"ok": True, **system_info(), "assistant_name": name,
                          "workspace": cfg.workspace, "read_only": cfg.read_only, "paired": cfg.paired,
                          "language": effective_language(cfg), "unlock_active": executor.unlock_active(),
                          "sudo_credential_cached": executor.sudo_credential_cached(),
                          "activity": activity.get_activity(), "health": health.health_summary(cfg),
                          "pending_count": len(pending.list_pending()),
                          **logger.stats()}, ensure_ascii=False))
    elif a.cmd == "doctor":
        result = doctor.diagnose(cfg)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 2
    elif a.cmd == "activity":
        lang = effective_language(cfg); act = activity.get_activity()
        act["label"] = t(lang, {"idle": "activity_idle", "running": "activity_running",
                                "waiting_approval": "activity_waiting"}[act["status"]], name=name)
        print(json.dumps({"ok": True, "assistant_name": name, "language": lang, **act}, ensure_ascii=False))
    elif a.cmd == "health":
        if a.watch: return health.watch(interval=a.interval, cfg=cfg)
        result = health.heal(cfg=cfg) if a.heal else health.check_health(cfg=cfg)
        print(json.dumps({"ok": result["tailscale_online"] and result["ssh_active"], **result}, ensure_ascii=False))
        return 0 if result["tailscale_online"] else 2
    elif a.cmd == "sync":
        print(json.dumps(sync.export_sync(cfg, log_limit=a.limit), ensure_ascii=False))
    elif a.cmd == "pending":
        print(json.dumps(pending.list_pending(), ensure_ascii=False))
    elif a.cmd == "approval-code":
        if not sys.stdin.isatty():
            print(json.dumps({"ok": False, "error_code": "local_terminal_required",
                              "error": "approval codes are shown only in a local terminal on this machine"}, ensure_ascii=False)); return 2
        code = pending.read_local_token(a.id)
        print(code or ""); return 0 if code else 2
    elif a.cmd == "policy-code":
        if not sys.stdin.isatty():
            print(json.dumps({"ok": False, "error_code": "local_terminal_required",
                              "error": "policy codes are shown only in a local terminal on this machine"}, ensure_ascii=False)); return 2
        code = policy_auth.read_local_code(a.id)
        print(code or ""); return 0 if code else 2
    elif a.cmd == "register-key":
        if not sys.stdin.isatty():
            print(json.dumps({"ok": False, "error_code": "local_terminal_required",
                              "error": "register Muse's key fingerprint in a local terminal on this machine"}, ensure_ascii=False)); return 2
        try:
            result = keys.register(a.pubkey)
        except ValueError as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)); return 2
        logger.append({"command": "register-key", "human": "registered Muse SSH key fingerprint for doctor",
                       "source": "user", "decision": "register_key", "result": "ok"})
        print(json.dumps({"ok": True, **result}, ensure_ascii=False))
    elif a.cmd == "events":
        for e in events.read_recent(a.limit): print(json.dumps(e, ensure_ascii=False))
    elif a.cmd == "edit-file":
        result = backup.edit_file(a.path, sys.stdin.read(), cfg)
        print(json.dumps(result, ensure_ascii=False)); return 0 if result.get("ok") else 2
    elif a.cmd == "approve":
        local = False
        if not a.token:
            if not sys.stdin.isatty():
                print(json.dumps({"ok": False, "error_code": "approval_token_required",
                                  "error": "non-interactive approval needs --token (one-time code from the local machine)"}, ensure_ascii=False)); return 2
            item = pending.get(a.id)
            if item is None:
                print(json.dumps({"ok": False, "error": "pending not found"}, ensure_ascii=False)); return 2
            print(f"Approve this command?\n  {item['command']}\n  {item['human']}")
            local = input("Type yes to approve: ").strip().lower() == "yes"
            if not local:
                print(json.dumps({"ok": False, "error": "not confirmed"}, ensure_ascii=False)); return 2
            pending._drop_token_file(a.id)
        result = executor.approve_pending(a.id, cfg, token=a.token, local_confirmed=local)
        print(json.dumps(result, ensure_ascii=False)); return 0 if result.get("ok") else 2
    elif a.cmd == "reject":
        result = executor.reject_pending(a.id)
        print(json.dumps(result, ensure_ascii=False)); return 0 if result.get("ok") else 2
    elif a.cmd == "run":
        result = executor.run(a.command, cfg)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 2
    elif a.cmd == "log":
        if a.verify:
            ok, msg = logger.verify(); print(json.dumps({"ok": ok, "message": msg,
                **logger.stats()}, ensure_ascii=False)); return 0 if ok else 2
        for e in logger.read_page(limit=a.limit, offset=a.offset): print(json.dumps(e, ensure_ascii=False))
    elif a.cmd == "stop": print(json.dumps(executor.stop(), ensure_ascii=False))
    elif a.cmd == "lock":
        print(json.dumps(executor.lock(), ensure_ascii=False))
    elif a.cmd == "unlock":
        # --local-auth is accepted for compatibility but proves nothing and is
        # ignored. Remote unlock needs BOTH the user's one-time policy code
        # (intent) and the real sudo credential cache (authentication);
        # a cached sudo credential alone is not consent to unlock remotely.
        if a.minutes not in executor.UNLOCK_MINUTES:
            result = executor.unlock(a.minutes, cfg)  # tier error, no state change
            print(json.dumps(result, ensure_ascii=False)); return 2
        gate = policy_auth.authorize(f"unlock {a.minutes}", a.auth_token)
        if not gate["ok"]:
            logger.append({"command": f"unlock {a.minutes}", "human": "remote unlock refused: no user policy authorization",
                           "source": "muse", "decision": "policy_auth_refused", "result": gate["error_code"]})
            print(json.dumps(gate, ensure_ascii=False)); return 2
        result = executor.unlock(a.minutes, cfg)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok") else 2
    elif a.cmd == "keep-awake":
        result = keepawake.set_keep_awake(a.state == "on", cfg)
        logger.append({"command": f"keep-awake {a.state}", "human": f"keep-awake {a.state}",
                       "source": "user", "decision": "keep_awake",
                       "result": "ok" if result.get("ok") else result.get("error_code", "failed")})
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("ok") else 2
    elif a.cmd == "pair-code": print(pair.new_code())
    elif a.cmd == "pair-verify":
        ok = pair.verify(a.code)
        if ok: cfg.paired = True; save(cfg)
        print(json.dumps({"paired": ok}, ensure_ascii=False)); return 0 if ok else 2
    elif a.cmd == "set-workspace":
        lang = effective_language(cfg)
        from pathlib import Path as _P
        _expanded = _P(a.path).expanduser()
        if not _expanded.is_absolute() or _expanded.resolve() == _P(_expanded.resolve().anchor) or (_expanded.exists() and not _expanded.is_dir()):
            code = "not_absolute" if not _expanded.is_absolute() else ("root_not_allowed" if _expanded.resolve() == _P(_expanded.resolve().anchor) else "not_a_dir")
            print(t(lang, f"workspace_{code}", path=a.path), file=sys.stderr); return 2
        gate = policy_auth.authorize(f"set-workspace {_expanded}", a.auth_token)
        if not gate["ok"]:
            logger.append({"command": f"set-workspace {a.path}", "human": "remote workspace change refused: no user policy authorization",
                           "source": "muse", "decision": "policy_auth_refused", "result": gate["error_code"]})
            print(json.dumps(gate, ensure_ascii=False)); return 2
        try:
            result = set_workspace(cfg, a.path)
        except ValueError as e:
            print(t(lang, f"workspace_{e.args[0]}", path=a.path), file=sys.stderr); return 2
        except OSError as e:
            print(str(e), file=sys.stderr); return 2
        logger.append({"command": f"set-workspace {result['new']}",
                       "human": t(lang, "workspace_changed", path=result["new"]),
                       "source": "user", "decision": "set_workspace", "result": "ok"})
        print(json.dumps({"ok": True, "workspace": result["new"], "previous_workspace": result["old"],
                          "created": result["created"]}, ensure_ascii=False))
    elif a.cmd == "set-readonly":
        lang = effective_language(cfg)
        if a.state == "off":
            gate = policy_auth.authorize("set-readonly off", a.auth_token)
            if not gate["ok"]:
                logger.append({"command": "set-readonly off", "human": "remote read-only-off refused: no user policy authorization",
                               "source": "muse", "decision": "policy_auth_refused", "result": gate["error_code"]})
                print(json.dumps(gate, ensure_ascii=False)); return 2
        result = set_read_only(cfg, a.state == "on")
        message = t(lang, "readonly_changed_on" if result["new"] else "readonly_changed_off")
        logger.append({"command": f"set-readonly {a.state}", "human": message,
                       "source": "user", "decision": "set_readonly", "result": "ok"})
        print(json.dumps({"ok": True, "read_only": result["new"],
                          "previous_read_only": result["old"], "message": message}, ensure_ascii=False))
    elif a.cmd == "backup": print(json.dumps(backup.backup_before(a.path), ensure_ascii=False))
    elif a.cmd == "backups": print(json.dumps(backup.list_backups(), ensure_ascii=False))
    elif a.cmd == "restore":
        try: print(json.dumps(backup.restore(a.backup_path, workspace=cfg.workspace_path), ensure_ascii=False))
        except (PermissionError, FileNotFoundError) as e:
            print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)); return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
