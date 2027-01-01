# XDBridge

## Your Linux. Reimagined.

### One sentence. Endless possibilities.

**Muse imagines. XDBridge executes. You stay in control.**
**Muse 负责想象和规划，XDBridge 负责本地执行，最终控制权始终在你手中。**

> However you want to play with Linux, one sentence — Muse gets it done.
> 你想怎么玩 Linux，一句话，Muse 都能帮你搞定！

**XDBridge** 是社区开源工具，**非官方**，与 Meta / Muse 官方无关。MIT 协议。
XDBridge is a community open-source project, **unofficial**, not affiliated with Meta or Muse. MIT License.

**Keywords / 关键词:** Muse, AI agent, AI Linux assistant, desktop customization, rice, remote control own computer, SSH, Tailscale, Linux, VM, virtual machine, MCP, skill, control panel, 云端 agent 操作本地电脑, AI Linux 助手, 桌面装修, 云端 Muse 操作虚拟机

> ⚠️ **实验性项目 / Experimental:** XDBridge 仍在早期，未经独立安全审计；不宣称只读模式绝对无法绕过，不建议部署在生产环境或高敏感数据机器上，不要把 SSH 暴露公网。已实现与未实现的保护见「平台与已知限制」。
> XDBridge is early and not independently security-audited; it does not claim read-only mode can never be bypassed. Not recommended for production or high-sensitivity machines; never expose SSH to the public internet. See "Supported Platforms & Limitations" for what is and is not protected.

---

让 Muse 成为你的 AI Linux 助手——桌面管家、开发搭档、系统管理员；XDBridge 是它脚下安全、可控的本地执行桥梁。
Turn Muse into your AI Linux assistant — desktop butler, dev partner, and system admin — with XDBridge as the safe, controllable local execution bridge beneath it.

Muse 住在云端，碰不到你的真机。XDBridge 在中间搭桥：目标机装本地核心，Muse 经 skill/MCP 通道规划并下发操作，你在 Muse 空间控制面板里看状态、审批危险命令、一键叫停。
Muse lives in the cloud and cannot touch your machine. XDBridge bridges that gap: a local core on your target machine, a skill/MCP channel Muse uses to plan and dispatch work, and a Space control panel inside Muse where you watch status, approve risky commands, and hit emergency stop.

**适合谁 / Who is it for**

- Windows + 虚拟机 Linux 用户：只在虚拟机里装，物理机不用装，Muse 进虚拟机干活。
  Windows + Linux VM users: install inside the VM only; Muse works inside your VM.
- 纯 Linux 用户：直接装，Muse 进你的 Linux 干活。
  Pure Linux users: install directly; Muse works on your Linux box.
- 爱折腾桌面的 Linux 玩家：把 rice 的想法说出来，Muse 动手配。
  Desktop ricers: describe the look you want; Muse does the configuring.
- 想要安全感的用户：默认只读、危险命令逐条审批、永不收集密码、加密日志、文件备份。
  Safety-conscious users: read-only by default, per-command approval, never collects passwords, encrypted audit log, file backups.

---

## What Can Muse Do With Your Linux? / Muse 能为你的 Linux 做什么？

> **先说清楚 / Up front:** 下面是 Muse 通过 XDBridge 可以规划执行的**示例工作流**，不是内置的一键模块。XDBridge 本身提供的是本地执行、安全检查、审批、备份、事件记录、同步和紧急停止这些基础能力。
> The workflows below are examples of tasks Muse can plan and perform through XDBridge. Actual availability depends on your Linux distribution, desktop environment, installed dependencies, network access, permissions, and local safety policies.

### 1. Make Linux Yours —— 桌面装修与个性化

你的桌面，你说了算。/ Your desktop, your rules.

- 桌面 rice：一句话装窗口管理器、面板、Dock、字体图标，配出专属桌面 / Rice your setup: window manager, panels, docks, fonts and icons, configured from one sentence
- KDE / GNOME / XFCE 个性化：主题、壁纸、配色全套同步 / Personalize KDE, GNOME or XFCE: themes, wallpapers and colors in sync
- 快捷键、窗口规则、虚拟桌面布局 / Keybindings, window rules and virtual-desktop layouts
- 动态桌面组件与系统监控面板 / Live desktop widgets and system-monitor panels
- 多套主题配置、切换与恢复 / Save, switch and restore multiple theme profiles
- 终端美化：提示符、配色、补全插件全配好 / Beautify your terminal: prompt, colors, completion and plugins
- fastfetch / btop 系统展示、ASCII 彩蛋、登录欢迎语 / fastfetch & btop showcases, ASCII art and login greetings
- 命令行小游戏与屏保、终端天气日程面板 / Terminal games, screensavers, weather and calendar panels

### 2. Build Your Own Workspace —— 开发环境与效率工具

从空系统到顺手的工作站。/ From a bare system to a workstation that fits you.

- 一句话装开发环境：Python / Node / Go / Java 工具链配好 / One-sentence dev setup: Python, Node, Go, Java toolchains ready to go
- Git 配置、虚拟环境、项目脚手架 / Git config, virtual environments and project scaffolding
- 自动创建 Bash 脚本，把重复操作封装成一键工具 / Turn repetitive chores into reusable Bash scripts and one-click tools
- 批量重命名、分类、整理文件（含下载目录）/ Batch-rename, sort and tidy files, downloads folder included
- Shell 别名、快捷命令与终端工具配置 / Shell aliases, shortcuts and terminal tooling
- systemd 定时任务与日常自动化 / systemd timers and everyday automation

### 3. Run Your Own Services —— 自托管与家庭服务器

自己的服务自己跑。/ Your services, on your machine.

- Docker 与 Docker Compose 环境部署 / Docker and Docker Compose deployment
- 个人网盘、媒体服务器搭建 / Personal cloud storage and media servers
- 个人网站、博客与数据库部署（含本地预览）/ Websites, blogs and databases, with local preview
- 局域网共享与远程访问配置 / LAN sharing, file transfer and remote access
- 容器状态监控、日志分析与故障排查 / Container monitoring, log analysis and troubleshooting

### 4. Understand and Maintain Your System —— 系统检查与维护

系统什么状态，一问便知。/ Know your system, inside out.

- 系统体检：CPU、内存、磁盘、温度、负载、服务状态出报告 / Health checks: CPU, memory, disk, temperature, load and services, in one report
- 日志排查：journalctl 定位报错，给出可执行修复 / Log forensics with journalctl, down to an actionable fix
- 磁盘空间分析、查找大文件与重复文件 / Disk-usage analysis; hunt down big and duplicate files
- 缓存与旧内核清理、文件权限批量整理 / Cache and old-kernel cleanup; bulk permission fixes
- 自动备份计划与恢复验证、外接磁盘挂载配置 / Scheduled backups with restore verification; external-disk mounts
- 软件源换源加速（apt / dnf / pacman / pip / npm）/ Faster mirrors for apt, dnf, pacman, pip and npm
- systemd 服务管理与开机自启 / systemd service management and autostart

### 5. Network & Security —— 网络与安全管理

连得上，也守得住。/ Connected, and protected.

- DNS、连通性、路由与端口占用诊断 / DNS, connectivity, routing and port diagnostics
- SSH 密钥与登录配置检查 / SSH key and login-configuration audits
- 防火墙规则检查与配置 / Firewall rule review and configuration
- 开放端口、运行服务与权限审计 / Audits of open ports, running services and permissions
- 系统更新与安全补丁检查 / System updates and security-patch checks

### 6. From One Sentence to a Working System —— 一句话，配好一台机器

你只需要说：/ All you say is:

> 「帮我把这台 Linux 配成 Python 开发工作站，安装常用工具、配置 Git、虚拟环境和漂亮的终端。」
> "Turn this Linux box into a Python development workstation: install the usual tools, set up Git and a virtual environment, and make the terminal beautiful."

Muse 会：/ Muse will:

1. 检查当前发行版与系统环境 / Inspect your distribution and system environment
2. 分析你的目标与依赖 / Analyze your goal and its dependencies
3. 制定安装与配置计划 / Draft an install and configuration plan
4. 逐步执行，每步受本地安全策略约束 / Execute step by step, under local safety policies
5. 检查安装结果 / Verify the result
6. 汇报最终环境与未完成项 / Report the finished setup — and anything left undone

这就是自然语言驱动本地系统的样子。/ That is natural language driving a real local system.

---

## How It Works / 工作原理

三方协作，各司其职：/ Three parties, clear roles:

- **Muse（云端）**：理解需求、规划任务、组织操作。/ **Muse (cloud)** understands your request, plans the work and organizes the steps.
- **XDBridge Core（本地）**：在你的机器上执行，并做安全检查、审批、备份与记录。/ **XDBridge Core (local)** executes on your machine and handles safety checks, approvals, backups and records.
- **你**：在 Space 控制面板看状态、做决定、随时叫停。/ **You** watch status in the Space control panel, make the calls, and can stop everything at any time.

连接走 Tailscale 私有网络 + SSH，不暴露公网端口。
The link runs over your private Tailscale network plus SSH — no public ports exposed.

---

## Your Machine. Your Control. / 你的机器，你做主

XDBridge 和普通远程命令执行工具的区别，就在这里：
This is what sets XDBridge apart from a plain remote-command tool:

- Muse 负责想象和规划，命令在本地受安全策略约束 / Muse plans; commands run under local safety policies
- 默认只读，写权限由你主动解锁：只读时任何修改（文件、桌面/系统设置如 gsettings/dconf、用户服务、定时任务、git/npm/pip 配置）都进待审批，用户指令也不能绕过；只有审批通过或关闭只读才能改，读取类命令（gsettings get 等）正常放行 / Read-only by default; write access is opt-in: while read-only, every change (files, desktop/system settings such as gsettings/dconf, user services, cron, git/npm/pip config) needs approval and a user instruction alone cannot bypass it; only approval or turning read-only off allows changes, while read forms (gsettings get, etc.) pass
- 敏感与危险操作需要你的授权，逐条审批、翻译成人话 / Sensitive and risky actions need your authorization, approved one by one in plain language
- 改文件前自动备份（覆盖范围见已知限制），可一键还原 / Auto-backup before edits (see limitations for scope), one-click restore
- 任务事件与执行结果全程可见，日志本地加密 + 哈希链 + 自动轮转 / Task events and results stay visible; encrypted local audit log with hash chain and rotation
- 一键叫停真停：杀进程组并上锁 / Emergency stop really stops: it kills the process group and locks down
- 连接健康检测与自愈（代理开关搅断连接时自动恢复）/ Connection health checks and self-healing when proxy toggles break the link

**重要：Space 面板里的按钮和交互请求本身不是可信授权。** 面板在云端，核心无法区分是人还是模型点的。危险操作必须经过 XDBridge 本地审批机制（见已知限制「审批信任」）。
**Important: buttons and requests in the Space panel are not, by themselves, trusted authorization.** The panel lives in the cloud, and the core cannot tell a human click from a model click. Dangerous actions must pass XDBridge's local approval mechanism (see "Approval trust" under Known limitations).

我们不说「AI 拥有完整系统权限」，也不说「完全自动接管电脑」——控制权在你手里，这正是设计目标。
We don't claim "full system access for AI" or "complete automatic takeover" — you staying in control is the point.

### ⛔ 永不接收密码 / Never share your password

很多用户喜欢一了百了，把 sudo 密码直接告诉 Muse 图省事。**不要这样做，Muse 也必须拒绝。**
Many users want to hand over their sudo password once and be done with it. **Don't — and Muse must refuse it.**

- 为什么信任也不行：风险不在 Muse 本人，而在存储与传输。密码一旦说出口，可能留在聊天记录、日志、备份里，任一环泄露，整台机器就没了。
  Why trust is not enough: the risk is in storage and transit. Once spoken, a password can linger in chat history, logs and backups; one leak loses the whole machine.
- 正确做法三步：① 在控制面板选临时解锁时长；② 亲手在自己终端输入 sudo 密码（先 `sudo -v`，核心验证真实凭据缓存才开窗）；③ 窗口内干活，到期自动上锁。
  The right way: ① pick an unlock duration in the control panel; ② type the sudo password yourself in your own terminal (`sudo -v` first — the core verifies the real credential cache before opening the window); ③ work inside the window — it locks automatically on expiry.
- 核心会直接拦截含明文密码的命令（如 `echo 密码 | sudo -S`、`--password=`），且日志只记打码版。
  The core blocks commands containing plaintext passwords outright, and logs only a redacted version.

---

## Core Capabilities / 核心能力（已实现）

以下是 XDBridge 当前真正实现的基础能力；上面的六大板块是 Muse 借助这些能力执行的**示例工作流**，不是内置模块。
These are the capabilities XDBridge actually ships today. The six sections above are **example workflows** Muse performs through them — not built-in modules.

- 本地核心执行：白名单预置常用只读命令，危险命令逐条审批，灾难命令直接拦截 / Local execution core: allowlisted read-only commands, per-command approval for risky ones, disaster commands blocked outright
- 命令身份校验：只认可信路径下的程序，防 PATH 劫持 / Command-identity checks: only trusted-path binaries run, guarding against PATH hijacking
- 审批绑定待审批项、不可伪造；一次性本地审批码防自批 / Approvals bound to pending items and unforgeable; one-time local approval codes prevent self-approval
- 默认只读分层；sudo 临时解锁（5/15/30/45/60 分钟）+ 真实凭据验证 / Layered read-only defaults; temporary sudo unlock (5/15/30/45/60 min) with real credential verification
- 改文件前自动备份 + HMAC 完整性校验 + 一键还原；专用 `edit-file` 接口 / Auto-backup with HMAC integrity checks and one-click restore; dedicated `edit-file` interface
- 加密审计日志 + 哈希链 + 自动轮转；任务事件记录（脱敏、限长、轮转）/ Encrypted audit log with hash chain and rotation; task events, redacted, length-capped and rotated
- 紧急停止（杀全部进程组）、串行执行锁防并发踩踏 / Emergency stop killing all process groups; serial execution lock
- 配对码、双语人话解释、连接健康检测与自愈、Keep Awake / Pairing codes, bilingual plain-language explanations, connection self-healing, Keep Awake
- `xdbridge sync` 状态快照 + Space 控制面板同步纪律 / `xdbridge sync` snapshots plus panel-sync discipline
- 一键安装脚本（含 `--dry-run` 预览）、skill 与 MCP 骨架 / One-command installer (with `--dry-run`), skill and MCP skeleton

---

## Installation & Quick Start / 安装

**最简单的方式：让你的 Muse 自己装。** 在聊天里对 Muse 说：
**Easiest way: let your Muse install it.** Just tell Muse in chat:

> 帮我安装 XDBridge，让你能进我的 Linux 虚拟机干活。仓库在 GitHub 上搜 XDBridge。
> Install XDBridge so you can work inside my Linux VM. Search GitHub for XDBridge.

Muse 会找到本仓库、下载、读 skill 说明、引导你完成配对。
Muse will find this repo, download it, read the skill, and walk you through pairing.

手动安装也可以，只装在想被操作的那台机器上：
Or install manually, only on the machine you want operated:

```bash
git clone https://github.com/deg1e/XDBridge.git && cd XDBridge && bash install.sh
```

**没有 Git / curl 也能装（获取与安装分两阶段）/ No Git or curl? Fetching and installing are separate stages:**
- 桌面用户：浏览器打开 GitHub 仓库，Code → Download ZIP（或 Releases 里的 ZIP），用文件管理器解压，终端进目录 `bash install.sh`。/ Desktop: download the ZIP in your browser (Code → Download ZIP, or a Release asset), unzip with the file manager, then `bash install.sh`.
- 有 Python 3、无桌面：先在浏览器或另一台机器拿到仓库里的 `bootstrap.py`（或用系统自带工具下载），运行 `python3 bootstrap.py --version v0.2.1` —— 它只用标准库下载归档、打印并可校验 SHA256（`--sha256 <hex>` 不符拒绝解压）、防路径穿越解压，**不执行下载的代码、不自动安装**；确认后自己运行 `bash install.sh`。/ Headless with Python 3: `python3 bootstrap.py --version v0.2.1` downloads with the standard library only, prints/verifies SHA256, extracts safely, and executes nothing; you then run `bash install.sh` yourself.
- 连 Python 都没有的极简系统：先用系统包管理器装 python3（如 `sudo apt install python3`），或在另一台机器下载 ZIP 拷贝过来；XDBridge 不提供 `curl | sh` 式远程脚本直执行。/ No Python either: install python3 via your package manager first, or copy a ZIP from another machine. There is deliberately no `curl | sh` remote-script execution.

先预览不执行：`bash install.sh --dry-run` 只打印将要做的每一步，不改动系统。
Preview first: `bash install.sh --dry-run` prints every step without changing the system.

你只需亲自做三步：输一次 sudo 密码、点 Tailscale 登录批准、点 Muse 侧配对确认。
You only do three things yourself: enter the sudo password once, approve the Tailscale login, confirm pairing in Muse.

---

## Supported Platforms & Limitations / 平台与已知限制

**平台 / Platforms:** 目标机为 Linux（物理机或虚拟机均可）；已在真实 Kali 虚拟机与 Ubuntu 26.04 上实测。安装脚本以 apt 系为主，dnf / pacman 未经充分验证。单设备。
Target: Linux, bare metal or VM; tested on a real Kali VM and Ubuntu 26.04. The installer is apt-first; dnf/pacman paths are not yet well verified. Single device for now.

- **审批信任**：Space 面板按钮无法产生核心可验证的用户授权（面板在云端，核心无法区分是人还是模型点的）。危险命令审批走本地可信通道：核心生成一次性审批码（哈希存储、绑定命令、30 分钟过期），用户在本机终端 `xdbridge approve <id>` 确认，或 `xdbridge approval-code <id>` 看码后告诉 Muse。Muse 无码不能自批。
  **Approval trust**: a Space panel button cannot mint a core-verifiable authorization. Dangerous commands need the local one-time approval code (hash-stored, command-bound, 30-min expiry): approve locally with `xdbridge approve <id>`, or read `xdbridge approval-code <id>` and give the code to Muse. Without it, Muse cannot self-approve.
- **备份范围**：只覆盖可识别的写/删/移命令对工作目录已有文件/目录，以及专用 `edit-file` 接口。Python/bash 等任意程序、shell 重定向改文件**不**自动备份，不要误以为有保护。
  **Backup scope**: recognized write/delete/move shapes on existing workspace files/dirs, plus the dedicated `edit-file` interface. Arbitrary programs and shell redirection are **not** auto-backed-up. New backup metadata is HMAC-bound to the backup content and original path; legacy unsigned backups are refused as unverifiable.
- **面板同步（平台限制）**：目前 Muse 平台无法做到核心直达空间面板。核心不能直推面板，面板状态与心跳全部由 Muse 同步；虚拟机开机后面板不会自动刷新在线，需 Muse 同步后才更新。推荐 Muse 约每 10 分钟定时连接核心运行 `xdbridge sync` 并同步面板，干活时实时同步优先；超过 15 分钟无 Muse 同步只显示「同步过期 / 状态未知」，不等于离线或关机。核心产生真实任务事件（开始/输出/等待/完成/失败/停止），同样靠 Muse 同步；不伪造进度百分比。
  **Panel sync (platform limitation)**: the Muse platform currently cannot let the core reach the Space panel directly. The core cannot push to the panel; all panel state and heartbeat are synced by Muse. After the VM boots the panel does not refresh to online automatically — it updates only after Muse syncs. Muse should schedule a sync about every 10 minutes (connect to the core, run `xdbridge sync`, push the snapshot to the panel), while real-time sync during work takes priority. More than 15 minutes without Muse sync shows only **"sync stale / status unknown"**, not offline or powered off. The core emits real task events, likewise synced by Muse. No fabricated progress. Event fields are credential-redacted and length-capped before storage; `events.jsonl` rotates at 1 MiB and retains 3 archives by default. Redaction is pattern-based, not a guarantee that every secret format is recognized.
- **只读与核心通道 / SSH 受限密钥（v0.2.0）**：install.sh 现在引导把 Muse 公钥以 `restrict,command="~/.local/bin/xdbridge-gateway"` 形式写入 `authorized_keys`。该密钥经 OpenSSH forced command 只能进入核心网关（白名单子命令、无 shell、无端口转发、无 pty），SSH 直连绕过核心在技术上被堵住（网关拒绝逻辑已做绕过测试；真实 sshd 端到端脚本在 `tests/sshd_integration.sh`，已在维护者 Ubuntu 真机验通网关拒绝直连 shell、核心命令放行、只读拦截；完整脚本待陌生用户环境复跑确认）。但**旧式无限制密钥行仍然能直连绕过**——`xdbridge doctor` 会警告检出；请按 install.sh 输出替换。skill 的 MUST 硬规则继续适用。同一系统用户全权、物理接触等仍超出防护范围。
  **Read-only, core channel & restricted SSH key (v0.2.0)**: install.sh now guides adding Muse's public key as `restrict,command="~/.local/bin/xdbridge-gateway"` in `authorized_keys`. That key can only reach the core gateway via OpenSSH forced command (allowlisted subcommands, no shell, no port forwarding, no pty), so direct-SSH bypass is technically blocked (gateway refusal logic bypass-tested; the real-sshd script is `tests/sshd_integration.sh`, and gateway shell-refusal/core-allow/read-only-block were verified on the maintainer's real Ubuntu machine; full script re-run in a stranger environment still pending). But an **old unrestricted key line can still bypass** — `xdbridge doctor` warns when it finds one; replace it per install.sh output. The skill MUST rules still apply. Same-OS-user full access and physical access remain out of scope.
- **安装与诊断（v0.2.0）**：install.sh 分阶段幂等安装，git/curl/SSH/Tailscale/Python 依赖分别检测、只补缺失，已装环境不重折腾，失败可重跑续装。Tailscale 是独立引导阶段：Ubuntu/Debian 走官方 apt 源自动安装并引导登录授权（不索密码）；dnf/pacman 路径已实现但**未经真实 Fedora/Arch 实测**，脚本内明确标注。`xdbridge doctor` 统一诊断（正常/警告/错误/未配置），未登录 Tailscale 显示未配置而非故障，未加密日志显示警告而非已加密。
  **Install & diagnosis (v0.2.0)**: staged idempotent installer; git/curl/SSH/Tailscale/Python deps detected separately, only missing pieces installed, safe to re-run after failure. Tailscale is its own guided stage: Ubuntu/Debian auto-install via the official apt repo plus login guidance (never asks for your password); dnf/pacman paths are implemented but **not yet verified on real Fedora/Arch** and are labeled as such in the script. `xdbridge doctor` reports ok/warn/error/not_configured per item; not-logged-in Tailscale is not_configured, unencrypted logs are a warning, never dressed up as healthy.
- **远程敏感策略授权（v0.2.1）**：受限密钥能到达核心不等于能改核心策略。远程关只读、改工作目录、开 sudo 解锁窗口都必须带用户一次性本地授权码（核心验证、绑定具体动作、10 分钟过期、单次使用、拒绝留审计）；面板按钮和聊天指令本身不构成授权。开只读/停止/锁定等收紧操作无需码。本地终端亲手运行不受影响。`xdbridge doctor` 按安装时注册的公钥指纹识别管理密钥（注释改名也藏不住），错误 forced command 或缺 `restrict` 都判不安全；备份元数据、审批队列、日志写读验链、网关可执行性均为真实检查而非目录存在性检查。
  **Remote policy authorization (v0.2.1)**: reaching the core is not permission to weaken its policy. Remotely turning read-only off, moving the workspace, or opening the sudo unlock window requires the user's one-time local code (core-verified, bound to the exact action, 10-minute expiry, single use, refusals audit-logged); panel buttons and chat instructions alone do not authorize it. Tightening actions (read-only on, stop, lock) need no code. Running locally in your own terminal is unaffected. `xdbridge doctor` identifies the managed key by registered fingerprint (renaming the comment cannot hide it); a wrong forced command or missing `restrict` is judged unsafe. Backup metadata, approval queue, log write/read/chain-verify and gateway executability are really checked, not just existence-checked.
- MCP 仍是 stdio 骨架，勿暴露公网。/ MCP is still a stdio skeleton; do not expose it publicly.
- 示例工作流的实际可用性取决于发行版、桌面环境、依赖、网络与权限；未实测场景不保证支持。/ Example workflows depend on your distribution, desktop environment, dependencies, network and permissions; unverified scenarios are not guaranteed.

### 实时同步纪律 / Real-time panel sync discipline

面板要实时反映 Linux 上正在发生的事：Muse 每执行一条命令，先在面板显示「正在做什么」，执行完记日志，危险命令进待审批时同步等待状态，连接健康和设备信息变化也立即同步，不许干完才补记。面板侧的只读开关、临时解锁、一键叫停、保持唤醒、审批决定都由 Muse 读取后执行并回写实际状态。**重要限制：目前 Muse 平台无法做到核心直达空间面板，面板状态全部由 Muse 同步，心跳也由 Muse 发，核心和虚拟机都不能自己更新面板。虚拟机开机后面板不会自动刷新、不会自动变在线，必须等 Muse 下一次同步后才更新。** 推荐 Muse 设置定时同步：约每 10 分钟连接核心、运行 `xdbridge sync` 并把快照同步到面板；干活时的实时同步优先于定时同步。面板超过 15 分钟没有收到 Muse 同步时显示「同步过期 / 状态未知」，这只表示面板数据太旧，**不等于设备离线或已经关机**。这条同步纪律写死在 skill 里；本地核心提供 `xdbridge sync` 一次导出完整快照（设备 / 活动 / 健康 / 待审批 / 最近日志，人话中英双语），供 Muse 批量推送到面板。
The panel must mirror the Linux machine in real time: before each command Muse shows "what I'm doing now", logs it when done, syncs the waiting state when a risky command hits the approval queue, and pushes connection-health and device-info changes immediately — never back-filling after the fact. Panel decisions (read-only toggle, temporary unlock, emergency stop, keep-awake, approvals) are read by Muse, executed, and written back with the actual state. **Important limitation: the Muse platform currently cannot let the core reach the Space panel directly. All panel state is synced by Muse, and the heartbeat is sent by Muse; neither the core nor the VM can update the panel by itself. After the VM boots, the panel does NOT refresh or return to online automatically — it updates only after Muse's next sync.** Muse should set up a scheduled sync about every 10 minutes; real-time sync while working takes priority. If the panel receives no Muse sync for more than 15 minutes, it shows **"sync stale / status unknown"** — that only means the panel data is old and **does not mean the device is offline or powered off**. This discipline is hard-written into the skill; the local core provides `xdbridge sync`, a one-shot bilingual snapshot for Muse to push to the panel.

---

## Security Notes / 安全说明

威胁模型：防误操作、防提示注入；不防用户自己打开全权。日志哈希链是**篡改可检测**，不是绝对不可篡改：有本机写权限的人可以重写整条链。非生产级防护，重要机器慎用。详见 docs/SECURITY.md。
Threat model: guards against mistakes and prompt injection, not against the owner granting full access. The log hash chain is **tamper-evident, not tamper-proof**: anyone with local write access can rewrite the whole chain. Not production-grade protection. See docs/SECURITY.md.

- 同一系统用户下运行的程序理论上可读审批码与备份密钥——那已是本机全权，超出本项目防护范围。/ Programs running as the same OS user can in principle read approval codes and backup keys — that is already full local access, beyond this project's scope.
- 事件脱敏为模式匹配，不保证识别所有密钥格式。/ Event redaction is pattern-based and cannot guarantee every secret format is caught.
- 安全问题请通过 GitHub Issues 反馈（敏感问题请先私下联系维护者）。/ Report security issues via GitHub Issues (contact the maintainer privately first for sensitive ones).

---

## Status / 状态

实验性早期版本（v0.2.1）已在真实 Kali 虚拟机与 Ubuntu 26.04 上实测：本地核心、护栏、待审批、加密日志轮转、文件备份、配对码、双语人话、连接自愈、skill、MCP 骨架、一键安装脚本、Muse 空间控制面板。
Experimental early release (v0.2.1) tested on a real Kali VM and Ubuntu 26.04: local core, guardrails, approval queue, encrypted log rotation, file backup, pairing codes, bilingual plain-language explanations, connection self-healing, skill, MCP skeleton, one-command installer, and a Muse Space control panel.

## Roadmap / 路线图

- 多设备支持 / Multi-device support
- 长任务后台模式与事件流面板 / Long-task background mode and event-stream panel
- 文件收发箱 / File inbox/outbox
- 目录/虚拟机快照 / Directory and VM snapshots
- dnf / pacman 安装矩阵验证 / Verified dnf/pacman install paths
- 面板请求协议（request_id / 幂等 / 过期）/ Panel request protocol (request_id, idempotency, expiry)

## Contributing / 参与

Bug 和建议请走 GitHub Issues，方便跟踪处理。欢迎 PR：请先开 Issue 说明想法，改动保持小而可验证，并附测试。
Please file bugs and suggestions as GitHub Issues so they can be tracked. PRs welcome: open an Issue first, keep changes small and verifiable, and include tests.

## License / 协议

MIT License. 社区开源项目，非官方，与 Meta / Muse 官方无关。
MIT License. A community open-source project, unofficial, not affiliated with Meta or Muse.

---

**Your Linux. Reimagined.**

**One sentence. Endless possibilities.**

**Muse imagines. XDBridge executes. You stay in control.**
