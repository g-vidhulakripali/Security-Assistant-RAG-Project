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

