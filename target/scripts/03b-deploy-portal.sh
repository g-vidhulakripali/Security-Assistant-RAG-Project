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
