#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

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
