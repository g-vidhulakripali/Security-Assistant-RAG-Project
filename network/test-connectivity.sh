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

if ! $VIRSH pool-info "$POOL" >/dev/null 2>&1; then
    log "creating storage pool $POOL at $POOL_DIR"
    $VIRSH pool-define-as "$POOL" dir --target "$POOL_DIR" >/dev/null
    $VIRSH pool-build "$POOL" >/dev/null
    $VIRSH pool-autostart "$POOL" >/dev/null
fi

[ "$($VIRSH pool-info "$POOL" | awk '/^State:/ {print $2}')" = "running" ] || $VIRSH pool-start "$POOL" >/dev/null

teardown() {
    $VIRSH destroy "$DOM_T" >/dev/null 2>&1 || true
    $VIRSH destroy "$DOM_K" >/dev/null 2>&1 || true
    $VIRSH vol-delete --pool "$POOL" target-run.qcow2 >/dev/null 2>&1 || true
    $VIRSH vol-delete --pool "$POOL" kali-run.qcow2   >/dev/null 2>&1 || true
}
on_exit() {
    local rc=$?
    if [ "${KEEP:-0}" = "1" ]; then
        log "KEEP=1: VMs left running. Console: virsh -c qemu:///system console $DOM_K"
        log "Stop them with: virsh -c qemu:///system destroy $DOM_K; virsh -c qemu:///system destroy $DOM_T"
    else
        log "tearing down test VMs"
        teardown
    fi
    exit "$rc"
}
teardown
trap on_exit EXIT

upload_base() {
    local path
    if path=$($VIRSH vol-path --pool "$POOL" "$1" 2>/dev/null) && [ "$path" -nt "$2" ]; then
        log "$1 already up to date in pool"
        return
    fi
    log "copying $2 into pool as $1 (once per new build)"
    $VIRSH vol-delete --pool "$POOL" "$1" >/dev/null 2>&1 || true
    $VIRSH vol-create-as "$POOL" "$1" "$(stat -c %s "$2")" --format qcow2 >/dev/null
    $VIRSH vol-upload --pool "$POOL" "$1" "$2"
}

make_overlay() {
    local size
    size=$(qemu-img info --output=json "$3" | python3 -c 'import json,sys; print(json.load(sys.stdin)["virtual-size"])')
    $VIRSH vol-create-as "$POOL" "$1" "$size" --format qcow2 \
        --backing-vol "$2" --backing-vol-format qcow2 >/dev/null
}

upload_base target-base.qcow2 "$TARGET_IMG"
upload_base kali-base.qcow2   "$KALI_IMG"
$VIRSH pool-refresh "$POOL" >/dev/null
make_overlay target-run.qcow2 target-base.qcow2 "$TARGET_IMG"
make_overlay kali-run.qcow2   kali-base.qcow2   "$KALI_IMG"
