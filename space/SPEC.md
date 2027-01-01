# XDBridge Space Control Panel — Full Specification

The panel is a **Muse Space created by each user's own Muse** from this
spec. XDBridge Core ships no web frontend and serves no page. The panel
shows state and records user decisions; Muse executes them against the
local core (CLI/MCP) and writes back the *actual* result. Never display
success the core has not confirmed.

## Components and data fields

| Component | Fields | Source |
|---|---|---|
| Device header | hostname, OS name/version, workspace, assistant name, language, last-sync time | `xdbridge sync` → `device`; `updatedeviceinfo` (incl. `workdir`) |
| Connection health | Tailscale online, SSH reachable, proxy status, self-heal status | `sync` → `health`; `updateconnectionhealth` |
| Activity | idle / working / waiting_approval, current task plain language zh+en, last completed | `sync` → `activity` + `recent_events`; `updateactivity` |
| Pending approvals | pending_id, command, plain language zh+en, reason, status | `sync` → `pending`; `recordcommand` (dangerous) |
| Recent operations | latest 10 kept, 3 shown, scrollable; real result succeeded/failed/blocked/timeout | `recordcommand` with `result` |
| Panel actions | latest 10 user decisions, 3 shown, scrollable | panel decision records |
| Controls | read-only toggle, unlock slider 5/15/30/45/60, keep-awake switch, red emergency stop | request records |
| Safety notice | never-share-password + approval-code explanation, bilingual | static |

## MCP operations Muse may call

`run_command`, `approve_pending(id, token)`, `reject_pending(id)`,
`edit_file(path, content)`, `events`, `status`, `log`, `stop`.
There is no `approved` boolean and no `--approve` flag.

## Approval trust model (read carefully)

**A Space panel button cannot produce a core-verifiable user authorization.**
The panel runs in Muse's cloud; the core has no way to verify that a human,
rather than the model, clicked "approve". Pretending otherwise would let
Muse approve its own dangerous commands. This is a platform limitation,
stated plainly rather than papered over with prompt instructions.

The trusted channel is local:

1. A dangerous command creates a pending item; the core generates a
   one-time approval code (8 hex chars, 30-minute expiry, 5 attempts max),
   stores only its hash bound to `pending_id` + exact command, and writes
   the plaintext only to a `0600` local file on the target machine.
2. The user approves in one of two ways:
   - **Locally**: `xdbridge approve <pending_id>` in their own terminal,
     confirming interactively (tty required), or
   - **By code**: `xdbridge approval-code <pending_id>` in their own
     terminal (tty required) shows the code; the user gives it to Muse,
     who calls `approve_pending(id, token)`. The core verifies and consumes
     it (single use).
3. The panel's approve button therefore records *intent* and prompts the
   user for the local step; Muse must not report the command executed
   until the core returns success. Reject needs no code (denying is safe).

Residual limitation: anyone with a shell as the same OS user can read the
code file — but that person already has full local access; the boundary
protected here is model-vs-user, not user-vs-user.

## Console request protocol

Each user decision is a request record:
`request_id` (unique), `action`
(requestunlock|cancelunlock|requeststop|clearstop|setreadonly|
decideapprovals|setkeepawake), `created_at`, `expires_at` (unlock/stop
10 min), `status` (pending|processing|completed|failed|expired|cancelled),
`payload`, `result`, `error`.

- Idempotent: a `request_id` executes at most once.
- Expired/cancelled requests never execute.
- Emergency stop outranks all other requests.
- Approvals bind to `pending_id` + exact command + one-time code (above).
- Controls show "recorded, waiting" until Muse writes back real state
  (`updateunlockstatus`, `updatestopstatus`, `updatereadonlystatus`,
  `updatekeepawakestatus`); failures show the reason.

## Task events

Core emits `task_started / task_output / task_waiting_approval /
task_completed / task_failed / task_stopped` with `task_id` + timestamp
(`xdbridge events`, `sync` → `recent_events`). Muse maps these to panel
activity so thinking / executing / waiting / done / failed / stopped are
distinguishable. No percentage progress is ever fabricated; output events
stream line-by-line while a command runs, but the panel only updates when
Muse syncs (the core cannot push to the Space). Event fields are
credential-redacted and length-capped before storage; the core rotates
`events.jsonl` at 1 MiB and retains 3 archives by default. Emergency stop is
terminal: a stopped task must not later be overwritten by failed/completed.

## Creation, self-check, recovery

1. Muse creates the Space from this spec, seeded with one `xdbridge sync`.
2. Self-check: every component renders; every control records a request;
   every sync action exists; bilingual switch works; pending items show
   plain language; approval flow prompts for the local code step. Report
   pass/fail per item; never claim a complete panel after a failed check.
3. Creation failure: say so plainly, keep working via chat + `sync`.
4. Recovery: panel state is a mirror; re-pull `sync` and re-push. Core
   pending/log/events are authoritative. Orphaned tasks after a core crash
   are reconciled in `sync` → `orphaned_tasks`.

## Panel sync cadence / 面板同步节奏

The core cannot reach the Space panel directly (Muse platform
limitation), so Muse is the only sync path. Muse should set up a
scheduled sync about every 10 minutes: connect to the core, run
`xdbridge sync`, and push the snapshot through the panel actions.
Real-time sync while working takes priority over the schedule: command
start/finish, waiting-for-approval, and state changes are synced
immediately, not deferred to the next scheduled run. The panel shows
the last-sync time; after more than 15 minutes without Muse sync it
must show **"sync stale / status unknown"**. Stale sync means only that
panel data is old — it must not be presented as the device being
offline or powered off.

核心无法直达空间面板（Muse 平台限制），Muse 是唯一的同步通道。
Muse 应设置定时同步：约每 10 分钟连接核心、运行 `xdbridge sync`，
再把快照同步到面板。干活时的实时同步优先于定时同步：命令开始、
结束、等待审批和状态变化必须立即同步，不能等下一个定时周期。
面板必须显示最后同步时间；超过 15 分钟没有 Muse 同步时显示
**「同步过期 / 状态未知」**。同步过期只表示面板数据太旧，不能写成
设备离线或已经关机。

## Explicit limits

- Panel approval ≠ core-verifiable authorization (see trust model above).
- No core→Space push (Muse platform limitation): the core cannot reach
  the Space panel directly. Panel state and heartbeat are Muse-driven
  only. Recommended cadence is a Muse scheduled sync about every
  10 minutes (`xdbridge sync` → panel actions), with real-time sync
  during work taking priority. After more than 15 minutes without Muse
  sync, show "sync stale / status unknown" — never equate stale sync
  with offline or powered off. Booting the VM does NOT refresh the panel
  to online automatically; it updates only after Muse's next sync.
  Panel copy must say this and must not claim auto-connection on boot.
  Heartbeat reflects Muse activity, while core health comes from
  `health`/`sync` snapshots.
- Backup coverage: recognized write/delete/move shapes on existing
  workspace files/dirs + `edit_file`. Arbitrary programs (python/bash/…)
  and shell redirection are **not** auto-backed-up.
- Keep-awake inside a Linux VM cannot change a Windows host power plan.


## Doctor / restricted key (v0.2.0)
Panel health should mirror `xdbridge doctor` statuses honestly: ok / warn / error / not_configured. Not-logged-in Tailscale is not_configured (not offline/failure); unencrypted logs are warn. Muse's SSH key must be the forced-command restricted line from install.sh, registered by fingerprint (`xdbridge register-key`); an unsafe managed-key warning from doctor must be surfaced to the user, not hidden. Panel controls that weaken policy (read-only off, unlock) only record intent: the core additionally requires the user's one-time local policy code, so the panel must show a waiting-for-local-code state and never claim the change took effect from the button alone.
