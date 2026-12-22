#!/usr/bin/env bash

set -euo pipefail
src=$(cd "$(dirname "$0")/.." && pwd)
lab=/opt/rag-lab
python=$lab/venv/bin/python
for service in werkblick-indexer werkblick-retrieval; do
    if systemctl is-active --quiet "$service"; then systemctl stop "$service"; fi
done
install -m 0644 "$src"/rag/{check_baseline,documents,index_worker,retrieval,bridge,pipe,provision}.py "$lab/rag/"
install -m 0644 "$src"/rag/werkblick-*.service /etc/systemd/system/
install -d -o werkblick -g werkblick -m 0700 "$lab/bridge"
if [[ ! -s "$lab/bridge/key" ]]; then
    runuser -u werkblick -- bash -c 'umask 077; python3 -c "import secrets; print(secrets.token_hex(32))" > /opt/rag-lab/bridge/key'
fi
if [[ ! -e /etc/werkblick/rag.env ]]; then
    echo CONTEXT_CHARS=1800 > /etc/werkblick/rag.env
fi
systemctl daemon-reload

(cd "$lab/rag" && runuser -u werkblick -- "$python" index_worker.py sync)
systemctl enable --now werkblick-indexer werkblick-retrieval
for _ in {1..30}; do
    [[ -S "$lab/bridge/support.sock" ]] && break
    sleep 1
done
systemctl is-active --quiet werkblick-indexer
systemctl is-active --quiet werkblick-retrieval
set -a
. /etc/werkblick/admin.env
set +a
if [[ $# -gt 0 ]]; then
    "$python" "$lab/rag/provision.py" < "$1"
else
    "$python" "$lab/rag/provision.py" <<< '{}'
fi
curl -fsS http://127.0.0.1:8077/health
