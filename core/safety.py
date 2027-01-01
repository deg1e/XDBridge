"""Guardrails: allowlist + per-command approval. Reviewed rewrite of DS draft."""
import os, re, shlex, shutil
from dataclasses import dataclass
from pathlib import Path
from .config import Config, effective_language
from .i18n import t

# Common read-only commands preset (for users unfamiliar with terminals)
ALLOWLIST = {
 "echo","pwd","whoami","hostname","date","uname","uptime","id","ls","cat","head","tail",
 "wc","df","free","lsblk","ps","grep","find","stat","file","du","which","basename","dirname",
}
# Commands whose path arguments must stay inside the workspace
PATH_COMMANDS = {"ls","cat","head","tail","wc","grep","find","stat","file","du"}
FORBIDDEN_FLAGS = {"-exec","-execdir","-delete","-o","-fprint","--output"}
DANGEROUS = {
 "rm":"删除文件或文件夹，删了可能找不回","rmdir":"删除空文件夹","mv":"移动或改名文件，可能覆盖已有文件",
 "cp":"复制文件，可能覆盖已有文件","mkdir":"新建文件夹","touch":"新建或更新文件时间","chmod":"修改文件权限，可能让文件变得不安全",
 "chown":"修改文件所有者","sudo":"以管理员权限执行，能改动整个系统","apt":"安装或删除系统软件","apt-get":"安装或删除系统软件",
 "dpkg":"安装或删除系统软件包","systemctl":"启动、停止或修改系统服务","service":"启动或停止系统服务",
 "kill":"结束一个正在运行的进程","pkill":"按名字结束进程","shutdown":"关机","reboot":"重启电脑",
 "dd":"直接读写磁盘，写错会毁掉数据","mkfs":"格式化磁盘，数据全没","mount":"挂载磁盘","umount":"卸载磁盘",
 "curl":"从网络下载内容","wget":"从网络下载文件","ssh":"远程登录其他机器","scp":"向其他机器传文件",
 "pip":"安装 Python 软件包","pip3":"安装 Python 软件包","npm":"安装软件包","useradd":"新建系统用户",
 "passwd":"修改密码","iptables":"修改防火墙规则","crontab":"修改定时任务","tee":"写入文件",
 "env":"查看环境变量，可能泄露密钥与令牌","printenv":"查看环境变量，可能泄露密钥与令牌","sed":"修改文件内容（带 -i 时直接改原文件）","awk":"处理文本（可能写文件）","python3":"运行 Python 代码，等于任意操作",
 "python":"运行 Python 代码，等于任意操作","bash":"打开命令行，可做任意操作","sh":"打开命令行，可做任意操作","ln":"创建链接，可能覆盖文件","install":"复制文件并改权限","truncate":"截断文件，内容丢失","shred":"粉碎文件，无法恢复","setfacl":"修改文件访问权限","pacman":"安装或删除系统软件","dnf":"安装或删除系统软件","yum":"安装或删除系统软件","zypper":"安装或删除系统软件","apk":"安装或删除系统软件","snap":"安装或删除软件","flatpak":"安装或删除软件","brew":"安装或删除软件","gem":"安装软件包","cargo":"编译或安装软件","docker":"管理容器，能改动系统","podman":"管理容器，能改动系统","modprobe":"加载内核模块","rmmod":"卸载内核模块","sysctl":"修改内核参数","update-alternatives":"修改系统默认程序",
}

DANGEROUS_EN = {
 "rm":"delete files or folders (may be unrecoverable)","rmdir":"delete an empty folder","mv":"move or rename files (may overwrite)",
 "cp":"copy files (may overwrite)","mkdir":"create a folder","touch":"create a file or update its timestamp","chmod":"change file permissions (may make files unsafe)",
 "chown":"change file ownership","sudo":"run with administrator privileges (can change the whole system)","apt":"install or remove system software","apt-get":"install or remove system software",
 "dpkg":"install or remove system packages","systemctl":"start, stop or modify system services","service":"start or stop system services",
 "kill":"terminate a running process","pkill":"terminate processes by name","shutdown":"shut down the computer","reboot":"restart the computer",
 "dd":"read/write disks directly (a mistake can destroy data)","mkfs":"format a disk (all data lost)","mount":"mount a disk","umount":"unmount a disk",
 "curl":"download content from the network","wget":"download files from the network","ssh":"log in to another machine remotely","scp":"transfer files to another machine",
 "pip":"install Python packages","pip3":"install Python packages","npm":"install packages","useradd":"create a system user",
 "passwd":"change a password","iptables":"modify firewall rules","crontab":"modify scheduled tasks","tee":"write to a file",
 "env":"read environment variables (may leak keys and tokens)","printenv":"read environment variables (may leak keys and tokens)","sed":"edit file contents (with -i it edits in place)","awk":"process text (may write files)","python3":"run Python code (arbitrary operations)",
 "python":"run Python code (arbitrary operations)","bash":"open a shell (arbitrary operations)","sh":"open a shell (arbitrary operations)",
}
# Ordinary writes: allowed directly only when read-only is off and every path
# argument stays inside the workspace. Everything else in DANGEROUS still
# needs per-command approval even with read-only off.
WRITE_COMMANDS = {"touch", "mkdir", "cp", "mv"}
# Settings/state-changing commands (v0.1.2 read-only boundary): read forms
# are allowlisted, write forms are ordinary writes -- approval while
# read-only is on, allowed when the user turns read-only off. A user
# instruction alone never bypasses read-only; only approval or turning
# read-only off does.
SETTINGS_WRITE = {"gsettings","dconf","xfconf-query","kwriteconfig5","kwriteconfig6","defaults","gio","timedatectl","hostnamectl","localectl","nmcli","sysctl"}
def _sub(argv):
    return [a for a in argv[1:] if not a.startswith("-")]
def settings_kind(argv):
    """Return 'read', 'write', or None for settings-style commands."""
    if not argv: return None
    cmd=Path(argv[0]).name; args=argv[1:]; sub=_sub(argv)
    first=sub[0] if sub else ""
    if cmd=="gsettings":
        return "read" if first in ("get","list-schemas","list-keys","list-recursively","list-children","range","describe") else "write" if first in ("set","reset") else "write"
    if cmd=="dconf":
        return "read" if first in ("read","list","dump","watch") else "write"
    if cmd=="xfconf-query":
        return "write" if any(a in ("-s","--set","-r","--reset","-n","--create") for a in args) else "read"
    if cmd in ("kwriteconfig5","kwriteconfig6"): return "write"
    if cmd=="defaults":
        return "read" if first in ("read","read-type","find","domains") else "write"
    if cmd=="gio":
        return "write" if first in ("set","remove","trash","move","copy","mkdir","rename") else "read" if first in ("info","list","cat","mime") else "write"
    if cmd=="systemctl":
        read=("status","is-active","is-enabled","is-failed","show","list-units","list-unit-files","list-timers","cat","get-default")
        return "read" if first in read else "write"
    if cmd=="crontab":
        return "read" if "-l" in args else "write"
    if cmd=="git":
        if first=="config":
            return "read" if any(a in ("--get","--get-all","--list","-l","--get-regexp") for a in args) else "write"
        return "read" if first in ("status","log","diff","show","rev-parse","ls-files") and not any(a in ("-D","-d","--delete","add","remove","set-url") for a in args) else None
    if cmd in ("npm","pip","pip3","yarn","pnpm"):
        if first=="config":
            return "read" if len(sub)>1 and sub[1] in ("get","list","ls") else "write"
        return "read" if first in ("list","ls","show","view","info","outdated","freeze") else None
    if cmd in ("timedatectl","hostnamectl","localectl"):
        return "read" if first in ("","status","show") else "write"
    if cmd=="nmcli":
        return "write" if any(a in ("modify","add","delete","up","down","connect","disconnect","set") for a in sub) else "read"
    if cmd=="sysctl":
        return "write" if any(a in ("-w","--write","-p","--load","--system") or "=" in a for a in args) else "read"
    if cmd=="date":
        return "write" if sub else "read"
    if cmd=="hostname":
        return "write" if sub else "read"
    return None

# XB-03: command identity. Only these directories are trusted for resolving
# argv[0]; a same-named binary in the workspace or a polluted PATH must never
# impersonate an allowlisted command.
TRUSTED_DIRS = ("/usr/local/sbin", "/usr/local/bin", "/usr/sbin", "/usr/bin", "/sbin", "/bin")
TRUSTED_PATH = ":".join(TRUSTED_DIRS)
# Ubuntu 26.04 Rust coreutils: /usr/bin/echo -> ../lib/cargo/bin/coreutils/echo.
# A symlink that itself lives in a trusted dir may resolve into these system
# library dirs, provided the target is system-owned (root, not group/other
# writable). Workspace/PATH plants still never resolve: which() only searches
# TRUSTED_DIRS, and targets outside trusted+system dirs are refused.
SYSTEM_TARGET_DIRS = ("/usr/lib", "/lib", "/usr/libexec", "/libexec")
def _is_system_owned(path: str) -> bool:
    try: st = os.stat(path)
    except OSError: return False
    return st.st_uid == 0 and not (st.st_mode & 0o022)
def resolve_command(name: str) -> str | None:
    """Resolve a bare command name via TRUSTED_DIRS only; symlink targets must
    stay in trusted dirs or system-owned library dirs (Rust coreutils)."""
    if not name or "/" in name: return None
    found = shutil.which(name, path=TRUSTED_PATH)
    if not found: return None
    if os.path.dirname(found) not in TRUSTED_DIRS: return None
    rp = str(Path(found).resolve())
    if any(rp == d or rp.startswith(d + "/") for d in TRUSTED_DIRS): return found
    if any(rp.startswith(d + "/") for d in SYSTEM_TARGET_DIRS) and _is_system_owned(rp):
        return found
    return None
def clean_env(base=None) -> dict:
    """Sanitized environment for execution: trusted PATH, no loader/interpreter
    injection variables (LD_PRELOAD, PYTHONPATH, ...)."""
    base = os.environ if base is None else base
    keep = ("HOME", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TZ", "SHELL")
    env = {k: base[k] for k in keep if k in base}
    env["PATH"] = TRUSTED_PATH
    return env
def backup_targets(argv: list[str], workspace: Path) -> list[Path]:
    """XB-02: existing workspace files a write/overwrite/move/delete command
    may destroy, to be auto-backed-up before execution."""
    if not argv: return []
    cmd = Path(argv[0]).name
    args = [a for a in argv[1:] if not a.startswith("-")]
    def inside(a):
        p = Path(a).expanduser()
        if not p.is_absolute(): p = workspace / p
        try: rp = p.resolve(); rp.relative_to(workspace.resolve())
        except (ValueError, OSError): return None
        return rp if (rp.is_file() or rp.is_dir()) else None
    out = []
    if cmd in ("rm", "rmdir", "touch", "tee", "chmod", "chown", "truncate", "shred"):
        out = [inside(a) for a in args]
    elif cmd in ("cp", "mv", "install", "ln") and len(args) >= 2:
        srcs, dest = args[:-1], args[-1]
        dp = Path(dest).expanduser()
        if not dp.is_absolute(): dp = workspace / dp
        if dp.is_dir():
            out = [inside(str(dp / Path(s).name)) for s in srcs]
        else:
            out = [inside(dest)]
        if cmd == "mv": out += [inside(s) for s in srcs]
    elif cmd == "sed" and any(a.startswith("-i") for a in argv[1:]):
        out = [inside(a) for a in args[1:]]
    elif cmd == "dd":
        out = [inside(a[3:]) for a in argv[1:] if a.startswith("of=")]
    seen, res = set(), []
    for x in out:
        if x and str(x) not in seen: seen.add(str(x)); res.append(x)
    return res
CATASTROPHIC = [r"rm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)", r"mkfs", r"dd\s+.*of=/dev/", r":\(\)\s*\{", r">\s*/dev/sd"]
META = [";","&&","||","|",">","<","`","$(","\n"]
# Plaintext-password hard block: never receive passwords. A hit blocks outright (no pending approval); logs keep only the redacted version.
PASSWORD_PATTERNS = [
 r"sudo\s+(?:-\S+\s+)*-S\b",                      # sudo -S reads the password from a pipe
 r"\bsshpass\b",                                    # sshpass -p password
 r"--password(?:=|\s+\S+)",                         # --password=xxx / --password xxx
 r"(?<!\w)-password(?:=|\s+\S+)",
 r"\b(?:PGPASSWORD|MYSQL_PWD|SSHPASS)\s*=",
 r"\bchpasswd\b",
 r"echo\s+[^|]*\|\s*sudo\b",
 r"printf\s+[^|]*\|\s*sudo\b",
]
def contains_plaintext_password(command: str) -> bool:
    return any(re.search(pat, command) for pat in PASSWORD_PATTERNS)
def redact_command(command: str) -> str:
    """Redaction for logs/plain-language text: never write a suspected password to disk as-is."""
    out = re.sub(r"(--password(?:=|\s+))\S+", r"\1***", command)
    out = re.sub(r"((?<!\w)-password(?:=|\s+))\S+", r"\1***", out)
    out = re.sub(r"(\b(?:PGPASSWORD|MYSQL_PWD|SSHPASS)\s*=)\S+", r"\1***", out)
    out = re.sub(r"(\bsshpass\s+-p\s*)\S+", r"\1***", out)
    out = re.sub(r"^\s*(?:echo|printf)\s+[^|]*(\|\s*sudo\b.*)$", r"echo *** \1", out)
    return out

@dataclass
class Decision:
    action: str  # allow | approval | block
    reason: str
    human: str
    argv: list[str]

def humanize(argv: list[str], assistant_name: str = "Muse", language: str = "zh") -> str:
    if not argv: return t(language, "empty_command")
    cmd = Path(argv[0]).name
    joined = " ".join(argv)
    if cmd in DANGEROUS:
        desc = DANGEROUS[cmd] if language == "zh" else DANGEROUS_EN.get(cmd, DANGEROUS[cmd])
        return t(language, "human_dangerous", name=assistant_name, desc=desc, cmd=joined)
    kind=settings_kind(argv)
    if kind=="write":
        desc="修改系统/桌面设置" if language=="zh" else "change system/desktop settings"
        return t(language, "human_dangerous", name=assistant_name, desc=desc, cmd=joined)
    if cmd in ALLOWLIST or kind=="read": return t(language, "human_readonly", name=assistant_name, cmd=joined)
    return t(language, "human_unknown", name=assistant_name, cmd=joined)

def _path_ok(arg: str, workspace: Path) -> bool:
    if arg.startswith("-"): return True
    p = Path(arg).expanduser()
    if not p.is_absolute(): p = workspace / p
    try: p.resolve().relative_to(workspace)
    except ValueError: return False
    return True

def check(command: str, cfg: Config, approved: bool = False, unlock_active: bool = False) -> Decision:
    try: argv = shlex.split(command)
    except ValueError as e: lang = effective_language(cfg); return Decision("block", t(lang, "parse_failed", err=e), t(lang, "bad_format"), [])
    lang = effective_language(cfg)
    if not argv: return Decision("block", t(lang, "empty_command"), t(lang, "empty_command"), argv)
    human = humanize(argv, getattr(cfg, 'assistant_name', 'Muse'), lang)
    if contains_plaintext_password(command):
        return Decision("block", t(lang, "password_blocked", name=getattr(cfg, 'assistant_name', 'Muse')),
                        t(lang, "human_password", name=getattr(cfg, 'assistant_name', 'Muse')), [])
    for pat in CATASTROPHIC:
        if re.search(pat, command): return Decision("block", t(lang, "catastrophic"), human, argv)
    if "/" in argv[0] or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", argv[0]):
        return Decision("block", t(lang, "path_argv0_blocked"), human, [])
    cmd = argv[0]
    resolved = resolve_command(cmd)
    if resolved: argv = [resolved] + argv[1:]
    has_meta = any(m in command for m in META)
    if cmd == "sudo":
        if not unlock_active: return Decision("approval", t(lang, "sudo_needs_unlock"), human, argv)
        if not approved: return Decision("approval", t(lang, "sudo_needs_approval"), human, argv)
        return Decision("allow", t(lang, "unlocked_approved"), human, argv)
    if cmd in ALLOWLIST and not resolved and not has_meta:
        return Decision("block", t(lang, "command_not_trusted"), human, [])
    kind=settings_kind(argv)
    if kind=="write" and not has_meta:
        if approved: return Decision("allow", t(lang, "approved_once"), human, argv)
        if cfg.read_only: return Decision("approval", t(lang, "readonly_dangerous"), human, argv)
        # System-level service/kernel changes still need per-command approval
        # even with read-only off; user settings/desktop changes do not.
        if cmd=="sysctl" or (cmd=="systemctl" and "--user" not in argv):
            return Decision("approval", t(lang, "dangerous_approval"), human, argv)
        return Decision("allow", t(lang, "write_allowed"), human, argv)
    if kind=="read" and not has_meta:
        if not resolved: return Decision("block", t(lang, "command_not_trusted"), human, [])
        return Decision("allow", t(lang, "allowlist_readonly"), human, argv)
    if cmd in ALLOWLIST and not has_meta:
        if any(a in FORBIDDEN_FLAGS for a in argv[1:]):
            return Decision("approval", t(lang, "dangerous_flag"), human, argv)
        if cmd in PATH_COMMANDS:
            for a in argv[1:]:
                if not a.startswith("-") and not _path_ok(a, cfg.workspace_path):
                    return Decision("approval", t(lang, "path_escape"), human, argv)
        return Decision("allow", t(lang, "allowlist_readonly"), human, argv)
    if approved:
        return Decision("allow", t(lang, "approved_once"), human, argv)
    if cmd in WRITE_COMMANDS and not has_meta:
        if cfg.read_only:
            return Decision("approval", t(lang, "readonly_dangerous"), human, argv)
        for a in argv[1:]:
            if not a.startswith("-") and not _path_ok(a, cfg.workspace_path):
                return Decision("approval", t(lang, "path_escape"), human, argv)
        return Decision("allow", t(lang, "write_allowed"), human, argv)
    if cmd in DANGEROUS:
        reason = "readonly_dangerous" if cfg.read_only else "dangerous_approval"
        return Decision("approval", t(lang, reason), human, argv)
    return Decision("approval", t(lang, "not_allowlisted"), human, argv)


def backup_coverage(argv: list[str], workspace: Path) -> dict:
    """Honest coverage statement for one command. Covered: recognized
    write/delete/move shapes targeting existing workspace files/dirs, and
    the dedicated edit-file interface. NOT covered: arbitrary programs
    (python/bash/awk/...), shell redirection, new files (nothing to back
    up), targets outside the workspace. Never claim protection beyond this."""
    targets = backup_targets(argv, workspace)
    cmd = Path(argv[0]).name if argv else ""
    if targets:
        return {"covered": True, "targets": [str(t) for t in targets],
                "note": "existing workspace targets auto-backed-up before execution"}
    if cmd in ("python3", "python", "bash", "sh", "awk", "perl", "ruby", "node"):
        return {"covered": False, "targets": [],
                "note": "arbitrary program: file changes are NOT auto-backed-up; use edit-file for covered edits"}
    return {"covered": False, "targets": [],
            "note": "no recognized existing workspace target; nothing auto-backed-up"}
