# XDBridge — Let Your Muse Operate Your Own Linux Computer, Safely

> **给 Muse 用的开源桥：让云端 Muse 安全操作你自己的 Linux 电脑 / 虚拟机，但钥匙在你手里。**
> **An open-source bridge for Muse: let your cloud Muse safely operate your own Linux computer / virtual machine — while you keep the keys.**

**XDBridge**（XD = 小豆 / Xiaodou）是社区开源工具，**非官方**，与 Meta / Muse 官方无关。MIT 协议。
XDBridge is a community open-source project, **unofficial**, not affiliated with Meta or Muse. MIT License.

**Keywords / 关键词:** Muse, AI agent, remote control own computer, SSH, Tailscale, Linux, VM, virtual machine, MCP, skill, control panel, 云端 agent 操作本地电脑, 云端 Muse 操作虚拟机, 远程操作自己的电脑, AI 智能体进本地 Linux

## 这是什么 / What is it

Muse 住在云端，碰不到你的真机。XDBridge 在中间搭桥：目标机装本地核心，Muse 经 skill/MCP 通道发命令，你在 Muse 空间控制面板里看状态、审批危险命令、一键叫停。
Muse lives in the cloud and cannot touch your machine. XDBridge bridges that gap: a local core on your target machine, a skill/MCP channel for Muse, and a Space control panel inside Muse where you watch status, approve risky commands, and hit emergency stop.

**适合谁 / Who is it for**

- Windows + 虚拟机 Linux 用户：只在虚拟机里装，物理机不用装，Muse 进虚拟机干活。
  Windows + Linux VM users: install inside the VM only; Muse works inside your VM.
- 纯 Linux 用户：直接装，Muse 进你的 Linux 干活。
  Pure Linux users: install directly; Muse works on your Linux box.
- 想要安全感的用户：默认只读、危险命令逐条审批、永不收集密码、加密日志、文件备份。
  Safety-conscious users: read-only by default, per-command approval, never collects passwords, encrypted audit log, file backups.

## 安装 / Install

**最简单的方式：让你的 Muse 自己装。** 在聊天里对 Muse 说：
**Easiest way: let your Muse install it.** Just tell Muse in chat:

> 帮我安装 XDBridge，让你能进我的 Linux 虚拟机干活。仓库在 GitHub 上搜 XDBridge。
> Install XDBridge so you can work inside my Linux VM. Search GitHub for XDBridge.

Muse 会找到本仓库、下载、读 skill 说明、引导你完成配对。
Muse will find this repo, download it, read the skill, and walk you through pairing.

手动安装也可以，只装在想被操作的那台机器上：
Or install manually, only on the machine you want operated:

```bash
git clone https://github.com/deg1e/XDBridge.git && cd XDBridge && ./install.sh
```

先预览不执行：`./install.sh --dry-run` 只打印将要做的每一步，不改动系统。
Preview first: `./install.sh --dry-run` prints every step without changing the system.

你只需亲自做三步：输一次 sudo 密码、点 Tailscale 登录批准、点 Muse 侧配对确认。
You only do three things yourself: enter the sudo password once, approve the Tailscale login, confirm pairing in Muse.

## 安全底线 / Safety baseline

- 默认只读，写权限主动解锁 / Read-only by default; write access is opt-in
- 白名单预置常用只读命令，危险命令翻译成人话逐条审批 / Allowlist of common read-only commands; risky commands explained in plain language and approved one by one
- 永不收集用户密码；sudo 临时解锁须先亲手 `sudo -v`，核心验证真实凭据缓存才开窗，审批绑定待审批项不可伪造 / Never collects passwords; sudo unlock requires your own `sudo -v` first and the core verifies the real credential cache; approvals are bound to pending items and cannot be forged
- 改文件前自动备份（覆盖范围见已知限制），可一键还原 / Auto-backup before edits (see limitations for scope), one-click restore
- 日志本地加密文件夹 + 哈希链 + 自动轮转 / Local encrypted audit log with hash chain and rotation
- 一键叫停真停 / Emergency stop actually kills the process
- 不暴露公网端口，走 Tailscale 私有网络 / No public ports; Tailscale private network only
- 连接健康检测与自愈（代理开关搅断连接时自动恢复）/ Connection health checks and self-healing (auto-recovery when proxy toggles break the link)

威胁模型：防误操作、防提示注入；不防用户自己打开全权。日志哈希链是**篡改可检测**，不是绝对不可篡改：有本机写权限的人可以重写整条链。非生产级防护，重要机器慎用。详见 docs/SECURITY.md。
Threat model: guards against mistakes and prompt injection, not against the owner granting full access. The log hash chain is **tamper-evident, not tamper-proof**: anyone with local write access can rewrite the whole chain. Not production-grade protection. See docs/SECURITY.md.

## ⛔ 永不接收密码 / Never share your password

很多用户喜欢一了百了，把 sudo 密码直接告诉 Muse 图省事。**不要这样做，Muse 也必须拒绝。**
Many users want to hand over their sudo password once and be done with it. **Don't — and Muse must refuse it.**

- 为什么信任也不行：风险不在 Muse 本人，而在存储与传输。密码一旦说出口，可能留在聊天记录、日志、备份里，任一环泄露，整台机器就没了。
  Why trust is not enough: the risk is in storage and transit. Once spoken, a password can linger in chat history, logs and backups; one leak loses the whole machine.
- 正确做法三步：① 在控制面板选临时解锁时长；② 亲手在自己终端输入 sudo 密码；③ 窗口内干活，到期自动上锁。
  The right way: ① pick an unlock duration in the control panel; ② type the sudo password yourself in your own terminal; ③ work inside the window — it locks automatically on expiry.
- 核心会直接拦截含明文密码的命令（如 `echo 密码 | sudo -S`、`--password=`），且日志只记打码版。
  The core blocks commands containing plaintext passwords outright, and logs only a redacted version.

## 实时同步 / Real-time panel sync

面板要实时反映 Linux 上正在发生的事：Muse 每执行一条命令，先在面板显示「正在做什么」，执行完记日志，危险命令进待审批时同步等待状态，连接健康和设备信息变化也立即同步，不许干完才补记。面板侧的只读开关、临时解锁、一键叫停、保持唤醒、审批决定都由 Muse 读取后执行并回写实际状态；**重要限制：目前 Muse 平台无法做到核心直达空间面板，面板状态全部由 Muse 同步，心跳也由 Muse 发，核心和虚拟机都不能自己更新面板。虚拟机开机后面板不会自动刷新、不会自动变在线，必须等 Muse 下一次同步后才更新。** 推荐 Muse 设置定时同步：约每 10 分钟连接核心、运行 `xdbridge sync` 并把快照同步到面板；干活时的实时同步优先于定时同步，命令开始、结束、等待审批和状态变化都应立即同步，不等下一个定时周期。面板超过 15 分钟没有收到 Muse 同步时显示「同步过期 / 状态未知」，这只表示面板数据太旧，**不等于设备离线或已经关机**。这条同步纪律写死在 skill 里；本地核心提供 `xdbridge sync` 一次导出完整快照（设备 / 活动 / 健康 / 待审批 / 最近日志，人话中英双语），供 Muse 批量推送到面板。
The panel must mirror the Linux machine in real time: before each command Muse shows "what I'm doing now", logs it when done, syncs the waiting state when a risky command hits the approval queue, and pushes connection-health and device-info changes immediately — never back-filling after the fact. Panel decisions (read-only toggle, temporary unlock, emergency stop, keep-awake, approvals) are read by Muse, executed, and written back with the actual state; **Important limitation: the Muse platform currently cannot let the core reach the Space panel directly. All panel state is synced by Muse, and the heartbeat is sent by Muse; neither the core nor the VM can update the panel by itself. After the VM boots, the panel does NOT refresh or return to online automatically — it updates only after Muse's next sync.** Muse should set up a scheduled sync that connects to the core about every 10 minutes, runs `xdbridge sync`, and pushes the snapshot to the panel. Real-time sync while working takes priority over the schedule: command start/finish, waiting-for-approval, and state changes are synced immediately rather than waiting for the next scheduled run. If the panel receives no Muse sync for more than 15 minutes, it shows **"sync stale / status unknown"**; that only means the panel data is old and **does not mean the device is offline or powered off**. This discipline is hard-written into the skill; the local core provides `xdbridge sync`, a one-shot snapshot (device / activity / health / pending / recent logs, bilingual plain language) for Muse to push to the panel.

## 已知限制 / Known limitations

- **审批信任**：Space 面板按钮无法产生核心可验证的用户授权（面板在云端，核心无法区分是人还是模型点的）。危险命令审批走本地可信通道：核心生成一次性审批码（哈希存储、绑定命令、30 分钟过期），用户在本机终端 `xdbridge approve <id>` 确认，或 `xdbridge approval-code <id>` 看码后告诉 Muse。Muse 无码不能自批。
  **Approval trust**: a Space panel button cannot mint a core-verifiable authorization. Dangerous commands need the local one-time approval code (hash-stored, command-bound, 30-min expiry): approve locally with `xdbridge approve <id>`, or read `xdbridge approval-code <id>` and give the code to Muse. Without it, Muse cannot self-approve.
- **备份范围**：只覆盖可识别的写/删/移命令对工作目录已有文件/目录，以及专用 `edit-file` 接口。Python/bash 等任意程序、shell 重定向改文件**不**自动备份，不要误以为有保护。
  **Backup scope**: recognized write/delete/move shapes on existing workspace files/dirs, plus the dedicated `edit-file` interface. Arbitrary programs and shell redirection are **not** auto-backed-up. New backup metadata is HMAC-bound to the backup content and original path; legacy unsigned backups are refused as unverifiable.
- **面板同步（平台限制）**：目前 Muse 平台无法做到核心直达空间面板。核心不能直推面板，面板状态与心跳全部由 Muse 同步；虚拟机开机后面板不会自动刷新在线，需 Muse 同步后才更新。推荐 Muse 约每 10 分钟定时连接核心运行 `xdbridge sync` 并同步面板，干活时实时同步优先；超过 15 分钟无 Muse 同步只显示「同步过期 / 状态未知」，不等于离线或关机。核心产生真实任务事件（开始/输出/等待/完成/失败/停止），同样靠 Muse 同步；不伪造进度百分比。
  **Panel sync (platform limitation)**: the Muse platform currently cannot let the core reach the Space panel directly. The core cannot push to the panel; all panel state and heartbeat are synced by Muse. After the VM boots the panel does not refresh to online automatically — it updates only after Muse syncs. Muse should schedule a sync about every 10 minutes (connect to the core, run `xdbridge sync`, push the snapshot to the panel), while real-time sync during work takes priority. More than 15 minutes without Muse sync shows only **"sync stale / status unknown"**, not offline or powered off. The core emits real task events, likewise synced by Muse. No fabricated progress. Event fields are credential-redacted and length-capped before storage; `events.jsonl` rotates at 1 MiB and retains 3 archives by default. Redaction is pattern-based, not a guarantee that every secret format is recognized.
- MCP 仍是 stdio 骨架，勿暴露公网。/ MCP is still a stdio skeleton; do not expose it publicly.

## 反馈 / Feedback

Bug 和建议请走 GitHub Issues，方便跟踪处理。
Please file bugs and suggestions as GitHub Issues so they can be tracked.

## 状态 / Status

雏形（MVP）已在真实 Kali 虚拟机上实测：本地核心、护栏、待审批、加密日志轮转、文件备份、配对码、双语人话、连接自愈、skill、MCP 骨架、一键安装脚本、Muse 空间控制面板。
Prototype (MVP) tested on a real Kali VM: local core, guardrails, approval queue, encrypted log rotation, file backup, pairing codes, bilingual plain-language explanations, connection self-healing, skill, MCP skeleton, one-command installer, and a Muse Space control panel.

后续计划：多设备、目录/虚拟机快照、长任务队列、文件收发箱。
Roadmap: multi-device, directory/VM snapshots, long-task queue, file inbox/outbox.
