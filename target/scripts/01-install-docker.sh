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

