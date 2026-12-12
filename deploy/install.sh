#!/usr/bin/env bash
# Malfa HR — one-time install on a fresh Ubuntu 22.04 / 24.04 server.
#   sudo bash deploy/install.sh hr.your-domain.com
# Re-running it updates the code and keeps the data.
set -euo pipefail

DOMAIN="${1:-}"
if [[ -z "$DOMAIN" ]]; then
  echo "اكتب الدومين بعد الأمر، مثال:  sudo bash deploy/install.sh hr.malfa.sa"
  exit 1
fi
if [[ $EUID -ne 0 ]]; then
  echo "شغّل الأمر بـ sudo"
  exit 1
fi

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP=/opt/malfa-hr
DATA=/var/lib/malfa-hr
ADMS_PORT=8081

echo "==> تثبيت المتطلبات"
apt-get update -y
apt-get install -y python3 curl gpg debian-keyring debian-archive-keyring apt-transport-https ufw

if ! command -v caddy >/dev/null 2>&1; then
  echo "==> تثبيت Caddy (شهادة HTTPS تلقائية)"
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor --yes -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y
  apt-get install -y caddy
fi

echo "==> نسخ النظام"
id malfa >/dev/null 2>&1 || useradd --system --home "$DATA" --shell /usr/sbin/nologin malfa
mkdir -p "$APP" "$DATA"
rm -rf "$APP/malfa_hr" "$APP/static"
cp -r "$SRC/run.py" "$SRC/malfa_hr" "$SRC/static" "$SRC/bridge" "$APP/"
chown -R root:root "$APP"
chown -R malfa:malfa "$DATA"
chmod 750 "$DATA"

echo "==> خدمة النظام"
cp "$SRC/deploy/malfa-hr.service" /etc/systemd/system/malfa-hr.service
systemctl daemon-reload
systemctl enable malfa-hr >/dev/null
systemctl restart malfa-hr

echo "==> إعداد الدومين و HTTPS"
mkdir -p /etc/caddy/sites
cat > /etc/caddy/sites/malfa-hr.caddy <<EOF
$DOMAIN {
    encode gzip
    request_body {
        max_size 16MB
    }
    header Strict-Transport-Security "max-age=31536000"
    reverse_proxy 127.0.0.1:8000
}
EOF
if ! grep -q "import /etc/caddy/sites/\*" /etc/caddy/Caddyfile 2>/dev/null; then
  if grep -q "file_server" /etc/caddy/Caddyfile 2>/dev/null && grep -q "^:80" /etc/caddy/Caddyfile; then
    # the stock welcome-page config: replace it
    echo "import /etc/caddy/sites/*" > /etc/caddy/Caddyfile
  else
    echo "import /etc/caddy/sites/*" >> /etc/caddy/Caddyfile
  fi
fi
caddy validate --config /etc/caddy/Caddyfile >/dev/null
systemctl reload caddy || systemctl restart caddy

echo "==> الجدار الناري"
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw allow ${ADMS_PORT}/tcp >/dev/null
yes | ufw enable >/dev/null || true

sleep 3
echo
echo "============================================================"
echo " تم التثبيت"
echo " الداشبورد:        https://$DOMAIN/admin"
echo " موقع الموظفين:    https://$DOMAIN"
echo " جهاز البصمة:      Server Address = $DOMAIN   Port = $ADMS_PORT"
if [[ -f "$DATA/FIRST_LOGIN.txt" ]]; then
  echo
  echo " بيانات أول دخول (احفظها ثم احذف الملف $DATA/FIRST_LOGIN.txt):"
  cat "$DATA/FIRST_LOGIN.txt"
fi
echo "============================================================"
