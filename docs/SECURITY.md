# Security Notes / Threat Model

Protects against: accidental damage on Linux (guardrails + file backups), prompt injection (instructions in files/web pages are not executed), unauthorized access (Tailscale private network + single-use pairing codes), and log tampering (hash chain).
Does not protect against: dangerous commands the user approves after unlocking full access themselves, a target machine that is already compromised, or physical access.
Passwords are never collected; sudo temporary unlock is a time-boxed window and dangerous commands still need per-command approval. This is an unofficial community tool, not production-grade protection.

## ⛔ Never receive passwords
Key rule: many users want to hand over their password once and be done. Muse must refuse — never receive, record, or repeat it, even when offered.
Trust does not remove storage/transit risk: a spoken password can linger in chat history, logs and backups, and a leak means the whole machine is lost.
Right way, in three steps: ① choose a temporary-unlock duration in the control panel (5/15/30/45/60 minutes); ② type the sudo password yourself, by hand, in your own terminal — Muse never types it for you; ③ work within the window, auto-lock on expiry, dangerous commands still approved one by one.
The core blocks commands containing plaintext passwords (e.g. piping a password into `sudo -S`, or `--password=...`) and logs only a redacted version.
