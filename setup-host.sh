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

echo "step 2: turning on kvm"
if grep -qw vmx /proc/cpuinfo; then KVM_MOD=kvm_intel
elif grep -qw svm /proc/cpuinfo; then KVM_MOD=kvm_amd
else echo "error: virtualization is off,turn it on in BIOS first"; exit 1
fi
modprobe "$KVM_MOD"
echo "$KVM_MOD" > /etc/modules-load.d/suaseclab-kvm.conf  
[ -e /dev/kvm ] || { echo "error: /dev/kvm still missing after modprobe $KVM_MOD"; exit 1; }

udevadm trigger --action=add --sysname-match=kvm 2>/dev/null || true
udevadm settle 2>/dev/null || true
if [ "$(stat -c %G:%a /dev/kvm)" != "kvm:660" ]; then
    chgrp kvm /dev/kvm && chmod 0660 /dev/kvm
    echo 'KERNEL=="kvm", GROUP="kvm", MODE="0660"' > /etc/udev/rules.d/65-suaseclab-kvm.rules
fi
ls -l /dev/kvm

echo "step 3: installing packre"
install -m 0755 "$OFF/bin/packer" /usr/local/bin/packer
packer version

echo "step 4: starting libvirt"
if [ -d /run/systemd/system ]; then
    systemctl enable --now libvirtd.service
    systemctl is-active libvirtd.service
else
    echo "WARNING: systemd is not running; start libvirtd yourself with 'libvirtd -d'"
fi

echo "step 5: adding user to kvm grroups"
usermod -aG libvirt,kvm "$LAB_USER"
id "$LAB_USER"

echo
echo "done.log out, log in, then run: bash build-all.sh"
