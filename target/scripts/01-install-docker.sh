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

echo "step 1:base packages"
sed -i 's/^deb cdrom:/# deb cdrom:/' /etc/apt/sources.list 2>/dev/null || true
if ! grep -rqs 'deb.debian.org' /etc/apt/sources.list /etc/apt/sources.list.d/; then
    cat > /etc/apt/sources.list.d/debian.sources <<'EOF'
Types: deb
URIs: http://deb.debian.org/debian
Suites: trixie trixie-updates
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg

Types: deb
URIs: http://security.debian.org/debian-security
Suites: trixie-security
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
EOF
fi
apt-get update
apt-get install -y --no-install-recommends ca-certificates curl gnupg zstd python3 python3-venv qemu-guest-agent
systemctl enable qemu-guest-agent

echo "step 2: installing docker"
install -m 0755 -d /etc/apt/keyrings
if [ ! -s /etc/apt/keyrings/docker.asc ]; then
    curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
fi
cat > /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/debian
Suites: $(. /etc/os-release && echo "$VERSION_CODENAME")
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
EOF
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin

if [ ! -f /etc/docker/daemon.json ]; then
    echo '{ "log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "2" } }' \
        > /etc/docker/daemon.json
fi
systemctl enable --now docker
systemctl restart docker
docker version --format '  docker {{.Server.Version}}'
docker compose version

echo "step 3: installing ollama"
if command -v ollama >/dev/null && ollama --version 2>/dev/null | grep -q "${OLLAMA_VERSION#v}"; then
    echo "  already installed"
else
    tmp=$(mktemp -d)
    curl -fL --retry 3 -o "$tmp/ollama.tar.zst" \
        "https://github.com/ollama/ollama/releases/download/$OLLAMA_VERSION/ollama-linux-amd64.tar.zst"
    echo "$OLLAMA_SHA256  $tmp/ollama.tar.zst" | sha256sum -c --status - \
        || { echo "error: ollama file is wrong"; exit 1; }
    rm -rf /usr/local/lib/ollama
    tar --zstd -xf "$tmp/ollama.tar.zst" -C /usr/local
    rm -rf "$tmp"
fi

find /usr/local/lib/ollama -mindepth 1 -maxdepth 1 -type d \
    \( -iname '*cuda*' -o -iname '*rocm*' -o -iname '*vulkan*' -o -iname '*mlx*' \) \
    -print -exec rm -rf {} +
du -sh /usr/local/lib/ollama /usr/local/bin/ollama

id ollama >/dev/null 2>&1 || useradd -r -s /usr/sbin/nologin -U -m -d /var/lib/ollama ollama
mkdir -p "$OLLAMA_MODELS_DIR"
chown -R ollama:ollama /var/lib/ollama

cat > /etc/systemd/system/ollama.service <<EOF
[Unit]
Description=Ollama (CPU only, offline)
After=network.target

[Service]
User=ollama
Group=ollama
ExecStart=/usr/local/bin/ollama serve
Environment=OLLAMA_HOST=127.0.0.1:11434
Environment=OLLAMA_MODELS=$OLLAMA_MODELS_DIR
Environment=OLLAMA_NUM_PARALLEL=1
Environment=OLLAMA_MAX_LOADED_MODELS=2
Environment=OLLAMA_KEEP_ALIVE=10m
Environment=OLLAMA_CONTEXT_LENGTH=2048
MemoryMax=1200M
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable ollama
systemctl restart ollama
for _ in $(seq 1 30); do
    curl -fsS http://127.0.0.1:11434/api/version >/dev/null 2>&1 && break
    sleep 1
done
curl -fsS http://127.0.0.1:11434/api/version || { echo "error: ollama not running"; exit 1; }
echo

echo "step 4: downloading models"
for m in "${MODELS[@]}"; do
    echo "  pulling $m"
    ollama pull "$m"
done

for m in "${MODELS[@]}"; do
    name=${m%%:*} tag=${m#*:}
    manifest="$OLLAMA_MODELS_DIR/manifests/registry.ollama.ai/library/$name/$tag"
    [ -f "$manifest" ] || { echo "error:model $m not found"; exit 1; }
    python3 - "$manifest" "$OLLAMA_MODELS_DIR/blobs" "$m" <<'PY'
import json, os, sys
manifest, blobs, model = sys.argv[1:]
d = json.load(open(manifest))
total = 0
for layer in [d["config"]] + d["layers"]:
    path = os.path.join(blobs, layer["digest"].replace(":", "-"))
    if not os.path.isfile(path):
        sys.exit(f"ERROR: {model}: missing blob {path}")
    total += os.path.getsize(path)
print(f"  {model}: all blobs on disk, {total / 1e6:.0f} MB")
PY
done
ollama list
echo "testing models"
ollama run qwen2.5:0.5b "Reply with the single word OK." </dev/null
curl -fsS http://127.0.0.1:11434/api/embed \
    -d '{"model":"all-minilm:22m","input":"smoke test"}' \
    | python3 -c 'import sys,json; print("  embedding dims:", len(json.load(sys.stdin)["embeddings"][0]))'

echo "step 5 :container images"
for img in "${IMAGES[@]}"; do
    echo "  pulling $img"
    docker pull "$img"
done
if [ "$SAVE_IMAGE_TARS" = 1 ]; then
    for img in "${IMAGES[@]}"; do
        f="$OFFLINE/images/$(echo "$img" | tr '/:' '__').tar.zst"
        id=$(docker image inspect --format '{{.Id}}' "$img")
        if [ -f "$f" ] && [ "$(cat "$f.id" 2>/dev/null)" = "$id" ]; then
            echo "  $f up to date"; continue
        fi
        echo "  saving $img -> $f"
        docker save "$img" | zstd -q -T0 -o "$f.part" -f
        mv "$f.part" "$f"
        echo "$id" > "$f.id"
    done
else
    echo "images not saved as files"
fi

echo "step 6:Python packages"
[ -x "$VENV/bin/python" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" download --only-binary=:all: --dest "$OFFLINE/wheels" "${PY_REQS[@]}"

"$VENV/bin/pip" install --no-index --find-links "$OFFLINE/wheels" "${PY_REQS[@]}"
"$VENV/bin/python" -c 'import chromadb; print("  chromadb client", chromadb.__version__)'

echo "step 7: saving list of downloads"
{
    echo "# Offline bundle manifest - generated $(date -u +%FT%TZ)"
    echo "## ollama"
    ollama --version
    echo "## models (name, id, size)"
    ollama list
    echo "## images (ref, id, repo digest)"
    for img in "${IMAGES[@]}"; do
        docker image inspect --format "$img {{.Id}} {{index .RepoDigests 0}}" "$img"
    done
    echo "## image tars"
    ls -l "$OFFLINE"/images/*.tar.zst 2>/dev/null || echo "(none, SAVE_IMAGE_TARS=0)"
    echo "## wheels (sha256)"
    ( cd "$OFFLINE/wheels" && sha256sum ./*.whl )
} > "$OFFLINE/MANIFEST.txt"
echo "  wrote $OFFLINE/MANIFEST.txt"

echo
docker system df
du -sh "$OLLAMA_MODELS_DIR" "$OFFLINE" "$VENV"
echo "Build done, next run 02-deploy-openwebui.sh"
