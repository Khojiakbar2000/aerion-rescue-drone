#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
repo_dir="$PWD"
if [ "$(id -u)" -ne 0 ]; then echo 'Run as root on the VPS.' >&2; exit 1; fi
for command in node npm pm2 nginx curl; do command -v "$command" >/dev/null; done
test -x aerion/api/.venv/bin/python
test -f models/yolo/yolo26n.pt
if [ ! -e /etc/nginx/sites-enabled/aerion-8088 ] && ss -ltnH 'sport = :8088' | grep -q .; then
    echo 'Port 8088 is occupied. No services changed.' >&2; exit 1
fi
cd aerion/web
npm ci
NEXT_PUBLIC_API_URL=/backend AERION_API_URL=http://127.0.0.1:8001 npm run build
cd "$repo_dir"
cp aerion/deploy/nginx.conf /etc/nginx/sites-available/aerion-8088
ln -sfn /etc/nginx/sites-available/aerion-8088 /etc/nginx/sites-enabled/aerion-8088
nginx -t
pm2 delete aerion-web 2>/dev/null || true
pm2 delete aerion-api 2>/dev/null || true
pm2 start aerion/deploy/ecosystem.config.cjs
systemctl reload nginx
ready=0
for attempt in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:8088/backend/api/health && curl -fsS -o /dev/null http://127.0.0.1:8088/; then ready=1; break; fi
    sleep 1
done
if [ "$ready" -ne 1 ]; then pm2 logs --nostream --lines 15 aerion-web; exit 1; fi
pm2 save
if command -v ufw >/dev/null; then ufw allow 8088/tcp; fi
printf '\nAERION ready on port 8088. Allow TCP 8088 in the provider firewall if enabled.\n'
