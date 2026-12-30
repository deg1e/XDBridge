"""Connection health check and self-heal: detect and recover automatically
when toggling a proxy breaks Tailscale.

Checks: whether Tailscale is online, SSH service status, and system proxy
environment variables and their changes.
Self-heal: only passwordless actions (sudo -n / plain tailscale up); when a
password would be needed, do not force it — ask the user to handle it by hand
(the never-receive-passwords hard rule applies here too).
State is persisted under the health key in state.json for status/panel display.
"""
import hashlib, json, os, subprocess, time
from urllib.parse import urlparse, urlunparse
from .config import load, load_state, save_state, effective_language
from .i18n import t

PROXY_KEYS = ("http_proxy", "https_proxy", "all_proxy",
              "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")

def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")

def _default_runner(args: list[str]) -> tuple[int, str, str]:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=15)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)

def _mask_proxy(value: str) -> str:
    """Proxy URLs may carry credentials; mask them for display, never print raw."""
    try:
        u = urlparse(value if "://" in value else f"http://{value}")
        if u.username or u.password:
            host = u.hostname or ""
            netloc = f"***@{host}" + (f":{u.port}" if u.port else "")
            return urlunparse((u.scheme, netloc, u.path, "", "", ""))
    except ValueError:
        pass
    return value

def detect_proxy(env=None) -> dict:
    env = os.environ if env is None else env
    found = {k: env[k] for k in PROXY_KEYS if (env.get(k) or "").strip()}
    fingerprint = hashlib.sha256(
        json.dumps(found, sort_keys=True).encode()).hexdigest()[:16] if found else ""
    return {"proxy_detected": bool(found),
            "proxy_vars": {k: _mask_proxy(v) for k, v in found.items()},
            "proxy_fingerprint": fingerprint}

def check_tailscale(runner=None) -> dict:
    runner = runner or _default_runner
    rc, out, _ = runner(["tailscale", "status", "--json"])
    if rc == 0 and out:
        try:
            data = json.loads(out)
            ips = (data.get("Self") or {}).get("TailscaleIPs") or []
            online = data.get("BackendState") == "Running" and bool(ips)
            return {"tailscale_online": online, "tailscale_ip": ips[0] if ips else "",
                    "tailscale_state": data.get("BackendState", "")}
        except (ValueError, AttributeError):
            pass
    rc, out, _ = runner(["tailscale", "ip", "-4"])
    ip = out.splitlines()[0].strip() if rc == 0 and out else ""
    return {"tailscale_online": bool(ip), "tailscale_ip": ip,
            "tailscale_state": "Running" if ip else "Stopped"}

def check_ssh(runner=None) -> dict:
    runner = runner or _default_runner
    for svc in ("ssh", "sshd"):
        rc, out, _ = runner(["systemctl", "is-active", svc])
        if rc == 0 and out == "active":
            return {"ssh_active": True, "ssh_service": svc}
    return {"ssh_active": False, "ssh_service": ""}

def _message(lang: str, name: str, ts: dict, ssh: dict, proxy: dict) -> str:
    if ts["tailscale_online"] and ssh["ssh_active"]:
        key = "health_ok_proxy" if proxy["proxy_detected"] else "health_ok"
    elif not ts["tailscale_online"]:
        key = "health_tailscale_down"
    else:
        key = "health_ssh_down"
    return t(lang, key, name=name)

def check_health(cfg=None, env=None, runner=None, persist: bool = True) -> dict:
    cfg = cfg or load()
    lang = effective_language(cfg)
    ts, ssh, proxy = check_tailscale(runner), check_ssh(runner), detect_proxy(env)
    prev = load_state().get("health") or {}
    proxy_changed = bool(prev) and prev.get("proxy_fingerprint", "") != proxy["proxy_fingerprint"]
    health = {**ts, **ssh, **proxy, "proxy_changed": proxy_changed,
              "healing": prev.get("healing", "idle"), "last_check": _now()}
    health["message"] = _message(lang, cfg.assistant_name, ts, ssh, proxy)
    if proxy_changed:
        health["message"] += t(lang, "health_proxy_changed")
    if persist:
        state = load_state(); state["health"] = health; save_state(state)
    return health

def health_summary(cfg=None, runner=None) -> dict:
    """Summary embedded in status: prefer the cache, probe only if absent, so status stays fast."""
    cached = load_state().get("health")
    if cached:
        keys = ("tailscale_online", "tailscale_ip", "ssh_active", "proxy_detected",
                "proxy_changed", "healing", "last_check", "message")
        return {k: cached.get(k) for k in keys}
    h = check_health(cfg=cfg, runner=runner)
    return {k: h.get(k) for k in ("tailscale_online", "tailscale_ip", "ssh_active",
            "proxy_detected", "proxy_changed", "healing", "last_check", "message")}

# Self-heal actions: all passwordless. If sudo -n fails, give up; never ask for or type a password.
HEAL_ACTIONS = (["sudo", "-n", "systemctl", "restart", "tailscaled"],
                ["sudo", "-n", "tailscale", "up"],
                ["tailscale", "up"])

def heal(cfg=None, env=None, runner=None) -> dict:
    cfg = cfg or load()
    lang = effective_language(cfg)
    runner = runner or _default_runner
    before = check_health(cfg=cfg, env=env, runner=runner)
    if before["tailscale_online"]:
        result = {**before, "healing": "not_needed",
                  "message": t(lang, "health_heal_not_needed", name=cfg.assistant_name)}
        _persist(result); return result
    tried = []
    for action in HEAL_ACTIONS:
        rc, _, _ = runner(action)
        tried.append({"action": " ".join(action), "ok": rc == 0})
        after = check_tailscale(runner)
        if after["tailscale_online"]:
            result = {**check_health(cfg=cfg, env=env, runner=runner),
                      "healing": "recovered", "heal_tried": tried,
                      "message": t(lang, "health_healed", name=cfg.assistant_name)}
            _persist(result); return result
    result = {**check_health(cfg=cfg, env=env, runner=runner),
              "healing": "needs_user", "heal_tried": tried, "needs_password": True,
              "message": t(lang, "health_needs_user", name=cfg.assistant_name)}
    _persist(result); return result

def _persist(health: dict) -> None:
    state = load_state(); state["health"] = health; save_state(state)

def _signature(h: dict) -> tuple:
    return (h["tailscale_online"], h["ssh_active"], h["proxy_fingerprint"])

def watch(interval: int = 60, iterations: int | None = None, cfg=None,
          env=None, runner=None, sleep=time.sleep, emit=print) -> int:
    """Watchdog: loop checks; log state changes to the encrypted log; self-heal on proxy change or offline."""
    from . import logger
    cfg = cfg or load()
    lang = effective_language(cfg)
    prev_sig, count = None, 0
    while iterations is None or count < iterations:
        count += 1
        h = check_health(cfg=cfg, env=env, runner=runner)
        changed = prev_sig is not None and _signature(h) != prev_sig
        if changed or h["proxy_changed"] or not h["tailscale_online"]:
            if not h["tailscale_online"] or h["proxy_changed"]:
                h = heal(cfg=cfg, env=env, runner=runner)
            logger.append({"command": "health --watch", "human": h["message"],
                           "source": "watchdog", "decision": "health_change",
                           "result": h.get("healing", "idle")})
        emit(json.dumps({"ok": h["tailscale_online"] and h["ssh_active"], **h},
                        ensure_ascii=False), flush=True)
        prev_sig = _signature(h)
        if iterations is None or count < iterations:
            sleep(max(5, interval))
    return 0
