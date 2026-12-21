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

      OFFLINE_MODE: "true"
      HF_HUB_OFFLINE: "1"
      ENABLE_VERSION_UPDATE_CHECK: "false"
      ANONYMIZED_TELEMETRY: "false"
      DO_NOT_TRACK: "true"
      SCARF_NO_ANALYTICS: "true"
      RAG_EMBEDDING_MODEL_AUTO_UPDATE: "false"
      RAG_RERANKING_MODEL_AUTO_UPDATE: "false"
      WHISPER_MODEL_AUTO_UPDATE: "false"
    
      ENABLE_OLLAMA_API: "true"
      OLLAMA_BASE_URL: "http://127.0.0.1:11434"
      ENABLE_OPENAI_API: "false"
      ENABLE_DIRECT_CONNECTIONS: "false"
      ENABLE_WEB_SEARCH: "false"
      ENABLE_IMAGE_GENERATION: "false"
      ENABLE_COMMUNITY_SHARING: "false"
      ENABLE_EVALUATION_ARENA_MODELS: "false"
      DEFAULT_MODELS: "werkblick_support"
      TASK_MODEL: "qwen2.5:0.5b"
    
      ENABLE_TITLE_GENERATION: "false"
      ENABLE_TAGS_GENERATION: "false"
      ENABLE_FOLLOW_UP_GENERATION: "false"
      ENABLE_AUTOCOMPLETE_GENERATION: "false"
    
      VECTOR_DB: "chroma"   
      CHROMA_HTTP_HOST: "127.0.0.1"
      CHROMA_HTTP_PORT: "8000"
      RAG_EMBEDDING_ENGINE: "ollama"
      RAG_EMBEDDING_MODEL: "all-minilm:22m"
      RAG_OLLAMA_BASE_URL: "http://127.0.0.1:11434"
      RAG_RERANKING_MODEL: ""
    volumes:
      - /opt/rag-lab/bridge:/run/werkblick:ro
      - open-webui-data:/app/backend/data  
    mem_limit: 1536m
    cpus: 1.0

volumes:
  chroma-data:
  open-webui-data:
EOF
echo "  wrote $COMPOSE_DIR/docker-compose.yml"

echo "step 4: starting containers"
docker compose -f "$COMPOSE_DIR/docker-compose.yml" up -d --pull never

echo "==> [5/5] waiting for services (slow on 1 vCPU)"
wait_for() {   
    for _ in $(seq 1 "$3"); do
        curl -fsS "$2" >/dev/null 2>&1 && { echo "  $1 up"; return 0; }
        sleep 1
    done
    echo "ERROR: $1 not answering at $2"
    docker compose -f "$COMPOSE_DIR/docker-compose.yml" logs --tail 40
    exit 1
}
wait_for chroma     http://127.0.0.1:8000/api/v2/heartbeat 120
wait_for open-webui http://127.0.0.1:8080/health           600

echo
docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}'
free -m
echo "Ready: Open WebUI on http://<vm-ip>:8080 - next: sudo $LAB_DIR/venv/bin/python 03-seed-tickets.py"
