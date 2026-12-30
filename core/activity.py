"""Current activity state: lets the panel show what the assistant is doing.

States: idle / running / waiting_approval.
Persisted under the activity key in state.json; on read, if an approval is
pending and nothing is running, it is presented as waiting_approval.
"""
import time
from .config import load_state, save_state
from . import pending

def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")

def _base() -> dict:
    return {"status": "idle", "task_human": "", "command": "",
            "started_at": None, "updated_at": _now(), "last_completed": None}

def _save(act: dict) -> dict:
    act["updated_at"] = _now()
    state = load_state(); state["activity"] = act; save_state(state)
    return act

def get_activity() -> dict:
    act = {**_base(), **(load_state().get("activity") or {})}
    count = len(pending.list_pending())
    act["pending_count"] = count
    if act["status"] != "running" and count > 0:
        act["status"] = "waiting_approval"
        if not act["task_human"]:
            first = pending.list_pending()[0]
            act["task_human"] = first.get("human", "")
            act["command"] = first.get("command", "")
    elif act["status"] == "waiting_approval" and count == 0:
        act["status"] = "idle"; act["task_human"] = ""; act["command"] = ""
    return act

def set_running(command: str, human: str) -> dict:
    prev = get_activity()
    return _save({**prev, "status": "running", "command": command,
                  "task_human": human, "started_at": _now()})

def set_waiting(command: str, human: str) -> dict:
    prev = get_activity()
    return _save({**prev, "status": "waiting_approval", "command": command,
                  "task_human": human, "started_at": prev.get("started_at") or _now()})

def set_completed(command: str, human: str, result: str, ok: bool) -> dict:
    prev = get_activity()
    remaining = pending.list_pending()
    act = {**prev,
           "last_completed": {"command": command, "human": human, "result": result,
                              "ok": ok, "finished_at": _now()},
           "started_at": None}
    if remaining:
        act.update(status="waiting_approval", command=remaining[0].get("command", ""),
                   task_human=remaining[0].get("human", ""))
    else:
        act.update(status="idle", command="", task_human="")
    return _save(act)

def set_idle(result: str = "stopped") -> dict:
    prev = get_activity()
    return _save({**prev, "status": "idle", "command": "", "task_human": "",
                  "started_at": None,
                  "last_completed": {"command": prev.get("command", ""),
                                     "human": prev.get("task_human", ""),
                                     "result": result, "ok": False, "finished_at": _now()}})
