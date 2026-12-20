#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
OFF="$PWD/offline"

if [ "$(id -u)" != 0 ]; then 
echo "please run with sudo $0" 
exit 1

fi

LAB_USER="${SUDO_USER:-${LAB_USER:-}}"

if [ -z "$LAB_USER" ] || [ "$LAB_USER" = root ] ; then
      echo "please run with sudo from your normal user" 
      exit 1

fi

if [ ! -f "$OFF/debs/Packages" ] || [ !  -x "$OFF/bin/packer" ] ; then
      echo "error: offline files missing, run fetch-offline.sh first" 
      exit 1
fi      


HOST_PKGS="qemu-system-x86 qemu-utils libvirt-daemon-system libvirt-clients
           dnsmasq-base python3 kmod procps iproute2 rsync sudo
           openssh-client virt-viewer"
echo "step 1: installing vm tools from offile folder"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/lists/partial"
echo "deb [trusted=yes] file:$OFF/debs ./" > "$TMP/sources.list"
APT=(-o Dir::Etc::sourcelist="$TMP/sources.list" -o Dir::Etc::sourceparts=-
     -o Dir::State::Lists="$TMP/lists" -o APT::Sandbox::User=root)
export DEBIAN_FRONTEND=noninteractive
apt-get "${APT[@]}" update
apt-get "${APT[@]}" install -y --no-install-recommends $HOST_PKGS

