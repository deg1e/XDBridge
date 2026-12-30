"""Panel sync export: one JSON snapshot for Muse to push to the Space panel.

The local core cannot reach the Muse Space directly; only Muse can update
the panel through its actions (updateactivity / recordcommand /
updateconnectionhealth / updatedeviceinfo). `xdbridge sync` therefore exports
everything the panel needs in a single pull — device, activity, health,
pending approvals and recent logs — with plain-language text in both Chinese
and English, so Muse can batch-sync the panel in real time instead of
back-filling after the fact.
"""
import copy, shlex, time
from .config import load, system_info, effective_language
from . import activity, health, logger, pending, safety, executor, events

def _human_bilingual(command: str, stored_human: str, name: str) -> dict:
    """Regenerate plain-language text in zh+en from the command; fall back to
    the stored text for non-command entries (unlock, stop, workspace...)."""
    try:
        argv = shlex.split(command) if command else []
    except ValueError:
        argv = []
    if argv:
        return {"human_zh": safety.humanize(argv, name, "zh"),
                "human_en": safety.humanize(argv, name, "en")}
    return {"human_zh": stored_human or "", "human_en": stored_human or ""}

def _reason_bilingual(command: str, stored_reason: str, cfg) -> dict:
    try:
        argv = shlex.split(command) if command else []
    except ValueError:
        argv = []
    if not argv:
        return {"reason_zh": stored_reason or "", "reason_en": stored_reason or ""}
    out = {}
    for lang in ("zh", "en"):
        c = copy.copy(cfg); c.language = lang
        out[f"reason_{lang}"] = safety.check(command, c).reason
    return out

def _health_bilingual(h: dict, name: str) -> dict:
    ts = {"tailscale_online": bool(h.get("tailscale_online"))}
    ssh = {"ssh_active": bool(h.get("ssh_active"))}
    proxy = {"proxy_detected": bool(h.get("proxy_detected"))}
    out = {}
    for lang in ("zh", "en"):
        msg = health._message(lang, name, ts, ssh, proxy)
        if h.get("proxy_changed"):
            from .i18n import t
            msg += t(lang, "health_proxy_changed")
        out[f"message_{lang}"] = msg
    return out

# Panel activity enum (idle/working/waiting_approval) vs core (idle/running/...)
_PANEL_STATUS = {"idle": "idle", "running": "working", "waiting_approval": "waiting_approval"}

def export_sync(cfg=None, log_limit: int = 20) -> dict:
    cfg = cfg or load()
    name = cfg.assistant_name
    h = health.health_summary(cfg)
    act = activity.get_activity()
    last = act.get("last_completed") or {}
    pend = []
    for item in pending.list_pending():
        pend.append({
            "id": item.get("id"), "command": item.get("command", ""),
            **_human_bilingual(item.get("command", ""), item.get("human", ""), name),
            **_reason_bilingual(item.get("command", ""), item.get("reason", ""), cfg),
            "source": item.get("source", "muse"), "ts": item.get("ts"),
            "status": item.get("status", "pending"),
        })
    logs = []
    for e in logger.read_page(limit=log_limit):
        logs.append({
            "ts": e.get("ts"), "command": e.get("command", ""),
            **_human_bilingual(e.get("command", ""), e.get("human", ""), name),
            "decision": e.get("decision"), "result": e.get("result"),
            "source": e.get("source"), "pending_id": e.get("pending_id"),
            "duration_ms": e.get("duration_ms"),
        })
    return {
        "ok": True,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "device": {
            **system_info(), "assistant_name": name,
            "language": effective_language(cfg), "workspace": cfg.workspace,
            "read_only": cfg.read_only, "paired": cfg.paired,
            "unlock_active": executor.unlock_active(),
            "online": bool(h.get("tailscale_online") and h.get("ssh_active")),
        },
        "activity": {
            "status": _PANEL_STATUS.get(act["status"], "idle"),
            "core_status": act["status"],
            "command": act.get("command", ""),
            **{k.replace("human", "task"): v for k, v in
               _human_bilingual(act.get("command", ""), act.get("task_human", ""), name).items()},
            "started_at": act.get("started_at"), "updated_at": act.get("updated_at"),
            "pending_count": act.get("pending_count", len(pend)),
            "recent_completed": {
                "command": last.get("command", ""),
                **_human_bilingual(last.get("command", ""), last.get("human", ""), name),
                "result": last.get("result"), "ok": last.get("ok"),
                "finished_at": last.get("finished_at"),
            } if last else None,
        },
        "health": {**h, **_health_bilingual(h, name)},
        "pending": pend,
        "recent_logs": logs,
        "recent_events": events.read_recent(50),
        "orphaned_tasks": executor.reconcile_orphans(),
        **logger.stats(),
    }
