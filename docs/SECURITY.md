# Security Notes / Threat Model

Protects against: accidental damage on Linux (guardrails + file backups), prompt injection (instructions in files/web pages are not executed), unauthorized access (Tailscale private network + single-use pairing codes), and log tampering detection (hash chain — see limits below).
Does not protect against: dangerous commands the user approves after unlocking full access themselves, a target machine that is already compromised, or physical access.
Passwords are never collected; sudo temporary unlock is a time-boxed window and dangerous commands still need per-command approval. This is an unofficial community tool, not production-grade protection.

## ⛔ Never receive passwords
Key rule: many users want to hand over their password once and be done. Muse must refuse — never receive, record, or repeat it, even when offered.
Trust does not remove storage/transit risk: a spoken password can linger in chat history, logs and backups, and a leak means the whole machine is lost.
Right way, in three steps: ① choose a temporary-unlock duration in the control panel (5/15/30/45/60 minutes); ② type the sudo password yourself, by hand, in your own terminal — Muse never types it for you; ③ work within the window, auto-lock on expiry, dangerous commands still approved one by one.
The core blocks commands containing plaintext passwords (e.g. piping a password into `sudo -S`, or `--password=...`) and logs only a redacted version.

## Hash chain: tamper-evident, not tamper-proof (XB-07)
The audit log's hash chain makes edits *detectable*: changing or deleting an entry breaks the chain and `xdbridge log --verify` fails. It does **not** make tampering impossible. Someone with write access to the machine (same user, root, or a compromised target) can rewrite the whole log and recompute a fresh, self-consistent chain, or delete the log entirely. Encryption at rest protects confidentiality against casual reading, not against the account owner. Treat the log as evidence against mistakes and casual edits, not as proof against a determined local attacker. For stronger guarantees you would need off-device anchoring (e.g. periodically exporting chain heads elsewhere), which this prototype does not do.

## Command identity (XB-03)
Path-style command names (`./ls`, `/tmp/echo`, `FOO=bar ls`) are rejected. Bare names resolve only inside trusted system directories (`/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`), execution uses that trusted PATH, and loader/interpreter injection variables (`LD_PRELOAD`, `PYTHONPATH`, ...) are stripped from the environment. A same-named binary planted in the workspace cannot impersonate an allowlisted command.

## Sudo unlock vs credential (XB-01)
The panel unlock window and the OS sudo credential cache are separate. Before any sudo command the core probes `sudo -n true`; if the credential has expired it fails fast with a structured `sudo_credential_missing` error instead of hanging on a password prompt, and sudo is always invoked with `-n`. Locking/stopping runs `sudo -k` to clear the cached credential. Passwords are still never collected.
