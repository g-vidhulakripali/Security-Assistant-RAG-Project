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

