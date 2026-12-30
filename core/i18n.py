"""Bilingual (zh/en) UI strings. Language comes from config.language; the assistant name is not translated."""
import os

SUPPORTED = ("zh", "en")

def detect_language(env=None) -> str:
    """Detect from LC_ALL > LANG: zh* -> zh, anything else -> en."""
    env = os.environ if env is None else env
    for key in ("LC_ALL", "LANG"):
        val = (env.get(key) or "").strip().lower()
        if val:
            return "zh" if val.startswith("zh") else "en"
    return "en"

def normalize(lang: str | None) -> str:
    return lang if lang in SUPPORTED else detect_language()

STRINGS = {
    "empty_command": {"zh": "空命令", "en": "Empty command"},
    "parse_failed": {"zh": "命令解析失败: {err}", "en": "Failed to parse command: {err}"},
    "bad_format": {"zh": "命令格式不对", "en": "Malformed command"},
    "catastrophic": {"zh": "灾难性命令，永久拦截", "en": "Catastrophic command, permanently blocked"},
    "sudo_needs_unlock": {"zh": "sudo 需要先临时解锁（本地输密码认证）",
                          "en": "sudo requires a temporary unlock first (local password authentication)"},
    "sudo_needs_approval": {"zh": "sudo 命令仍需逐条审批", "en": "sudo commands still need per-command approval"},
    "unlocked_approved": {"zh": "已解锁且已审批", "en": "Unlocked and approved"},
    "dangerous_flag": {"zh": "白名单命令带了危险参数", "en": "Allowlisted command with dangerous flags"},
    "path_escape": {"zh": "路径超出工作目录", "en": "Path is outside the workspace"},
    "env_leak": {"zh": "查看环境变量可能泄露信息", "en": "Reading environment variables may leak information"},
    "allowlist_readonly": {"zh": "白名单只读命令", "en": "Allowlisted read-only command"},
    "readonly_dangerous": {"zh": "默认只读：危险/写入命令需逐条审批",
                           "en": "Read-only by default: dangerous/write commands need per-command approval"},
    "not_allowlisted": {"zh": "不在白名单，需逐条审批（批准只对本次有效）",
                        "en": "Not on the allowlist; per-command approval required (approval applies to this run only)"},
    "approved_once": {"zh": "已逐条审批", "en": "Approved for this run"},
    "write_allowed": {"zh": "只读已关：工作目录内普通写入可直接执行",
                      "en": "Read-only is off: ordinary writes inside the workspace may run directly"},
    "dangerous_approval": {"zh": "危险命令仍需逐条审批", "en": "Dangerous commands still need per-command approval"},
    "readonly_changed_on": {"zh": "只读已开启：写入命令需逐条审批",
                            "en": "Read-only is on: write commands need per-command approval"},
    "readonly_changed_off": {"zh": "只读已关闭：工作目录内普通写入可直接执行，危险命令仍逐条审批",
                             "en": "Read-only is off: ordinary writes inside the workspace run directly; dangerous commands still need per-command approval"},
    "human_dangerous": {"zh": "{name} 想{desc}：{cmd}", "en": "{name} wants to {desc}: {cmd}"},
    "human_readonly": {"zh": "{name} 想查看信息（只读）：{cmd}", "en": "{name} wants to view information (read-only): {cmd}"},
    "human_unknown": {"zh": "{name} 想运行一个不在白名单里的命令：{cmd}",
                      "en": "{name} wants to run a command that is not on the allowlist: {cmd}"},
    "timeout": {"zh": "超时 {seconds}s，已终止", "en": "Timed out after {seconds}s; terminated"},
    "user_stop": {"zh": "用户一键叫停", "en": "User pressed the emergency stop"},
    "pending_not_found": {"zh": "找不到待审批项 {pid}", "en": "Pending approval item {pid} not found"},
    "unlock_tiers": {"zh": "临时解锁只支持这些档位：{tiers} 分钟，你选的是 {minutes} 分钟。",
                     "en": "Temporary unlock only supports these durations: {tiers} minutes; you chose {minutes} minutes."},
    "busy": {"zh": "已有任务正在运行，串行执行中，请等它结束或一键叫停后再试", "en": "Another task is already running (serial execution); wait for it to finish or use emergency stop"},
    "backup_failed": {"zh": "修改前自动备份失败，已阻止本次修改：{err}", "en": "Auto-backup before the edit failed; the edit was blocked: {err}"},
    "keep_awake_unsupported": {"zh": "此平台不支持保持唤醒（{reason}），未做任何更改", "en": "Keep-awake is not supported on this platform ({reason}); nothing was changed"},
    "unlock_auth": {"zh": "请你亲手在自己机器的终端里输入 sudo 密码完成认证（如 sudo -v）。密码不要告诉{name}或 XDBridge，{name} 不接收、不代输、不记录密码；输完再运行 unlock。解锁时长以控制面板设定为准，到期自动上锁。",
                    "en": "Type the sudo password yourself, by hand, in a terminal on your own machine (e.g. sudo -v). Never tell it to {name} or XDBridge: {name} never receives, types, or records passwords. Then run unlock again. The unlock duration follows the control-panel setting and locks automatically when it expires."},
    "unlock_done": {"zh": "已临时解锁 {minutes} 分钟（按控制面板设定），到期自动上锁。密码由你亲手在本机输入，{name} 未接收。",
                    "en": "Temporarily unlocked for {minutes} minutes (per the control-panel setting); it locks automatically on expiry. You typed the password yourself on this machine; {name} never received it."},
    "password_blocked": {"zh": "命令里含有明文密码，已直接拦截。密码不要写进命令、不要告诉{name}：请亲手在自己终端输入，并用控制面板的临时解锁。",
                         "en": "The command contains a plaintext password and was blocked outright. Never put passwords in commands or tell them to {name}: type it yourself in your own terminal and use the control panel's temporary unlock."},
    "human_password": {"zh": "{name} 拦下了一条含明文密码的命令（密码已打码，不记录）",
                       "en": "{name} blocked a command containing a plaintext password (redacted, not recorded)"},
    "unlock_log": {"zh": "临时解锁 {minutes} 分钟", "en": "Temporary unlock for {minutes} minutes"},
    "activity_idle": {"zh": "{name} 现在空闲", "en": "{name} is idle"},
    "activity_running": {"zh": "{name} 正在干活", "en": "{name} is working"},
    "activity_waiting": {"zh": "{name} 在等你审批", "en": "{name} is waiting for your approval"},
    "workspace_changed": {"zh": "工作目录已改为 {path}", "en": "Workspace changed to {path}"},
    "workspace_not_absolute": {"zh": "工作目录必须是绝对路径（如 /home/你/projects），你给的是 {path}",
                               "en": "Workspace must be an absolute path (e.g. /home/you/projects); you gave {path}"},
    "workspace_not_a_dir": {"zh": "{path} 已存在但不是文件夹，不能作工作目录",
                            "en": "{path} exists but is not a directory; it cannot be the workspace"},
    "workspace_root_not_allowed": {"zh": "不能把整个文件系统根目录 / 作工作目录，请选一个具体文件夹",
                                   "en": "The filesystem root / cannot be the workspace; pick a specific folder"},
    "path_argv0_blocked": {"zh": "拒绝路径型命令名（防冒充白名单命令），请只写命令名", "en": "Path-style command names are rejected (anti-spoofing); use the bare command name"},
    "command_not_trusted": {"zh": "命令不在可信系统目录中，已拦截", "en": "Command not found in trusted system directories; blocked"},
    "sudo_credential_missing": {"zh": "解锁窗口开着，但本机 sudo 凭据已过期。请亲手在自己终端运行 sudo -v 重新认证（密码不要告诉{name}），再重试", "en": "Unlock window is open but the local sudo credential has expired. Run sudo -v yourself in your own terminal (never tell {name} the password), then retry"},
    "restore_outside": {"zh": "恢复目标不在允许的工作目录内，已拒绝", "en": "Restore target is outside the allowed workspace; refused"},
    "health_ok": {"zh": "连接正常：Tailscale 在线，SSH 运行中，{name} 随时能进来干活。",
                  "en": "Connection healthy: Tailscale is online and SSH is running; {name} can come in any time."},
    "health_ok_proxy": {"zh": "连接正常（检测到系统代理）：Tailscale 在线，SSH 运行中。代理开关若搅断连接，会自动检测并自愈。",
                        "en": "Connection healthy (system proxy detected): Tailscale is online and SSH is running. If toggling the proxy breaks the link, it will be detected and healed automatically."},
    "health_tailscale_down": {"zh": "Tailscale 离线，{name} 现在进不来。常见原因是代理开关搅断了组网，可运行 health --heal 自动恢复。",
                              "en": "Tailscale is offline; {name} cannot reach this machine. Toggling a proxy often breaks the mesh — run health --heal to recover automatically."},
    "health_ssh_down": {"zh": "Tailscale 在线，但 SSH 服务没运行，{name} 进不来。请检查 systemctl status ssh。",
                        "en": "Tailscale is online but the SSH service is not running; {name} cannot get in. Check systemctl status ssh."},
    "health_proxy_changed": {"zh": "（检测到代理设置变化）", "en": " (proxy settings changed)"},
    "health_heal_not_needed": {"zh": "连接本来就正常，不需要自愈，没有乱重启任何东西。",
                               "en": "The connection was already healthy; no healing needed and nothing was restarted."},
    "health_healed": {"zh": "自愈成功：Tailscale 已恢复在线，{name} 又能进来了。",
                      "en": "Healed: Tailscale is back online and {name} can reach this machine again."},
    "health_needs_user": {"zh": "自动自愈没成功，可能需要管理员权限。请你亲手在自己终端运行 sudo systemctl restart tailscaled 后再试；密码不要告诉{name}，{name} 不接收、不代输。",
                          "en": "Automatic healing did not succeed; admin rights may be needed. Run sudo systemctl restart tailscaled yourself in your own terminal, then retry. Never tell the password to {name}: {name} never receives or types it."},
}

def t(lang: str, key: str, **kw) -> str:
    entry = STRINGS[key]
    return entry.get(normalize(lang), entry["en"]).format(**kw)
