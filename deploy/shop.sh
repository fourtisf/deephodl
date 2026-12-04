#!/usr/bin/env bash
# Installs the Burrowlight gems shop server (server/shop.js) on this Ubuntu VPS as a systemd service.
# Run as root from the repo folder. Safe to re-run after every `git pull`: it updates the code and
# restarts the service, and never replaces an existing env file, TLS certificate or signing key.
#
#   sudo bash deploy/shop.sh                     # this server's public IPv4 address is detected
#   sudo bash deploy/shop.sh --ip 203.0.113.7    # or given
#
# Afterwards put STEAM_KEY and STEAM_APPID in /etc/burrowlight-shop.env and run
#   systemctl restart burrowlight-shop
# (until then every endpoint answers 503). It also installs a daily backup timer
# (/var/lib/burrowlight-shop-backup, 30 days). The last thing it prints is the content
# for the app's shop.json (url, cert, fingerprint, pub, identity).
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SVC=burrowlight-shop
USR=burrowlight-shop
APP=/opt/burrowlight-shop
ENVF=/etc/burrowlight-shop.env
TLSDIR=/etc/burrowlight-shop
UNIT=/etc/systemd/system/$SVC.service
BACKUP=/var/lib/burrowlight-shop-backup
BACKUP_BIN=/usr/local/sbin/burrowlight-shop-backup
usage() { sed -n '2,13p' "$0"; exit 1; }

IP=""; IP_GIVEN=0
while [ $# -gt 0 ]; do
  case "$1" in
    --ip) [ $# -ge 2 ] || usage; IP="$2"; IP_GIVEN=1; shift 2 ;;
    --ip=*) IP="${1#--ip=}"; IP_GIVEN=1; shift ;;
    -h|--help) usage ;;
    *) echo "ERROR: unknown argument: $1"; usage ;;
  esac
done

[ "$(id -u)" -eq 0 ] || { echo "ERROR: run as root (sudo bash deploy/shop.sh)"; exit 1; }
[ -f "$REPO/server/shop.js" ] && [ -f "$REPO/server/catalog.json" ] || { echo "ERROR: server/shop.js not found; run this from the Burrowlight repo folder"; exit 1; }
command -v systemctl >/dev/null || { echo "ERROR: this script needs systemd (Ubuntu 20.04 or newer)"; exit 1; }
export DEBIAN_FRONTEND=noninteractive

# 2) Settings file (only written when it does not exist yet; it holds the Steam key later).
if [ ! -f "$ENVF" ]; then
  ( umask 077; cat > "$ENVF" <<EOF
# Burrowlight shop server settings, read by systemd. Keep this file private (mode 0600).
# STEAM_KEY: the publisher Web API key with the Microtransactions permission. Never share it.
STEAM_KEY=
# STEAM_APPID: the game's App ID from Steamworks.
STEAM_APPID=
# 1 = Steam sandbox (no money moves). Before Valve's review set 0 AND a new SHOP_DATA folder
# (e.g. /var/lib/burrowlight-shop-live), then re-run deploy/shop.sh: the server refuses to use
# sandbox data for live. The new folder gets a new signing key, so put the newly printed
# shop.json into the release build.
SHOP_SANDBOX=1
SHOP_PORT=8443
SHOP_TLS_CERT=$TLSDIR/cert.pem
SHOP_TLS_KEY=$TLSDIR/key.pem
SHOP_DATA=/var/lib/burrowlight-shop
EOF
  )
  echo "OK: wrote $ENVF (fill in STEAM_KEY and STEAM_APPID)"
else
  echo "OK: kept the existing $ENVF"
fi
chown root:root "$ENVF"
chmod 0600 "$ENVF"
envval() { sed -n "s/^[[:space:]]*$1=//p" "$ENVF" | tail -n 1 | sed -e 's/[[:space:]]*$//' -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"; }
PORT="$(envval SHOP_PORT)"; PORT="${PORT:-8443}"
CERT="$(envval SHOP_TLS_CERT)"
KEY="$(envval SHOP_TLS_KEY)"
DATA="$(envval SHOP_DATA)"; DATA="${DATA:-/var/lib/burrowlight-shop}"
IDENT="$(envval SHOP_IDENTITY)"; IDENT="${IDENT:-burrowlight-shop}"
[[ "$PORT" =~ ^[0-9]+$ ]] && [ "$PORT" -ge 1024 ] && [ "$PORT" -le 65535 ] || { echo "ERROR: SHOP_PORT in $ENVF must be a port between 1024 and 65535"; exit 1; }
[ -n "$CERT" ] && [ -n "$KEY" ] || { echo "ERROR: set SHOP_TLS_CERT and SHOP_TLS_KEY in $ENVF (the app only talks HTTPS)"; exit 1; }
[[ "$DATA" = /* ]] || { echo "ERROR: SHOP_DATA in $ENVF must be an absolute path"; exit 1; }

# 3) Service user and data folder (db.json, ledger.jsonl, sign_key.pem).
if ! id -u "$USR" >/dev/null 2>&1; then
  useradd --system --home-dir "$DATA" --no-create-home --shell /usr/sbin/nologin "$USR"
  echo "OK: created system user $USR"
fi
install -d -m 0700 -o "$USR" -g "$USR" "$DATA"
chown -R "$USR:$USR" "$DATA"
chmod 0700 "$DATA"

# 3b) Node.js 22 or newer that the service user can run, openssl.
#     A node from nvm (/root, /home) or snap cannot be started by the hardened service
#     (ProtectHome, its own user): then NodeSource's /usr/bin/node is installed and used.
node_major() { local v; v="$("$1" -p 'process.versions.node.split(".")[0]' 2>/dev/null)" || v=0; echo "${v:-0}"; }
node_usable() {
  [ -n "$1" ] && [ -x "$1" ] || return 1
  case "$1" in /root/*|/home/*|/snap/*) return 1 ;; esac
  [ "$(node_major "$1")" -ge 22 ] || return 1
  (cd / && runuser -u "$USR" -- "$1" -e '') >/dev/null 2>&1
}
NODE="$(command -v node 2>/dev/null || true)"
[ -n "$NODE" ] && NODE="$(readlink -f "$NODE")"
if ! node_usable "$NODE"; then
  [ -n "$NODE" ] && echo "NOTE: $NODE ($("$NODE" -v 2>/dev/null || echo '?')) cannot be used by the service (needs Node 22+, outside /root, /home and /snap, runnable by $USR)"
  echo "== Installing Node.js 22 (NodeSource) to /usr/bin/node"
  apt-get update -y
  apt-get install -y ca-certificates curl gnupg
  SETUP="$(mktemp)"
  curl -fsSL https://deb.nodesource.com/setup_22.x -o "$SETUP"
  bash "$SETUP"
  rm -f "$SETUP"
  apt-get install -y nodejs
  NODE=/usr/bin/node
  node_usable "$NODE" || { echo "ERROR: $NODE is not Node.js 22 or newer, or $USR cannot run it (found $("$NODE" -v 2>/dev/null || echo none))"; exit 1; }
fi
command -v openssl >/dev/null || apt-get install -y openssl
echo "OK: Node.js $("$NODE" -v) at $NODE"

# 4) The server code (copied, so the service never reads the repo folder).
install -d -m 0755 -o root -g root "$APP"
install -m 0644 -o root -g root "$REPO/server/shop.js" "$APP/shop.js"
install -m 0644 -o root -g root "$REPO/server/catalog.json" "$APP/catalog.json"
"$NODE" -e 'require(process.argv[1]).loadCatalog(process.argv[2])' "$APP/shop.js" "$APP/catalog.json" || { echo "ERROR: server/catalog.json is not valid"; exit 1; }
echo "OK: server code in $APP"

# 5) Public IPv4 address for the certificate and the url.
is_ipv4() { [[ "$1" =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})$ ]] || return 1; local o; for o in "${BASH_REMATCH[@]:1}"; do [ "$o" -le 255 ] || return 1; done; }
is_private() { case "$1" in 10.*|127.*|169.254.*|192.168.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*|100.6[4-9].*|100.[7-9][0-9].*|100.1[01][0-9].*|100.12[0-7].*) return 0 ;; esac; return 1; }
if [ -z "$IP" ]; then
  DEV="$(ip -4 route show default 2>/dev/null | awk '{for (i = 1; i < NF; i++) if ($i == "dev") { print $(i + 1); exit }}')"
  [ -n "$DEV" ] && IP="$(ip -4 -o addr show dev "$DEV" scope global 2>/dev/null | awk '{split($4, a, "/"); print a[1]; exit}')"
  [ -n "$IP" ] || IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
fi
is_ipv4 "$IP" || { echo "ERROR: could not work out this server's public IPv4 address; pass it with --ip <address>"; exit 1; }
if is_private "$IP"; then
  if [ "$IP_GIVEN" = 1 ]; then echo "WARNING: $IP is a private address; players outside that network cannot reach it."
  else echo "ERROR: the detected address $IP is private (the server is behind NAT). Pass the public one: bash deploy/shop.sh --ip <public ip>"; exit 1; fi
fi
echo "OK: public address $IP"

# 6) Self-signed TLS certificate (made once; the app pins it by its fingerprint).
install -d -m 0750 -o root -g "$USR" "$TLSDIR"
for f in "$CERT" "$KEY"; do [ -d "$(dirname "$f")" ] || { echo "ERROR: folder $(dirname "$f") does not exist"; exit 1; }; done
if [ -f "$CERT" ] && [ -f "$KEY" ]; then
  echo "OK: kept the existing certificate $CERT"
  if ! openssl x509 -in "$CERT" -noout -text 2>/dev/null | grep -qE "IP Address:${IP//./\\.}(,|[[:space:]]*$)"; then
    echo "WARNING: the existing certificate is not for $IP. To replace it: delete $CERT and $KEY, re-run this script,"
    echo "         and put the new cert and fingerprint into the app's shop.json (old app builds stop reaching the shop)."
  fi
elif [ -f "$CERT" ] || [ -f "$KEY" ]; then
  echo "ERROR: only one of $CERT and $KEY exists. Restore the other one, or delete both and re-run."; exit 1
else
  TMPD="$(mktemp -d)"
  if ! OUT="$(cd "$TMPD" && umask 077 && openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 -subj "/CN=burrowlight-shop" -addext "subjectAltName=IP:$IP" -keyout key.pem -out cert.pem 2>&1)"; then
    echo "$OUT"; rm -rf "$TMPD"; echo "ERROR: openssl could not make the certificate"; exit 1
  fi
  install -m 0640 -o root -g "$USR" "$TMPD/key.pem" "$KEY"
  install -m 0644 -o root -g root "$TMPD/cert.pem" "$CERT"
  rm -rf "$TMPD"
  echo "OK: made a self-signed certificate for IP $IP (valid 10 years): $CERT"
fi
# The service must be able to read the key (never rewritten, only its owner and mode are fixed).
chown root:"$USR" "$KEY"
chmod 0640 "$KEY"

# 7) systemd unit (hardened; the only writable folder is the data folder).
UNIT_NEW="$(mktemp)"
cat > "$UNIT_NEW" <<EOF
# Burrowlight gems shop server (written by deploy/shop.sh)
[Unit]
Description=Burrowlight gems shop server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$USR
Group=$USR
EnvironmentFile=$ENVF
Environment=NODE_ENV=production
ExecStart=$NODE $APP/shop.js
Restart=always
RestartSec=3
UMask=0077
LimitNOFILE=8192
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$DATA
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectKernelLogs=true
ProtectControlGroups=true
ProtectClock=true
ProtectHostname=true
ProtectProc=invisible
RestrictSUIDSGID=true
RestrictNamespaces=true
RestrictRealtime=true
LockPersonality=true
RemoveIPC=true
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK
CapabilityBoundingSet=
AmbientCapabilities=
SystemCallArchitectures=native

[Install]
WantedBy=multi-user.target
EOF
if [ ! -f "$UNIT" ] || ! cmp -s "$UNIT_NEW" "$UNIT"; then
  install -m 0644 -o root -g root "$UNIT_NEW" "$UNIT"
  echo "OK: wrote $UNIT"
fi
rm -f "$UNIT_NEW"
systemctl daemon-reload
systemctl enable "$SVC" >/dev/null 2>&1
systemctl restart "$SVC"

# 8) Firewall.
if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q '^Status: active'; then
  ufw allow "$PORT/tcp" >/dev/null
  echo "OK: port $PORT/tcp is open in ufw"
fi

# 9) Wait for the service and its signing key (created on first start).
for _ in $(seq 1 30); do
  if systemctl is-active --quiet "$SVC" && [ -s "$DATA/sign_key.pem" ]; then break; fi
  sleep 1
done
if ! systemctl is-active --quiet "$SVC" || [ ! -s "$DATA/sign_key.pem" ]; then
  journalctl -u "$SVC" -n 30 --no-pager 2>/dev/null || true
  echo "ERROR: the service did not start. See: journalctl -u $SVC -n 50"; exit 1
fi
if command -v curl >/dev/null; then
  CODE=000
  for _ in $(seq 1 15); do
    CODE="$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 --cacert "$CERT" --connect-to "$IP:$PORT:127.0.0.1:$PORT" "https://$IP:$PORT/v1/wallet" || true)"
    # 401 = running (no token sent); 503 = running but STEAM_KEY / STEAM_APPID are not set yet
    { [ "$CODE" = 401 ] || [ "$CODE" = 503 ]; } && break
    sleep 1
  done
  if [ "$CODE" = 401 ] || [ "$CODE" = 503 ]; then echo "OK: the shop answers on https://$IP:$PORT (TLS checked against the certificate)"
  else echo "WARNING: no answer from https://127.0.0.1:$PORT yet (HTTP $CODE). See: journalctl -u $SVC -n 50"; fi
fi
echo "OK: service $SVC is running"
if [ -z "$(envval STEAM_KEY)" ] || [ -z "$(envval STEAM_APPID)" ]; then
  echo
  echo "NEXT: put STEAM_KEY and STEAM_APPID in $ENVF, then run: systemctl restart $SVC"
fi

# 9b) Daily backup of the shop data (db.json, ledger.jsonl, sign_key.pem), kept 30 days.
cat > "$BACKUP_BIN.new" <<EOF
#!/bin/sh
# Burrowlight shop backup (written by deploy/shop.sh, run daily by $SVC-backup.timer).
set -eu
umask 077
install -d -m 0700 -o root -g root "$BACKUP"
chmod 0700 "$BACKUP"
cd "$DATA"
FILES=""
for f in db.json ledger.jsonl sign_key.pem; do if [ -f "\$f" ]; then FILES="\$FILES \$f"; fi; done
[ -n "\$FILES" ] || { echo "nothing to back up in $DATA"; exit 0; }
OUT="$BACKUP/shop-\$(date -u +%Y-%m-%d).tar.gz"
# db.json is replaced by rename, so tar always reads one whole version of it.
tar -czf "\$OUT.tmp" \$FILES
mv -f "\$OUT.tmp" "\$OUT"
find "$BACKUP" -maxdepth 1 -name 'shop-*.tar.gz' -mtime +30 -delete
echo "backup written: \$OUT"
EOF
install -m 0700 -o root -g root "$BACKUP_BIN.new" "$BACKUP_BIN"
rm -f "$BACKUP_BIN.new"
cat > "/etc/systemd/system/$SVC-backup.service" <<EOF
# Burrowlight shop backup (written by deploy/shop.sh)
[Unit]
Description=Burrowlight gems shop backup

[Service]
Type=oneshot
ExecStart=$BACKUP_BIN
EOF
cat > "/etc/systemd/system/$SVC-backup.timer" <<EOF
# Burrowlight shop backup, once a day (written by deploy/shop.sh)
[Unit]
Description=Daily backup of the Burrowlight gems shop data

[Timer]
OnCalendar=daily
RandomizedDelaySec=30min
Persistent=true

[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now "$SVC-backup.timer" >/dev/null 2>&1
"$BACKUP_BIN" >/dev/null && echo "OK: daily backup timer on (30 days kept in $BACKUP); first backup written"
echo "REMINDER: $BACKUP is on this same VPS. Copy it off the server regularly, for example from your own computer:"
echo "            scp -r root@$IP:$BACKUP ./burrowlight-shop-backup"
echo "          Keep a copy of $DATA/sign_key.pem offline as well: without it no shipped app accepts new purchases."
echo "          To delete a player's record: systemctl stop $SVC; runuser -u $USR -- env SHOP_DATA=$DATA $NODE $APP/shop.js --forget <steamid>; systemctl start $SVC"

# 10) Values for the app's shop.json (also saved to $TLSDIR/shop.json; nothing in it is secret).
SHOPJSON="$("$NODE" - "$CERT" "$DATA/sign_key.pem" "https://$IP:$PORT" "$IDENT" <<'JS'
const fs = require('fs');
const crypto = require('crypto');
const [certFile, keyFile, url, identity] = process.argv.slice(2);
const cert = fs.readFileSync(certFile, 'utf8');
const fingerprint = new crypto.X509Certificate(cert).fingerprint256;
const pub = crypto.createPublicKey(fs.readFileSync(keyFile)).export({ type: 'spki', format: 'pem' });
process.stdout.write(JSON.stringify({ url, cert, fingerprint, pub, identity }, null, 2) + '\n');
JS
)"
printf '%s\n' "$SHOPJSON" > "$TLSDIR/shop.json"
chmod 0644 "$TLSDIR/shop.json"
echo
echo "== shop.json for the app (put it next to main.js; copy of it: $TLSDIR/shop.json)"
printf '%s\n' "$SHOPJSON"
