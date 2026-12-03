#!/usr/bin/env bash
# Publishes the browser version of Burrowlight (game/index.html) on this server as its own site,
# separate from any other site on the machine. Run as root from the repo folder.
# Re-run it after every `git pull` to update the game.
#
#   bash deploy/web.sh --port 8080         # no domain needed: http://<server-ip>:8080/
#   bash deploy/web.sh play.example.com    # own domain: http(s)://play.example.com/ (HTTPS via certbot)
#   add --demo to publish the demo (the game stops after 3 nights); run again without it for the full game
#
# Domain mode needs a DNS "A" record for the domain pointing at this server's IP first.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GAME="$REPO/game/index.html"
ROOT=/var/www/deephold
usage() { sed -n '2,10p' "$0"; exit 1; }
# --demo may appear anywhere in the arguments
DEMO=0; ARGS=(); for a in "$@"; do if [ "$a" = "--demo" ]; then DEMO=1; else ARGS+=("$a"); fi; done; set -- "${ARGS[@]+"${ARGS[@]}"}"
[ -f "$GAME" ] || { echo "ERROR: $GAME not found"; exit 1; }
[ "$(id -u)" -eq 0 ] || { echo "ERROR: run as root (sudo bash deploy/web.sh ...)"; exit 1; }
command -v nginx >/dev/null || { echo "ERROR: nginx is not installed (apt install nginx), or serve $ROOT with your own web server."; exit 1; }

# 1) Work out which nginx site to write.
if [ "${1:-}" = "--port" ]; then
  PORT="${2:-}"
  [[ "$PORT" =~ ^[0-9]+$ ]] && [ "$PORT" -ge 1024 ] && [ "$PORT" -le 65535 ] || { echo "ERROR: use a port between 1024 and 65535, e.g. --port 8080"; exit 1; }
  NAME=deephold-port; LISTEN="$PORT"; SERVER_NAME="_"; DOMAIN=""
else
  DOMAIN="${1:-}"
  [[ "$DOMAIN" =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || usage
  NAME=deephold; LISTEN=80; SERVER_NAME="$DOMAIN"
fi
if [ -d /etc/nginx/sites-available ]; then CONF=/etc/nginx/sites-available/$NAME; LINK=/etc/nginx/sites-enabled/$NAME
else CONF=/etc/nginx/conf.d/$NAME.conf; LINK=""; fi

# 2) Copy the game into its own folder.
mkdir -p "$ROOT"
install -m 644 "$GAME" "$ROOT/index.html"
if [ "$DEMO" = 1 ]; then
  sed -i 's/const DEMO_BUILD=false;/const DEMO_BUILD=true;/' "$ROOT/index.html"
  grep -q 'const DEMO_BUILD=true;' "$ROOT/index.html" || { echo "ERROR: could not switch the copy to demo mode"; exit 1; }
  echo "OK: DEMO copied to $ROOT/index.html (stops after 3 nights)"
else
  echo "OK: full game copied to $ROOT/index.html"
fi

# Write the site only when it is new or changed, so certbot's HTTPS additions survive later runs.
if [ ! -f "$CONF" ] || ! grep -q "server_name $SERVER_NAME;" "$CONF" || ! grep -q "listen $LISTEN;" "$CONF"; then
  if [ -n "${PORT:-}" ] && ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$PORT\$"; then
    echo "ERROR: port $PORT is already used by another program. Pick another one, e.g. --port $((PORT + 1))"; exit 1
  fi
  V6=""; [ -f /proc/net/if_inet6 ] && V6="listen [::]:$LISTEN;"
  cat > "$CONF" <<EOF
# Burrowlight browser version (written by deploy/web.sh)
server {
    listen $LISTEN;
    $V6
    server_name $SERVER_NAME;
    root $ROOT;
    index index.html;
    gzip on;
    location / {
        try_files \$uri \$uri/ =404;
        add_header Cache-Control "no-cache";
    }
}
EOF
  [ -n "$LINK" ] && ln -sf "$CONF" "$LINK"
  echo "OK: nginx site written: $CONF"
fi

nginx -t
systemctl reload nginx 2>/dev/null || nginx -s reload 2>/dev/null || service nginx reload

# 3) Port mode: open the firewall. Domain mode: HTTPS.
if [ -n "${PORT:-}" ]; then
  if command -v ufw >/dev/null && ufw status 2>/dev/null | grep -q "Status: active"; then
    ufw allow "$PORT/tcp" >/dev/null && echo "OK: firewall (ufw) opened port $PORT"
  fi
  IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
  echo "Play: http://${IP:-<server-ip>}:$PORT/"
  echo "If it does not open, also allow TCP port $PORT in your VPS provider's firewall panel."
elif command -v certbot >/dev/null; then
  if ! grep -q "listen 443" "$CONF"; then
    certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --redirect --register-unsafely-without-email \
      && echo "OK: HTTPS enabled" \
      || echo "WARNING: HTTPS failed. Check that the DNS A record of $DOMAIN points to this server, then run this script again."
  fi
  echo "Play: https://$DOMAIN/"
else
  echo "Play: http://$DOMAIN/   (for HTTPS: apt install certbot python3-certbot-nginx, then run this script again)"
fi
