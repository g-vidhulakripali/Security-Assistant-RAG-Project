#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VIRSH="virsh -c qemu:///system"
NET="suaseclab-isolated"
SUBNET_PREFIX="10.10.10."
POOL="suaseclab"
POOL_DIR="/var/lib/libvirt/images/suaseclab"
TIMEOUT="${TIMEOUT:-600}" 
LEASE_SECONDS=3600  

TARGET_IMG="${TARGET_IMG:-$ROOT/target/output/target.qcow2}"
KALI_IMG="${KALI_IMG:-$ROOT/virtual-machines/build-kali/kali_base.qcow2}"
DOM_T="suas-test-target"
DOM_K="suas-test-kali"

MAC_T="52:54:00:5a:00:10"
MAC_K="52:54:00:5a:00:20"

log()  { echo "[test] $*"; }
fail() { echo; echo "RESULT: FAIL - $*"; exit 1; }

teardown() {
    local domain volume
    for domain in "$DOM_K" "$DOM_T"; do
        if $VIRSH dominfo "$domain" >/dev/null 2>&1; then
            $VIRSH destroy "$domain" >/dev/null
        fi
    done
    for volume in kali-run.qcow2 target-run.qcow2; do
        if $VIRSH vol-info --pool "$POOL" "$volume" >/dev/null 2>&1; then
            $VIRSH vol-delete --pool "$POOL" "$volume" >/dev/null
        fi
    done
}
if [[ ${1:-} == stop ]]; then
    log "stopping test VMs and removing temporary overlays"
    $VIRSH uri >/dev/null
    teardown
    exit 0
fi

for cmd in virsh qemu-img python3; do
    command -v "$cmd" >/dev/null || fail "'$cmd' not found"
done
$VIRSH uri >/dev/null 2>&1 || fail "cannot reach qemu:///system (is your user in the 'libvirt' group?)"
[ -f "$TARGET_IMG" ] || fail "missing $TARGET_IMG - build the target first"
[ -f "$KALI_IMG" ]   || fail "missing $KALI_IMG - build Kali first"
[ "$($VIRSH net-info "$NET" 2>/dev/null | awk '/^Active:/ {print $2}')" = "yes" ] \
    || fail "network $NET not running - run network/setup-network.sh"

network_xml=$($VIRSH net-dumpxml "$NET")
[[ "$network_xml" != *"<forward"* ]] || fail "$NET has forwarding enabled"

domains=$($VIRSH list --name)
for domain in $domains; do
    [[ "$domain" == "$DOM_T" || "$domain" == "$DOM_K" ]] && continue
    interfaces=$($VIRSH domiflist "$domain")
    if grep -qw "$NET" <<< "$interfaces"; then
        fail "isolated network in use by $domain"
    fi
done

if ! $VIRSH pool-info "$POOL" >/dev/null 2>&1; then
    log "creating storage pool $POOL at $POOL_DIR"
    $VIRSH pool-define-as "$POOL" dir --target "$POOL_DIR" >/dev/null
    $VIRSH pool-build "$POOL" >/dev/null
    $VIRSH pool-autostart "$POOL" >/dev/null
fi
[ "$($VIRSH pool-info "$POOL" | awk '/^State:/ {print $2}')" = "running" ] || $VIRSH pool-start "$POOL" >/dev/null

on_exit() {
    local rc=$?    
    if [[ "${KEEP:-0}" == 1 && "$rc" == 0 ]]; then
        log "Both VMs are up on $NET"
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

start_vm() {        
    local xml
    xml=$(mktemp)
    cat > "$xml" <<EOF
<domain type="kvm">
  <name>$1</name>
  <vcpu>$2</vcpu>
  <memory unit="MiB">$3</memory>
  <os><type arch="x86_64">hvm</type></os>
  <features><acpi/><apic/></features>
  <cpu mode="host-passthrough"/>
  <devices>
    <disk type="volume" device="disk">
      <driver name="qemu" type="qcow2"/>
      <source pool="$POOL" volume="$4"/>
      <target dev="vda" bus="virtio"/>
    </disk>
    <interface type="network">
      <source network="$NET"/>
      <mac address="$5"/>
      <model type="virtio"/>
    </interface>
    <channel type="unix">
      <target type="virtio" name="org.qemu.guest_agent.0"/>
    </channel>
    <serial type="pty"/>
    <console type="pty"/>
    <!-- A VGA device is required: without any video device the guests hang
         at 100% CPU during early boot. VNC is local-only, for watching. -->
    <video><model type="vga"/></video>
    <graphics type="vnc" listen="127.0.0.1"/>
  </devices>
</domain>
EOF
    $VIRSH create "$xml" >/dev/null
    rm -f "$xml"
}

wait_ip() { 
    local i day time addr expiry
    for ((i = 0; i < TIMEOUT; i += 5)); do
        read -r day time addr < <($VIRSH net-dhcp-leases "$NET" --mac "$1" 2>/dev/null \
                                  | awk '/ipv4/ {print $1, $2, $5; exit}') || true
        if [ -n "${addr:-}" ]; then
            expiry=$(date -d "$day $time" +%s)
            if [ "$expiry" -ge $(( $2 + LEASE_SECONDS - 5 )) ]; then
                echo "${addr%/*}"; return 0
            fi
        fi
        sleep 5
    done
    return 1
}

kali_exec() {       
    local req pid status out rc i
    req=$(python3 -c 'import json,sys; print(json.dumps({"execute": "guest-exec",
        "arguments": {"path": sys.argv[1], "arg": sys.argv[2:], "capture-output": True}}))' "$@")
    pid=$($VIRSH qemu-agent-command "$DOM_K" "$req" \
          | python3 -c 'import json,sys; print(json.load(sys.stdin)["return"]["pid"])')
    for ((i = 0; i < 60; i++)); do
        status=$($VIRSH qemu-agent-command "$DOM_K" \
                 "{\"execute\":\"guest-exec-status\",\"arguments\":{\"pid\":$pid}}")
        out=$(echo "$status" | python3 -c '
import base64, json, sys
r = json.load(sys.stdin)["return"]
if not r.get("exited"):
    sys.exit(200)
for key in ("out-data", "err-data"):
    sys.stdout.write(base64.b64decode(r.get(key, "")).decode(errors="replace"))
sys.exit(r.get("exitcode", 1))') && rc=0 || rc=$?
        if [ "$rc" -ne 200 ]; then echo "$out"; return "$rc"; fi
        sleep 1
    done
    echo "timed out"; return 1
}

log "step 1: starting target (1 vCPU / 4 GB) on $NET"
T0=$(date +%s)
start_vm "$DOM_T" 1 4096 target-run.qcow2 "$MAC_T"
log "waiting for target DHCP lease (up to ${TIMEOUT}s)..."
TARGET_IP=$(wait_ip "$MAC_T" "$T0") || fail "target got no DHCP IP (network broken)"
case "$TARGET_IP" in
    "$SUBNET_PREFIX"*) ;;
    *) fail "target IP $TARGET_IP is not in ${SUBNET_PREFIX}0/24 (network broken)" ;;
esac
log "target IP = $TARGET_IP"

log "step 2: starting Kali on $NET"
T0=$(date +%s)
start_vm "$DOM_K" 2 4096 kali-run.qcow2 "$MAC_K"
log "waiting for Kali DHCP lease (up to ${TIMEOUT}s)..."
KALI_IP=$(wait_ip "$MAC_K" "$T0") || fail "Kali got no DHCP IP (network broken)"
log "kali IP   = $KALI_IP"

log "waiting for Kali guest agent..."
for ((i = 0; i < TIMEOUT; i += 5)); do
    $VIRSH qemu-agent-command "$DOM_K" '{"execute":"guest-ping"}' >/dev/null 2>&1 && break
    sleep 5
done
$VIRSH qemu-agent-command "$DOM_K" '{"execute":"guest-ping"}' >/dev/null 2>&1 \
    || fail "Kali guest agent not responding (cannot run ping inside Kali)"

log "waiting for Kali to configure $KALI_IP on eth0..."
for ((i = 0; i < 60; i++)); do
    kali_exec /bin/sh -c "ip -4 -o addr show dev eth0" | grep -q "inet $KALI_IP/" && break
    sleep 1
done

echo
log "step 3: Kali ($KALI_IP) -> ping -c 3 $TARGET_IP"
PING_OK=0
for attempt in 1 2 3 4 5; do
    if kali_exec /bin/ping -c 3 -W 2 "$TARGET_IP"; then PING_OK=1; break; fi
    log "attempt $attempt/5 got no reply, retrying in 5s"
    sleep 5
done

echo
log "info: Kali -> internet (1.1.1.1), expected to be unreachable"
if kali_exec /bin/ping -c 1 -W 3 1.1.1.1 >/dev/null; then
    INET="REACHABLE (network is NOT isolated!)"
else
    INET="unreachable (isolated, as intended)"
fi

echo
echo "------------------------------------------------------------"
echo "  target IP : $TARGET_IP"
echo "  kali   IP : $KALI_IP"
echo "  internet  : $INET"
echo "------------------------------------------------------------"
[ "$PING_OK" = 1 ] || fail "no reply from target $TARGET_IP"
echo "RESULT: PASS - Kali ($KALI_IP) reached target ($TARGET_IP)"

