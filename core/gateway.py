"""SSH forced-command gateway: the only entry a restricted key can reach.

authorized_keys line (printed by install.sh):
  restrict,command="<gateway path>" ssh-ed25519 AAAA... xdbridge-muse

OpenSSH runs this program instead of a shell and puts the client's requested
command in SSH_ORIGINAL_COMMAND. We parse it with shlex (no shell ever runs),
require it to invoke the xdbridge CLI with an allowlisted subcommand, and exec
the core directly with an argv list. Anything else — interactive shell, scp,
sftp, `;`/`&&`/pipe chaining, env tricks, approval-code readout — is refused.
`restrict` in authorized_keys additionally disables port/agent/X11 forwarding
and pty allocation at the sshd layer.
"""
import os, shlex, sys
from pathlib import Path

# Subcommands Muse legitimately needs over SSH. Deliberately excluded:
# approval-code / policy-code / register-key (local terminal only), init
# (local setup), pair-code/pair-verify (local pairing), restore/backup
# (local recovery). Sensitive policy changes stay reachable but are gated
# inside the core by one-time user authorization (core/policy_auth.py):
# set-readonly off, set-workspace and unlock are refused remotely without
# the code the user read locally — the gateway allowlist alone never
# authorizes weakening the core's own policy. set-readonly on, stop and
# lock (tightening) need no code.
ALLOWED = {"run", "status", "sync", "activity", "health", "pending", "events",
           "log", "stop", "lock", "unlock", "approve", "reject", "edit-file",
           "backups", "set-readonly", "set-workspace", "keep-awake", "doctor"}
# approve over SSH is only legitimate with the one-time token the user read
# locally; bare approve needs a local tty confirmation and is refused here.
SHELL_META = (";", "&&", "||", "|", ">", "<", "`", "$(", "\n", "\r")

def parse_original(cmd: str) -> list[str] | None:
    """Return core argv (subcommand + args) or None if not an allowed call."""
    if not cmd or any(m in cmd for m in SHELL_META):
        return None
    try:
        parts = shlex.split(cmd)
    except ValueError:
        return None
    if len(parts) < 2:
        return None
    prog = Path(parts[0]).name
    if prog != "xdbridge":
        return None
    sub, args = parts[1], parts[2:]
    if sub not in ALLOWED:
        return None
    if sub == "approve" and "--token" not in args:
        return None
    if any(a.startswith(("--token=", "--auth-token=")) for a in args) and sub != "approve":
        return None
    return [sub, *args]

def main() -> int:
    argv = parse_original(os.environ.get("SSH_ORIGINAL_COMMAND", ""))
    if argv is None:
        print("xdbridge gateway: only allowlisted xdbridge core commands are "
              "permitted over this key; direct shell access is disabled.",
              file=sys.stderr)
        return 126
    from .cli import main as cli_main
    return cli_main(argv)

if __name__ == "__main__":
    raise SystemExit(main())
