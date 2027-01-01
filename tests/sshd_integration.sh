#!/usr/bin/env bash
# Real-sshd end-to-end test for the restricted gateway key.
# Spins up a throwaway sshd on 127.0.0.1:22299 with its own host key and a
# temp HOME; never touches the system sshd or your real authorized_keys.
# Requires: sshd binary, ssh, ssh-keygen, python3. Run from repo root:
#   bash tests/sshd_integration.sh
# Exit 0 = all checks passed; prints PASS/FAIL per check.
set -u
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SSHD="$(command -v sshd || echo /usr/sbin/sshd)"
PORT=22299
TMP="$(mktemp -d)"
export HOME="$TMP/home"; mkdir -p "$HOME/.ssh" "$HOME/.local/bin"
export XDBRIDGE_HOME="$HOME/.xdbridge"
PASS=0; FAIL=0
check() { # check <name> <expected-substring> <actual>
  if printf '%s' "$3" | grep -qF "$2"; then echo "PASS $1"; PASS=$((PASS+1));
  else echo "FAIL $1 (want: $2 / got: $3)"; FAIL=$((FAIL+1)); fi
}
cleanup() { [ -f "$TMP/sshd.pid" ] && kill "$(cat "$TMP/sshd.pid")" 2>/dev/null; rm -rf "$TMP"; }
trap cleanup EXIT
[ -x "$SSHD" ] || { echo "SKIP sshd binary not found ($SSHD)"; exit 0; }

# core wrappers + init (read-only default)
cat > "$HOME/.local/bin/xdbridge" <<EOF
#!/usr/bin/env bash
PYTHONPATH="$REPO" exec python3 -m core.cli "\$@"
EOF
cat > "$HOME/.local/bin/xdbridge-gateway" <<EOF
#!/usr/bin/env bash
PYTHONPATH="$REPO" exec python3 -m core.gateway "\$@"
EOF
chmod +x "$HOME/.local/bin/xdbridge" "$HOME/.local/bin/xdbridge-gateway"
"$HOME/.local/bin/xdbridge" init >/dev/null

ssh-keygen -t ed25519 -N "" -f "$TMP/host_key" -q
ssh-keygen -t ed25519 -N "" -f "$TMP/client_key" -q -C "renamed-comment"
PUB="$(cat "$TMP/client_key.pub")"
printf 'restrict,command="%s" %s\n' "$HOME/.local/bin/xdbridge-gateway" "$PUB" > "$HOME/.ssh/authorized_keys"
chmod 700 "$HOME/.ssh"; chmod 600 "$HOME/.ssh/authorized_keys"
cat > "$TMP/sshd_config" <<EOF
Port $PORT
ListenAddress 127.0.0.1
HostKey $TMP/host_key
PidFile $TMP/sshd.pid
AuthorizedKeysFile $HOME/.ssh/authorized_keys
PasswordAuthentication no
PubkeyAuthentication yes
StrictModes no
UsePAM no
EOF
"$SSHD" -f "$TMP/sshd_config" -E "$TMP/sshd.log" || { echo "FAIL sshd start"; cat "$TMP/sshd.log"; exit 1; }
sleep 1
SSH="ssh -i $TMP/client_key -p $PORT -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes -o ConnectTimeout=5 $(id -un)@127.0.0.1"

check "legal core command" '"ok": true' "$($SSH 'xdbridge status' 2>&1)"
check "run echo via core" 'gateway-ok' "$($SSH 'xdbridge run "echo gateway-ok"' 2>&1)"
check "plain shell refused" 'direct shell access is disabled' "$($SSH 'id' 2>&1)"
check "command chain refused" 'direct shell access is disabled' "$($SSH 'xdbridge status; id' 2>&1)"
check "scp refused" 'direct shell access is disabled' "$(scp -i "$TMP/client_key" -P $PORT -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes /etc/hostname "$(id -un)@127.0.0.1:/tmp/x" 2>&1)"
check "sftp refused" 'direct shell access is disabled' "$(printf 'quit\n' | sftp -i "$TMP/client_key" -P $PORT -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes "$(id -un)@127.0.0.1" 2>&1)"
check "port forwarding refused" 'administratively prohibited' "$(ssh -i "$TMP/client_key" -p $PORT -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes -o ExitOnForwardFailure=yes -L 18080:127.0.0.1:80 -N -f "$(id -un)@127.0.0.1" 2>&1; echo "exit=$?")"
check "unauthorized readonly-off refused" 'policy_auth_required' "$($SSH 'xdbridge set-readonly off' 2>&1)"
check "readonly still on" '"read_only": true' "$($SSH 'xdbridge status' 2>&1)"
check "readonly on allowed" '"read_only": true' "$($SSH 'xdbridge set-readonly on' 2>&1)"
# old unrestricted key detection by doctor (fingerprint registry)
printf '%s\n' "$PUB" >> "$HOME/.ssh/authorized_keys"
python3 -c "
import sys; sys.path.insert(0, '$REPO')
from core import keys
keys.register(open('$TMP/client_key.pub').read())"
check "doctor flags unrestricted duplicate" 'unsafe' "$("$HOME/.local/bin/xdbridge" doctor 2>&1)"
# revocation: remove key lines -> connection must fail
: > "$HOME/.ssh/authorized_keys"
check "revoked key cannot connect" 'Permission denied' "$($SSH 'xdbridge status' 2>&1)"

echo "sshd integration: $PASS passed, $FAIL failed"
[ "$FAIL" = 0 ]
