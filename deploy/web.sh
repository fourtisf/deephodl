#!/usr/bin/env bash
# Publishes the browser version of DEEPHOLD (game/index.html) on this server.
# Run as root from the repo folder. Re-run it after every `git pull` to update the site.
#
#   bash deploy/web.sh play.example.com          # own (sub)domain: nginx site + HTTPS via certbot
#   bash deploy/web.sh --folder /var/www/site/deephold   # copy into a folder an existing site already serves
#
# Domain mode needs a DNS "A" record for the domain pointing at this server's IP first.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GAME="$REPO/game/index.html"
[ -f "$GAME" ] || { echo "ERROR: $GAME not found"; exit 1; }
[ "$(id -u)" -eq 0 ] || { echo "ERROR: run as root (sudo bash deploy/web.sh ...)"; exit 1; }

publish() { # $1 = target folder
  mkdir -p "$1"
  install -m 644 "$GAME" "$1/index.html"
  echo "OK: game copied to $1/index.html"
}

if [ "${1:-}" = "--folder" ]; then
  [ -n "${2:-}" ] || { echo "Usage: bash deploy/web.sh --folder /var/www/<site>/deephold"; exit 1; }
  publish "$2"
  echo "Open it at the address of that site + /$(basename "$2")/"
  exit 0
fi

DOMAIN="${1:-}"
if [ -z "$DOMAIN" ] || ! [[ "$DOMAIN" =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]]; then
  sed -n '2,8p' "$0"; exit 1
fi

ROOT=/var/www/deephold
publish "$ROOT"

command -v nginx >/dev/null || { echo "nginx is not installed. Files are in $ROOT; point your web server at that folder."; exit 1; }
if [ -d /etc/nginx/sites-available ]; then CONF=/etc/nginx/sites-available/deephold; LINK=/etc/nginx/sites-enabled/deephold
else CONF=/etc/nginx/conf.d/deephold.conf; LINK=""; fi

# Only write the config the first time, so certbot's HTTPS additions are kept on later runs.
if [ ! -f "$CONF" ] || ! grep -q "server_name $DOMAIN;" "$CONF"; then
  V6=""; [ -f /proc/net/if_inet6 ] && V6="listen [::]:80;"
  cat > "$CONF" <<EOF
# DEEPHOLD browser version (written by deploy/web.sh)
server {
    listen 80;
    $V6
    server_name $DOMAIN;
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

if command -v certbot >/dev/null; then
  if ! grep -q "listen 443" "$CONF"; then
    certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --redirect --register-unsafely-without-email \
      && echo "OK: HTTPS enabled" \
      || echo "WARNING: HTTPS failed. Check that the DNS A record of $DOMAIN points to this server, then run this script again."
  fi
  echo "Play: https://$DOMAIN/"
else
  echo "Play: http://$DOMAIN/   (install certbot for HTTPS: apt install certbot python3-certbot-nginx, then run this script again)"
fi
