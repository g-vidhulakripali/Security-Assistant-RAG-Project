#!/usr/bin/env bash

set -euo pipefail

LAB_DIR="${LAB_DIR:-/opt/rag-lab}"
OFFLINE="$LAB_DIR/offline"
VENV="$LAB_DIR/venv"
SAVE_IMAGE_TARS="${SAVE_IMAGE_TARS:-0}"

OLLAMA_VERSION="v0.40.22"
OLLAMA_SHA256="6145ff43ff5238ad5ff4ddec271f45ab87e6f068dd6be8c288b95417e78c4bc2"
OLLAMA_MODELS_DIR="/var/lib/ollama/models"

IMAGES=(
    "ghcr.io/open-webui/open-webui:0.8.12-slim"
    "chromadb/chroma:1.5.2"
)
MODELS=("qwen2.5:0.5b" "all-minilm:22m")
PY_REQS=("chromadb-client==1.5.2")

[ "$(id -u)" = 0 ] || { echo "error: run with sudo"; exit 1; }
mkdir -p "$OFFLINE/wheels" "$OFFLINE/images"
export DEBIAN_FRONTEND=noninteractive
