#!/usr/bin/env bash

set -euo pipefail

LAB_DIR="${LAB_DIR:-/opt/rag-lab}"
OFFLINE="$LAB_DIR/offline"
COMPOSE_DIR="$LAB_DIR/compose"

IMAGES=(
    "ghcr.io/open-webui/open-webui:0.8.12-slim"
    "chromadb/chroma:1.5.2"
)
MODELS=("qwen2.5:0.5b" "all-minilm:22m")

[ "$(id -u)" = 0 ] || { echo "error: run with sudo"; exit 1; }
command -v docker >/dev/null || { echo "error: docker not found"; exit 1; }

echo "setp 1: loading images"
for img in "${IMAGES[@]}"; do
    if docker image inspect "$img" >/dev/null 2>&1; then
        echo "  $img present"; continue
    fi
    f="$OFFLINE/images/$(echo "$img" | tr '/:' '__').tar.zst"
    [ -f "$f" ] || { echo "error: $img not found, run 01 again"; exit 1; }
    echo "  loading $f"
    zstd -dc "$f" | docker load
done

echo "step 2: checking ollama"
systemctl is-active --quiet ollama || systemctl start ollama
for _ in $(seq 1 30); do
    curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 && break
    sleep 1
done
for m in "${MODELS[@]}"; do
    ollama list | awk 'NR>1 {print $1}' | grep -qx "$m" \
        || { echo "error: model $m not found, run again 01"; exit 1; }
    echo "  $m present"
done

echo "step 3: making compose file"
mkdir -p "$COMPOSE_DIR" "$LAB_DIR/bridge"
install -d -m 0700 /etc/werkblick
admin=/etc/werkblick/admin.env
if [[ ! -e "$admin" ]]; then
    (umask 077
     echo WEBUI_ADMIN_EMAIL=admin@werkblick.example > "$admin"
     python3 -c 'import secrets; print("WEBUI_ADMIN_PASSWORD=" + secrets.token_hex(32))' >> "$admin")
fi
chmod 0600 "$admin"
cat > "$COMPOSE_DIR/docker-compose.yml" <<'EOF'

name: rag-lab

services:
  chroma:
    image: chromadb/chroma:1.5.2
    pull_policy: never
    restart: unless-stopped
    ports:
      - "127.0.0.1:8000:8000"
    environment:
      ANONYMIZED_TELEMETRY: "False"
    volumes:
      - chroma-data:/data
    mem_limit: 512m
    cpus: 0.5

  open-webui:
    image: ghcr.io/open-webui/open-webui:0.8.12-slim
    pull_policy: never
    restart: unless-stopped
    depends_on: [chroma]

    network_mode: host
    env_file: [/etc/werkblick/admin.env]
    environment:
      PORT: "8080"
      WEBUI_AUTH: "true"
      ENABLE_SIGNUP: "false"
      UVICORN_WORKERS: "1"

