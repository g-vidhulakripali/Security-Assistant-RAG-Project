#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if (( $# )); then
    if [[ $# != 1 || ! $1 =~ ^(room-build|room|lab)$ ]]; then
        echo "Usage: bash build-all.sh [room-build|room|lab]" >&2
        exit 2
    fi
    g07=workadventure/maps/g07
    if [[ "$1" == room-build ]]; then
        exec bash "$g07/local.sh" build
    fi

    command -v curl >/dev/null || { echo "Install curl first." >&2; exit 1; }
    if [[ "$1" == lab ]]; then
        for image in target/output/target.qcow2 attacker/output/kali.qcow2; do
            [[ -s "$image" ]] || { echo "Missing $image. Build the VMs first." >&2; exit 1; }
        done
        virsh -c qemu:///system uri >/dev/null
        for domain in suas-test-kali suas-test-target; do
            if virsh -c qemu:///system dominfo "$domain" >/dev/null 2>&1; then
                echo "$domain already exists. Stop the previous session first." >&2
                exit 1
            fi
        done
        python3 -c 'import websockify.websocketproxy'
        bash network/setup-network.sh
    fi

    bash "$g07/local.sh" run
    trap 'bash "$g07/local.sh" down' EXIT
    bash "$g07/local.sh" serve &
    server=$!
    play=http://play.workadventure.localhost
    maps=http://maps.workadventure.localhost/g07
    url="$play/_/global/maps.workadventure.localhost/g07/map.tmj"

    fetch() {
        curl -q --noproxy '*' --resolve '*:80:127.0.0.1' -fs --max-time 4 "$1"
    }

    ready() {
        [[ $(fetch "$play/ping-backs") == pong ]] &&
            fetch "$url" >/dev/null &&
            fetch "$maps/map.tmj" >/dev/null &&
            fetch "$maps/script.js" >/dev/null &&
            fetch "$maps/g07.png" >/dev/null
    }

    deadline=$((SECONDS + 240))
    until ready; do
        if ! kill -0 "$server" 2>/dev/null || (( SECONDS >= deadline )); then
            echo "WorkAdventure failed to start. Check the Compose logs." >&2
            exit 1
        fi
        sleep 2
    done

    echo "Open $url"
    echo "Press Ctrl+C to stop the session."
    if [[ "$1" == lab ]]; then
        G07_DESKTOP=1 KEEP=0 bash network/test-connectivity.sh
    else
        wait "$server"
    fi
    exit 0
fi

export PACKER_PLUGIN_PATH="$PWD/offline/packer-plugins"
export PACKER_CHECKPOINT_DISABLE=1


for cmd in packer virsh qemu-system-x86_64 qemu-img; do
    command -v "$cmd" >/dev/null || { echo "error: $cmd not found run setup-host.sh first"; exit 1; }
done
[ -w /dev/kvm ] || { echo "error: cannot use /dev/kvm, check kvm group"; exit 1; }
virsh -c qemu:///system uri >/dev/null 2>&1 \
    || { echo "error: cannot reach libvirt, add your user to libvirt group and log in aagain"; exit 1; }
for f in target/offline/iso/debian-13.8.0-amd64-netinst.iso \
         attacker/offline/iso/kali-linux-2026.3-installer-amd64.iso; do
    [ -f "$f" ] || { echo "error: $f missing, run fetch-offline.sh first"; exit 1; }
done
[ -d "$PACKER_PLUGIN_PATH/github.com/hashicorp/qemu" ] \
    || { echo "error: Packer  plugin missing, run fetch-offline.sh first"; exit 1; }


[ -f lab.env ] || { echo "error: lab.env missing, copy lab.env.example to lab.env and set passwords"; exit 1; }
set -a; . ./lab.env; set +a
for v in KALI_USER KALI_PASSWORD TARGET_USER TARGET_PASSWORD; do
    [ -n "${!v:-}" ] && [ "${!v}" != "change-me" ] \
        || { echo "error: set $v in lab.env(still empty or change-me)"; exit 1; }
done

echo "step 1: making the  netwprk"
bash network/setup-network.sh
echo "step 2: building vm"
PKR_VAR_username="$TARGET_USER" PKR_VAR_password="$TARGET_PASSWORD" \
    packer build -force target/rag.pkr.hcl

echo "step 3: building kali vm"
PKR_VAR_username="$KALI_USER" PKR_VAR_password="$KALI_PASSWORD" \
    packer build -force attacker/kali.pkr.hcl

echo "step 4: testing network"
ls -lh target/output/target.qcow2 attacker/output/kali.qcow2
bash network/test-connectivity.sh
