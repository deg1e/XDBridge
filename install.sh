#!/usr/bin/env bash
# XDBridge one-click install (auditable). Community open source, unofficial, MIT.
# Usage: git clone <repo> && cd XDBridge && bash install.sh
#   (bash, not ./, so a lost exec bit never blocks install; no curl | sh for XDBridge itself)
#
# Staged and idempotent: git / curl / SSH / Tailscale / Python deps are each
# detected separately and only the missing pieces are installed — an already
# working environment is never reworked. Safe to re-run after any failure or
# interruption; completed stages are skipped.
#
# Three steps you must do yourself (cannot be automated, for safety):
#   1) Enter your sudo password once (the script never stores it)
#   2) Approve the Tailscale login once (adds this device to YOUR private network;
#      XDBridge never asks for your Tailscale password)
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
fail() { echo "❌ Stuck at: $1"; echo "   Possible cause: $2"; echo "   Next step: $3"; echo "   (Safe to re-run bash install.sh after fixing: finished stages are skipped.)"; exit 1; }
info() { echo "▶ $1"; }
REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="${XDBRIDGE_INSTALL_DIR:-$HOME/.local/share/xdbridge}"
DISTRO_ID=""; DISTRO_CODENAME=""
if [ -r /etc/os-release ]; then
  DISTRO_ID="$(. /etc/os-release; echo "${ID:-}")"
  DISTRO_CODENAME="$(. /etc/os-release; echo "${VERSION_CODENAME:-}")"
fi
if command -v apt-get >/dev/null; then PKG="apt-get"; elif command -v dnf >/dev/null; then PKG="dnf"; elif command -v pacman >/dev/null; then PKG="pacman"; else PKG=""; fi
pkg_install() { # pkg_install <apt pkgs> <dnf pkgs> <pacman pkgs>
  case "$PKG" in
    apt-get) run sudo apt-get update && run sudo apt-get install -y $1 ;;
    dnf) run sudo dnf install -y $2 ;;
    # No -Sy here: refreshing the sync DB then installing selected packages
    # is a partial upgrade, which Arch does not support and can break the
    # system. Install against the existing DB; on failure the user runs a
    # full `sudo pacman -Syu` themselves, then re-runs this script.
    pacman) run sudo pacman -S --needed --noconfirm $3 ;;
    *) return 1 ;;
  esac
}

[ "$PKG" = pacman ] && echo "   ⚠️ Arch path not yet verified on a real machine; this script never does a partial upgrade (no pacman -Sy <pkg>). If installs fail with stale-DB errors, run a full sudo pacman -Syu yourself, then re-run."
[ "$PKG" = dnf ] && echo "   ⚠️ Fedora/RHEL path not yet verified on a real machine."
info "Stage 1/6: environment check (distro=${DISTRO_ID:-unknown} codename=${DISTRO_CODENAME:-unknown} pkg=${PKG:-none})"
[ -n "$PKG" ] || fail "unrecognized package manager" "not a Debian/Fedora/Arch family system" "install git, curl, openssh-server, python3 and tailscale manually, then re-run"

info "Stage 2/6: base dependencies — each detected separately, only missing ones installed"
# python3 is required; git/curl are needed during install (optional afterwards)
if ! command -v python3 >/dev/null; then
  pkg_install "python3" "python3" "python" || fail "python3 installation failed" "network or package-source problem" "check network, then re-run"
else echo "   python3 present, skipping"; fi
python3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" \
  || fail "Python too old" "XDBridge needs Python >= 3.10" "install a newer python3, then re-run"
for dep in git curl; do
  if command -v "$dep" >/dev/null; then echo "   $dep present, skipping";
  else pkg_install "$dep ca-certificates" "$dep ca-certificates" "$dep ca-certificates" \
    || fail "$dep installation failed" "network or package-source problem" "check network, then re-run"; fi
done
if command -v sshd >/dev/null || [ -x /usr/sbin/sshd ]; then echo "   sshd present, skipping";
else pkg_install "openssh-server" "openssh-server" "openssh" \
  || fail "OpenSSH installation failed" "network or package-source problem" "check network, then re-run"; fi
# cryptography is optional-but-recommended: without it logs are plaintext (honestly reported)
if python3 -c "import cryptography" >/dev/null 2>&1; then echo "   python3-cryptography present, skipping";
else pkg_install "python3-cryptography" "python3-cryptography" "python-cryptography" \
  || echo "   ⚠️ Encryption component failed: logs fall back to plaintext with strict permissions; status/doctor honestly report log_encrypted=false"; fi

info "Stage 3/6: Tailscale — your private network so Muse can reach this machine without exposing public ports"
echo "   What it is: Tailscale puts this machine and your Muse on one private encrypted network."
echo "   XDBridge never asks for your Tailscale password; you approve the login yourself in your browser."
if command -v tailscale >/dev/null; then
  echo "   Tailscale already installed, skipping install (existing setup untouched)"
else
  case "$PKG" in
    apt-get)
      # Official Tailscale apt repository (pkgs.tailscale.com), keyring-verified.
      # Ubuntu/Debian path; other apt distros fall back to manual guidance.
      case "$DISTRO_ID" in ubuntu|debian)
        [ -n "$DISTRO_CODENAME" ] || fail "cannot detect distro codename" "/etc/os-release lacks VERSION_CODENAME" "install Tailscale manually from https://tailscale.com/download/linux , then re-run"
        if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] add official Tailscale apt repo for $DISTRO_ID/$DISTRO_CODENAME and install tailscale";
        else
          run sudo mkdir -p /usr/share/keyrings
          curl -fsSL "https://pkgs.tailscale.com/stable/$DISTRO_ID/$DISTRO_CODENAME.noarmor.gpg" \
            | sudo tee /usr/share/keyrings/tailscale-archive-keyring.gpg >/dev/null \
            || fail "Tailscale repo key download failed" "network problem" "check network/proxy, then re-run; or install manually from https://tailscale.com/download/linux"
          curl -fsSL "https://pkgs.tailscale.com/stable/$DISTRO_ID/$DISTRO_CODENAME.tailscale-keyring.list" \
            | sudo tee /etc/apt/sources.list.d/tailscale.list >/dev/null \
            || fail "Tailscale repo list download failed" "network problem" "check network/proxy, then re-run"
          run sudo apt-get update && run sudo apt-get install -y tailscale \
            || fail "Tailscale installation failed" "package-source problem" "see https://tailscale.com/download/linux for manual install, then re-run"
        fi ;;
      *) fail "Tailscale auto-install not verified for distro '$DISTRO_ID'" "only Ubuntu/Debian apt path is verified" "install from https://tailscale.com/download/linux , then re-run bash install.sh" ;;
      esac ;;
    dnf)
      # Fedora/RHEL-family official repo. NOT yet verified on a real Fedora machine.
      echo "   ⚠️ dnf Tailscale path is implemented but not yet verified on real Fedora/Rocky."
      if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] ensure dnf config-manager plugin, add official Tailscale dnf repo and install tailscale";
      else
        # config-manager comes from a plugin (dnf-plugins-core on dnf4,
        # dnf5-plugins on dnf5); install it first if missing.
        if ! sudo dnf config-manager --help >/dev/null 2>&1; then
          run sudo dnf install -y dnf-plugins-core || run sudo dnf install -y dnf5-plugins \
            || fail "dnf config-manager plugin installation failed" "plugin package unavailable" "install Tailscale manually from https://tailscale.com/download/linux , then re-run"
        fi
        run sudo dnf config-manager --add-repo https://pkgs.tailscale.com/stable/fedora/tailscale.repo \
          && run sudo dnf install -y tailscale \
          || fail "Tailscale installation failed" "package-source problem" "see https://tailscale.com/download/linux , then re-run"
      fi ;;
    pacman)
      echo "   ⚠️ pacman Tailscale path is implemented but not yet verified on real Arch."
      pkg_install "" "" "tailscale" || fail "Tailscale installation failed" "package-source problem" "see https://tailscale.com/download/linux , then re-run" ;;
  esac
fi
# start tailscaled + ssh (skip if already enabled+running)
for svc in ssh sshd tailscaled; do
  if systemctl is-enabled "$svc" >/dev/null 2>&1 && systemctl is-active "$svc" >/dev/null 2>&1; then
    echo "   $svc already enabled and running, skipping"
  elif systemctl list-unit-files "$svc.service" >/dev/null 2>&1; then
    run sudo systemctl enable --now "$svc" 2>/dev/null || echo "   ⚠️ Failed to enable $svc; check manually: systemctl status $svc"
  fi
done
# login guidance: never collect credentials; user approves in browser
if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] check tailscale status; if not logged in, guide: sudo tailscale up";
elif tailscale status >/dev/null 2>&1 && tailscale ip -4 >/dev/null 2>&1; then
  echo "   Tailscale connected, IP: $(tailscale ip -4 | head -1)"
else
  echo "   👉 Tailscale login needed (one approval click, your password stays yours):"
  echo "      Run:  sudo tailscale up"
  echo "      A login URL will print; open it and approve this device."
  echo "      Then re-run bash install.sh to verify, or just continue: core install below does not depend on it."
fi

info "Stage 4/6: XDBridge local core -> $INSTALL_DIR"
if [ "$DRY_RUN" = 1 ]; then
  echo "   [dry-run] mkdir -p $INSTALL_DIR $HOME/.local/bin; cp -r $REPO_DIR/core $INSTALL_DIR/; write xdbridge + xdbridge-gateway wrappers"
else
mkdir -p "$INSTALL_DIR" "$HOME/.local/bin"
cp -r "$REPO_DIR/core" "$INSTALL_DIR/"
cat > "$HOME/.local/bin/xdbridge" <<EOF
#!/usr/bin/env bash
PYTHONPATH="$INSTALL_DIR" exec python3 -m core.cli "\$@"
EOF
cat > "$HOME/.local/bin/xdbridge-gateway" <<EOF
#!/usr/bin/env bash
# SSH forced-command gateway: restricted keys can only reach the core.
PYTHONPATH="$INSTALL_DIR" exec python3 -m core.gateway "\$@"
EOF
chmod +x "$HOME/.local/bin/xdbridge" "$HOME/.local/bin/xdbridge-gateway"
mkdir -p "$HOME/.xdbridge/logs"; chmod 700 "$HOME/.xdbridge" "$HOME/.xdbridge/logs"
[ -f "$HOME/.xdbridge/id_ed25519" ] || ssh-keygen -t ed25519 -N "" -f "$HOME/.xdbridge/id_ed25519" -C "xdbridge" >/dev/null
chmod 600 "$HOME/.xdbridge/id_ed25519"
fi

info "Stage 5/6: initialize core + connection watchdog"
if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] xdbridge init; xdbridge status; install xdbridge-health user service";
else
if [ -n "${XDBRIDGE_LANGUAGE:-}" ]; then "$HOME/.local/bin/xdbridge" init --language "$XDBRIDGE_LANGUAGE";
else "$HOME/.local/bin/xdbridge" init; fi
"$HOME/.local/bin/xdbridge" status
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
  echo "   Watchdog started (60s checks, passwordless self-heal only)."
else echo "   ⚠️ User service failed to start (possibly no systemd user session). Run manually: xdbridge health --watch --interval 60"; fi
fi

info "Stage 6/6: diagnosis (xdbridge doctor)"
if [ "$DRY_RUN" = 1 ]; then echo "   [dry-run] xdbridge doctor; xdbridge pair-code"; echo "✅ Dry run complete: nothing was changed."; exit 0; fi
"$HOME/.local/bin/xdbridge" doctor || echo "   ⚠️ Doctor found items above (warn/error/not_configured) — follow each next_step; re-running install.sh is safe."
CODE="$("$HOME/.local/bin/xdbridge" pair-code)"
echo ""
echo "✅ Installed. Your pairing code is: $CODE (valid for 10 minutes, single use)"
echo "   Confirm pairing in Muse (manual step 3). Read-only by default; dangerous commands ask first."
echo ""
echo "Next: let your Muse in over SSH with a RESTRICTED key (never share your password):"
echo "   1) Ask your Muse for its SSH public key (one line starting with ssh-ed25519)."
echo "   2) Add it to authorized_keys WITH the forced-command restriction, so that key"
echo "      can only reach the XDBridge core — no direct shell, no port forwarding:"
echo "      mkdir -p ~/.ssh && chmod 700 ~/.ssh"
echo "      echo 'restrict,command=\"$HOME/.local/bin/xdbridge-gateway\" <paste Muse public key here>' >> ~/.ssh/authorized_keys"
echo "      chmod 600 ~/.ssh/authorized_keys"
echo "   3) If Tailscale is not connected yet: sudo tailscale up (approve in browser),"
echo "      then tell Muse your username and Tailscale IP (tailscale ip -4)."
echo "   4) Register the key fingerprint so doctor can identify it (comment text proves nothing):"
echo "      xdbridge register-key '<paste Muse public key line here>'"
echo "   To revoke Muse later, delete that one line from ~/.ssh/authorized_keys."
echo "   Health check anytime: xdbridge doctor"
