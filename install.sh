#!/usr/bin/env bash
# XDBridge one-click install (early prototype, auditable). Community open source, unofficial, MIT.
# Usage: git clone <repo> && cd XDBridge && ./install.sh
# No curl | sh: download the repository first, read the script, then run it.
# Three steps you must do yourself (cannot be automated, for safety):
#   1) Enter your sudo password once (the script never stores it)
#   2) Approve the Tailscale login once (adds this device to your own private network)
#   3) Confirm pairing on the Muse side once (confirm it is your own device)
set -euo pipefail
fail() { echo "❌ Stuck at: $1"; echo "   Possible cause: $2"; echo "   Next step: $3"; exit 1; }
info() { echo "▶ $1"; }
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="${XDBRIDGE_INSTALL_DIR:-$HOME/.local/share/xdbridge}"

info "Preflight system check"
command -v python3 >/dev/null || fail "python3 not found" "Python 3 is not installed" "install python3 with your package manager, then re-run this script (safe to re-run)"
if command -v apt-get >/dev/null; then PKG="apt-get"; elif command -v dnf >/dev/null; then PKG="dnf"; elif command -v pacman >/dev/null; then PKG="pacman"; else fail "unrecognized package manager" "not a Debian/Fedora/Arch family system" "install openssh-server and tailscale manually, then re-run"; fi
echo "   Package manager: $PKG"

info "Installing OpenSSH server (skipped if present)"
if ! command -v sshd >/dev/null && [ ! -x /usr/sbin/sshd ]; then
  case "$PKG" in
    apt-get) sudo apt-get update && sudo apt-get install -y openssh-server ;;
    dnf) sudo dnf install -y openssh-server ;;
    pacman) sudo pacman -Sy --noconfirm openssh ;;
  esac || fail "OpenSSH installation failed" "network or package-source problem" "check your network, then re-run this script"
else echo "   Already present, skipping"; fi

info "Installing log-encryption component python3-cryptography (skipped if present)"
if ! python3 -c "import cryptography" >/dev/null 2>&1; then
  case "$PKG" in
    apt-get) sudo apt-get update && sudo apt-get install -y python3-cryptography ;;
    dnf) sudo dnf install -y python3-cryptography ;;
    pacman) sudo pacman -Sy --noconfirm python-cryptography ;;
  esac || echo "   ⚠️ Encryption component failed to install: logs fall back to plaintext with strict permissions, and status will honestly report log_encrypted=false"
else echo "   Already present, skipping"; fi

info "Installing Tailscale (skipped if present; no curl|sh)"
if ! command -v tailscale >/dev/null; then
  echo "   Follow the official Tailscale docs to add the official package source for your distro and install, or download the official package and verify its signature first."
  echo "   Then re-run this script (safe to re-run; existing config will not be broken)."
  fail "Tailscale is not installed" "this prototype does not add third-party package sources automatically" "install it manually as described above, then re-run ./install.sh"
else echo "   Already present, skipping"; fi

info "Installing the XDBridge local core to $INSTALL_DIR"
mkdir -p "$INSTALL_DIR" "$HOME/.local/bin"
cp -r "$REPO_DIR/core" "$INSTALL_DIR/"
cat > "$HOME/.local/bin/xdbridge" <<EOF
#!/usr/bin/env bash
PYTHONPATH="$INSTALL_DIR" exec python3 -m core.cli "\$@"
EOF
chmod +x "$HOME/.local/bin/xdbridge"

info "Generating keys (existing keys are kept)"
mkdir -p "$HOME/.xdbridge/logs"; chmod 700 "$HOME/.xdbridge" "$HOME/.xdbridge/logs"
[ -f "$HOME/.xdbridge/id_ed25519" ] || ssh-keygen -t ed25519 -N "" -f "$HOME/.xdbridge/id_ed25519" -C "xdbridge" >/dev/null
chmod 600 "$HOME/.xdbridge/id_ed25519"

info "Enabling services and start-on-boot"
for svc in ssh sshd tailscaled; do
  if systemctl is-enabled "$svc" >/dev/null 2>&1 && systemctl is-active "$svc" >/dev/null 2>&1; then
    echo "   $svc already enabled and running, skipping"
  elif systemctl list-unit-files "$svc.service" >/dev/null 2>&1; then
    sudo systemctl enable --now "$svc" 2>/dev/null || echo "   ⚠️ Failed to enable $svc at boot; check manually with: systemctl status $svc"
  fi
done

info "Tailscale login (needs one approval click from you)"
tailscale status >/dev/null 2>&1 || { echo "   Run: sudo tailscale up , then approve this device in your browser to join your private network."; }

info "Initializing the local core and self-checking (language auto-detected from LANG/LC_ALL: zh* -> Chinese, otherwise English; override with XDBRIDGE_LANGUAGE=zh|en)"
echo "   Current LANG=${LANG:-unset} LC_ALL=${LC_ALL:-unset}"
if [ -n "${XDBRIDGE_LANGUAGE:-}" ]; then
  "$HOME/.local/bin/xdbridge" init --language "$XDBRIDGE_LANGUAGE"
else
  "$HOME/.local/bin/xdbridge" init
fi
"$HOME/.local/bin/xdbridge" status

info "Installing the connection watchdog (systemd user service, no sudo): auto-detects and self-heals when toggling a proxy breaks Tailscale"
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
"$HOME/.local/bin/xdbridge" health || echo "   ⚠️ Connection is currently unhealthy; see the message above. Try xdbridge health --heal to recover automatically"
CODE="$("$HOME/.local/bin/xdbridge" pair-code)"
echo ""
echo "✅ Installed. Your pairing code is: $CODE (valid for 10 minutes, single use)"
echo "   Confirm pairing in Muse (manual step 3), then Muse can work on this machine."
echo "   Read-only by default; dangerous commands are translated into plain language and ask you first; the Space has a one-click emergency stop."
