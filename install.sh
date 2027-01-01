#!/usr/bin/env bash
# XDBridge one-click install (early prototype, auditable). Community open source, unofficial, MIT.
# Usage: git clone <repo> && cd XDBridge && bash install.sh  (bash, not ./, so a lost exec bit never blocks install)
# No curl | sh: download the repository first, read the script, then run it.
# Three steps you must do yourself (cannot be automated, for safety):
#   1) Enter your sudo password once (the script never stores it)
#   2) Approve the Tailscale login once (adds this device to your own private network)
#   3) Confirm pairing on the Muse side once (confirm it is your own device)
set -euo pipefail
DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    -h|--help) echo "Usage: bash install.sh [--dry-run]"; echo "  --dry-run  print every step without changing the system"; exit 0 ;;
    *) echo "❌ Unknown option: $arg"; echo "   Next step: run bash install.sh --help"; exit 1 ;;
  esac
done
run() { if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] $*"; else "$@"; fi; }
fail() { echo "❌ Stuck at: $1"; echo "   Possible cause: $2"; echo "   Next step: $3"; exit 1; }
info() { echo "▶ $1"; }
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="${XDBRIDGE_INSTALL_DIR:-$HOME/.local/share/xdbridge}"

info "Preflight system check"
command -v python3 >/dev/null || fail "python3 not found" "Python 3 is not installed" "install python3 with your package manager, then re-run this script (safe to re-run)"
if command -v apt-get >/dev/null; then PKG="apt-get"; elif command -v dnf >/dev/null; then PKG="dnf"; elif command -v pacman >/dev/null; then PKG="pacman"; else fail "unrecognized package manager" "not a Debian/Fedora/Arch family system" "install openssh-server and tailscale manually, then re-run"; fi
echo "   Package manager: $PKG"

info "Installing base dependencies curl/git/ca-certificates (skipped if present)"
MISSING=""
for dep in curl git; do command -v "$dep" >/dev/null || MISSING="$MISSING $dep"; done
if [ -n "$MISSING" ]; then
  case "$PKG" in
    apt-get) run sudo apt-get update && run sudo apt-get install -y curl git ca-certificates ;;
    dnf) run sudo dnf install -y curl git ca-certificates ;;
    pacman) run sudo pacman -Sy --noconfirm curl git ca-certificates ;;
  esac || fail "base dependency installation failed" "network or package-source problem" "check your network, then re-run bash install.sh"
else echo "   Already present, skipping"; fi

info "Installing OpenSSH server (skipped if present)"
if ! command -v sshd >/dev/null && [ ! -x /usr/sbin/sshd ]; then
  case "$PKG" in
    apt-get) run sudo apt-get update && run sudo apt-get install -y openssh-server ;;
    dnf) run sudo dnf install -y openssh-server ;;
    pacman) run sudo pacman -Sy --noconfirm openssh ;;
  esac || fail "OpenSSH installation failed" "network or package-source problem" "check your network, then re-run this script"
else echo "   Already present, skipping"; fi

info "Installing log-encryption component python3-cryptography (skipped if present)"
if ! python3 -c "import cryptography" >/dev/null 2>&1; then
  case "$PKG" in
    apt-get) run sudo apt-get update && run sudo apt-get install -y python3-cryptography ;;
    dnf) run sudo dnf install -y python3-cryptography ;;
    pacman) run sudo pacman -Sy --noconfirm python-cryptography ;;
  esac || echo "   ⚠️ Encryption component failed to install: logs fall back to plaintext with strict permissions, and status will honestly report log_encrypted=false"
else echo "   Already present, skipping"; fi

info "Installing Tailscale (skipped if present; no curl|sh)"
if ! command -v tailscale >/dev/null; then
  echo "   Follow the official Tailscale docs to add the official package source for your distro and install, or download the official package and verify its signature first."
  echo "   Then re-run this script (safe to re-run; existing config will not be broken)."
  fail "Tailscale is not installed" "this prototype does not add third-party package sources automatically" "curl is now installed: run the official Tailscale installer yourself (curl -fsSL https://tailscale.com/install.sh | sh), then re-run bash install.sh"
else echo "   Already present, skipping"; fi

info "Installing the XDBridge local core to $INSTALL_DIR"
if [ "$DRY_RUN" = 1 ]; then
  echo "   [dry-run] mkdir -p $INSTALL_DIR $HOME/.local/bin; cp -r $REPO_DIR/core $INSTALL_DIR/; write $HOME/.local/bin/xdbridge wrapper"
else
mkdir -p "$INSTALL_DIR" "$HOME/.local/bin"
cp -r "$REPO_DIR/core" "$INSTALL_DIR/"
cat > "$HOME/.local/bin/xdbridge" <<EOF
#!/usr/bin/env bash
PYTHONPATH="$INSTALL_DIR" exec python3 -m core.cli "\$@"
EOF
chmod +x "$HOME/.local/bin/xdbridge"
fi

info "Generating keys (existing keys are kept)"
if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] create $HOME/.xdbridge/logs (700) and ed25519 key if missing"; else
mkdir -p "$HOME/.xdbridge/logs"; chmod 700 "$HOME/.xdbridge" "$HOME/.xdbridge/logs"
[ -f "$HOME/.xdbridge/id_ed25519" ] || ssh-keygen -t ed25519 -N "" -f "$HOME/.xdbridge/id_ed25519" -C "xdbridge" >/dev/null
chmod 600 "$HOME/.xdbridge/id_ed25519"
fi

info "Enabling services and start-on-boot"
for svc in ssh sshd tailscaled; do
  if systemctl is-enabled "$svc" >/dev/null 2>&1 && systemctl is-active "$svc" >/dev/null 2>&1; then
    echo "   $svc already enabled and running, skipping"
  elif systemctl list-unit-files "$svc.service" >/dev/null 2>&1; then
    run sudo systemctl enable --now "$svc" 2>/dev/null || echo "   ⚠️ Failed to enable $svc at boot; check manually with: systemctl status $svc"
  fi
done

info "Tailscale login (needs one approval click from you)"
tailscale status >/dev/null 2>&1 || { echo "   Run: sudo tailscale up , then approve this device in your browser to join your private network."; }

info "Initializing the local core and self-checking (language auto-detected from LANG/LC_ALL: zh* -> Chinese, otherwise English; override with XDBRIDGE_LANGUAGE=zh|en)"
echo "   Current LANG=${LANG:-unset} LC_ALL=${LC_ALL:-unset}"
if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] xdbridge init; xdbridge status"; else
if [ -n "${XDBRIDGE_LANGUAGE:-}" ]; then
  "$HOME/.local/bin/xdbridge" init --language "$XDBRIDGE_LANGUAGE"
else
  "$HOME/.local/bin/xdbridge" init
fi
"$HOME/.local/bin/xdbridge" status
fi

info "Installing the connection watchdog (systemd user service, no sudo): auto-detects and self-heals when toggling a proxy breaks Tailscale"
if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] write systemd user unit xdbridge-health.service and enable it"; else
mkdir -p "$HOME/.config/systemd/user"
cat > "$HOME/.config/systemd/user/xdbridge-health.service" <<EOF
[Unit]
Description=XDBridge connection watchdog (proxy/Tailscale/SSH health + self-heal)
After=network-online.target

[Service]
ExecStart=$HOME/.local/bin/xdbridge health --watch --interval 60
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
EOF
if systemctl --user daemon-reload >/dev/null 2>&1 && systemctl --user enable --now xdbridge-health.service >/dev/null 2>&1; then
  echo "   Watchdog started: checks every 60 seconds, logs state changes to the encrypted log, self-heals when offline (passwordless actions only)."
  echo "   View: systemctl --user status xdbridge-health; manual check: xdbridge health; manual heal: xdbridge health --heal"
else
  echo "   ⚠️ User service failed to start (possibly no systemd user session). Run manually: xdbridge health --watch --interval 60"
fi
fi
if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] xdbridge health; xdbridge pair-code"; echo "✅ Dry run complete: nothing was changed. Re-run without --dry-run to install."; exit 0; fi
"$HOME/.local/bin/xdbridge" health || echo "   ⚠️ Connection is currently unhealthy; see the message above. Try xdbridge health --heal to recover automatically"
CODE="$("$HOME/.local/bin/xdbridge" pair-code)"
echo ""
echo "✅ Installed. Your pairing code is: $CODE (valid for 10 minutes, single use)"
echo "   Confirm pairing in Muse (manual step 3), then Muse can work on this machine."
echo "   Read-only by default; dangerous commands are translated into plain language and ask you first; the Space has a one-click emergency stop."
echo ""
echo "Next: let your Muse in over SSH (one manual step, never share your password):"
echo "   1) Ask your Muse for its SSH public key (one line starting with ssh-ed25519)."
echo "   2) Paste it into authorized_keys on this machine:"
echo "      mkdir -p ~/.ssh && chmod 700 ~/.ssh"
echo "      echo '<paste Muse public key here>' >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
echo "   3) Run: sudo tailscale up   (approve this device), then tell Muse your username and Tailscale IP (tailscale ip -4)."
echo "   To revoke Muse later, delete that one line from ~/.ssh/authorized_keys."
