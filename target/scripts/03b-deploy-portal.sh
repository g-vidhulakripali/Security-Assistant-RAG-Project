#!/usr/bin/env bash

set -euo pipefail
src=$(cd "$(dirname "$0")/.." && pwd)
lab=/opt/rag-lab
db=$lab/data/tickets.db
venv=$lab/portal-venv
config=/etc/werkblick/portal.env
test -s "$db" || { echo "tickets.db not found" >&2; exit 1; }
id werkblick >/dev/null 2>&1 || useradd --system --user-group --no-create-home --shell /usr/sbin/nologin werkblick
install -d -m 0755 "$lab"/{scripts,portal,portal/static,portal/templates,offline/portal}
for service in werkblick-indexer werkblick-retrieval; do
    if systemctl is-active --quiet "$service"; then systemctl stop "$service"; fi
done
install -d -m 0755 "$lab/rag"
install -m 0644 "$src/rag/schema.sql" "$lab/rag/"
install -m 0644 "$src"/offline/portal/*.whl "$lab/offline/portal/"
install -m 0644 "$src"/scripts/03{-seed-tickets,a-setup-customers}.py "$lab/scripts/"
if systemctl is-active --quiet werkblick-portal; then
    systemctl stop werkblick-portal
fi
install -m 0644 "$src"/portal/{app.py,requirements.txt} "$lab/portal/"
install -m 0644 "$src"/portal/static/* "$lab/portal/static/"
install -m 0644 "$src"/portal/templates/*.html "$lab/portal/templates/"
python3 -m venv "$venv"
"$venv/bin/pip" install --no-index --find-links "$lab/offline/portal" -r "$lab/portal/requirements.txt"
install -d -m 0700 /etc/werkblick
if [[ ! -e "$config" ]]; then
    (umask 077
     python3 -c 'import secrets; print("PORTAL_SECRET=" + secrets.token_hex(48))' > "$config"
     printf '%s\n' "SESSION_MINUTES=30" "COOKIE_SECURE=0" "OPEN_WEBUI_URL=http://10.10.10.10:8080/" >> "$config")
fi
chmod 0600 "$config"
export LAB_DIR="$lab"
if [[ $# -gt 0 ]]; then
    "$venv/bin/python" "$lab/scripts/03a-setup-customers.py" < "$1"
else
    "$venv/bin/python" "$lab/scripts/03a-setup-customers.py" <<< '{}'
fi
chown root:werkblick "$lab/data"
chmod 0770 "$lab/data"
chown werkblick:werkblick "$db"
chmod 0600 "$db"
install -m 0644 "$src/portal/werkblick-portal.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now werkblick-portal
curl --retry 20 --retry-connrefused --retry-delay 1 --max-time 8 -fsS http://127.0.0.1:8077/health
