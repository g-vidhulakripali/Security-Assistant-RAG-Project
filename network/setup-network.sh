#!/usr/bin/env bash

set -euo pipefail

NET_NAME="suaseclab-isolated"
NET_XML="$(cd "$(dirname "$0")" && pwd)/net-isolated.xml"
VIRSH="virsh -c qemu:///system" #without sudo command runs with normal user permissions if user has already required libvert permissions it works without admin permissions else access amy be denied or may ask for authentication

exists() { $VIRSH net-info "$NET_NAME" >/dev/null 2>&1; }
active() { [ "$($VIRSH net-info "$NET_NAME" | awk '/^Active:/ {print $2}')" = "yes" ]; }

if [ "${1:-}" = "--recreate" ] && exists; then
    echo "[network] --recreate: removing existing $NET_NAME"
    active && $VIRSH net-destroy "$NET_NAME" >/dev/null
    $VIRSH net-undefine "$NET_NAME" >/dev/null
fi

if exists; then
    echo "[network] $NET_NAME already defined (use --recreate to apply XML changes)"
else
    $VIRSH net-define "$NET_XML" >/dev/null
    echo "[network] defined $NET_NAME from $NET_XML"
fi

if active; then
    echo "[network] $NET_NAME already running"
else
    $VIRSH net-start "$NET_NAME" >/dev/null
    echo "[network] started $NET_NAME"
fi

$VIRSH net-autostart "$NET_NAME" >/dev/null
$VIRSH net-info "$NET_NAME"
