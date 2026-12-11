#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VIRSH="virsh -c qemu:///system"
NET="suaseclab-isolated"
SUBNET_PREFIX="10.10.10."
POOL="suaseclab"
POOL_DIR="/var/lib/libvirt/images/suaseclab"
TIMEOUT=300   
LEASE_SECONDS=3600   

TARGET_IMG="$ROOT/target/output/target.qcow2"
KALI_IMG="$ROOT/attacker/output/kali.qcow2"
DOM_T="suas-test-target"
DOM_K="suas-test-kali"

MAC_T="52:54:00:5a:00:10"
MAC_K="52:54:00:5a:00:20"

log()  { echo "[test] $*"; }
fail() { echo; echo "RESULT: FAIL - $*"; exit 1; }

for cmd in virsh qemu-img python3; do
    command -v "$cmd" >/dev/null || fail "'$cmd' not found"
done
$VIRSH uri >/dev/null 2>&1 || fail "cannot reach qemu:///system (is your user in the 'libvirt' group?)"
[ -f "$TARGET_IMG" ] || fail "missing $TARGET_IMG - build the target first"
[ -f "$KALI_IMG" ]   || fail "missing $KALI_IMG - build Kali first"
[ "$($VIRSH net-info "$NET" 2>/dev/null | awk '/^Active:/ {print $2}')" = "yes" ] \
    || fail "network $NET not running - run network/setup-network.sh"

