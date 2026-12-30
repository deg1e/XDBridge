import argparse, json, sys, time
from .config import load, save, load_state, save_state, home, system_info, log_dir, effective_language, set_workspace, set_read_only
from .i18n import detect_language, t
from . import executor, logger, pair, backup, pending, activity, health, sync

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="xdbridge", description="XDBridge local core (community open source, unofficial)")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--assistant-name", default=None, help="your Muse's name, e.g. Muse")
    i.add_argument("--language", choices=["zh", "en"], default=None, help="UI language zh/en; auto-detected from LANG/LC_ALL if omitted")
    sub.add_parser("status"); sub.add_parser("stop"); sub.add_parser("lock"); sub.add_parser("activity")
    sub.add_parser("pair-code"); sub.add_parser("backups"); sub.add_parser("pending")
    ap = sub.add_parser("approve"); ap.add_argument("id")
    rj = sub.add_parser("reject"); rj.add_argument("id")
    r = sub.add_parser("run"); r.add_argument("command"); r.add_argument("--approve", action="store_true", help="simulate per-command approval already given in the Space")
    l = sub.add_parser("log"); l.add_argument("--verify", action="store_true")
    l.add_argument("-n", "--limit", type=int, default=20, help="show the latest N entries (default 20)")
    l.add_argument("--offset", type=int, default=0, help="skip the latest N entries before showing (pagination)")
    u = sub.add_parser("unlock"); u.add_argument("--minutes", type=int, default=15)
    u.add_argument("--local-auth", action="store_true", help="password authentication already done locally (the password never passes through XDBridge)")
    b = sub.add_parser("backup"); b.add_argument("path")
    rs = sub.add_parser("restore"); rs.add_argument("backup_path")
    v = sub.add_parser("pair-verify"); v.add_argument("code")
    h = sub.add_parser("health", help="connection health check and self-heal (proxy/Tailscale/SSH)")
    h.add_argument("--heal", action="store_true", help="try to recover automatically when offline (passwordless actions only)")
    h.add_argument("--watch", action="store_true", help="watchdog loop: log state changes and self-heal")
    h.add_argument("--interval", type=int, default=60, help="watch check interval in seconds (minimum 5)")
    sw = sub.add_parser("set-workspace", help="change the workspace (absolute path; created if missing)"); sw.add_argument("path")
    sr = sub.add_parser("set-readonly", help="toggle read-only mode: on = writes need approval, off = ordinary workspace writes run directly (dangerous commands still need approval)")
    sr.add_argument("state", choices=["on", "off"])
    sy = sub.add_parser("sync", help="export one JSON snapshot (device/activity/health/pending/recent logs, bilingual) for Muse to push to the Space panel")
    sy.add_argument("-n", "--limit", type=int, default=20, help="recent log entries to include (default 20)")
    a = p.parse_args(argv); cfg = load()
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
    elif a.cmd == "approve":
        result = executor.approve_pending(a.id, cfg)
        print(json.dumps(result, ensure_ascii=False)); return 0 if result.get("ok") else 2
    elif a.cmd == "reject":
        result = executor.reject_pending(a.id)
        print(json.dumps(result, ensure_ascii=False)); return 0 if result.get("ok") else 2
    elif a.cmd == "run":
        result = executor.run(a.command, cfg, approved=a.approve)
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
        if a.minutes not in executor.UNLOCK_MINUTES:
            print(t(effective_language(cfg), "unlock_tiers", tiers="/".join(str(x) for x in executor.UNLOCK_MINUTES), minutes=a.minutes), file=sys.stderr); return 2
        if not a.local_auth:
            print(t(effective_language(cfg), "unlock_auth", name=name), file=sys.stderr); return 2
        s = load_state(); s["unlock_until"] = time.time() + a.minutes * 60; save_state(s)
        logger.append({"command": "", "human": t(effective_language(cfg), "unlock_log", minutes=a.minutes), "source": "user", "decision": "unlock", "result": "ok"})
        print(json.dumps({"unlocked_minutes": a.minutes,
                          "message": t(effective_language(cfg), "unlock_done", minutes=a.minutes, name=name)}, ensure_ascii=False))
    elif a.cmd == "pair-code": print(pair.new_code())
    elif a.cmd == "pair-verify":
        ok = pair.verify(a.code)
        if ok: cfg.paired = True; save(cfg)
        print(json.dumps({"paired": ok}, ensure_ascii=False)); return 0 if ok else 2
    elif a.cmd == "set-workspace":
        lang = effective_language(cfg)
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
