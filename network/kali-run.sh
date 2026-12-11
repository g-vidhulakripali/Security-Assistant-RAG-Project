#!/usr/bin/env bash

set -euo pipefail

VIRSH="virsh -c qemu:///system"
DOM="${KALI_DOMAIN:-suas-test-kali}"
TIMEOUT="${TIMEOUT:-300}"   # seconds to wait for the command to finish

[ $# -gt 0 ] || { sed -n '2,13p' "$0"; exit 1; }
[ "$($VIRSH domstate "$DOM" 2>/dev/null)" = "running" ] \
    || { echo "Kali VM '$DOM' is not running. Start it with: KEEP=1 bash network/test-connectivity.sh"; exit 1; }
$VIRSH qemu-agent-command "$DOM" '{"execute":"guest-ping"}' >/dev/null 2>&1 \
    || { echo "Kali's guest agent is not answering yet (still booting?) - try again in a few seconds"; exit 1; }
