#!/usr/bin/env bash

set -euo pipefail
cd "$(dirname "$0")/../.."
umask 077
export G07_OUTPUT="${G07_OUTPUT:-$HOME/.local/state/g07}"
export G07_INSTANCE="${G07_INSTANCE:-G07-001}"
case "${1:-}" in
  preflight)
    python3 -m evaluation preflight
    python3 -m venv "$G07_OUTPUT/venv"
    "$G07_OUTPUT/venv/bin/python" -m pip install --no-index --find-links target/offline/portal -r target/portal/requirements.txt
    ;;
  provision)
    v=(virsh -c qemu:///system)
    if ! "${v[@]}" pool-info suaseclab >/dev/null 2>&1; then
        "${v[@]}" pool-define-as suaseclab dir --target /var/lib/libvirt/images/suaseclab
        "${v[@]}" pool-build suaseclab
        "${v[@]}" pool-autostart suaseclab
    fi
    if ! "${v[@]}" pool-list --name | grep -Fxq suaseclab; then
        "${v[@]}" pool-start suaseclab
    fi
    python3 -m evaluation create
    python3 -m evaluation baseline --fresh-build
    ;;
  *) echo "Use preflight or provision" >&2; exit 2 ;;
esac
