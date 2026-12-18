#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"

if [ "$(id -u)" != 0 ]; then
    echo "please run with sudo"
    exit 1
fi

OWNER="${SUDO_USER:-${LAB_USER:-root}}"

PACKER_VERSION="1.16.3"

HOST_PKGS="qemu-system-x86 qemu-utils libvirt-daemon-system libvirt-clients
           dnsmasq-base python3 kmod procps iproute2 rsync sudo
           openssh-client virt-viewer
           systemd systemd-sysv dbus"

TARGET_PKGS="openssh-server sudo iputils-ping"
KALI_PKGS="openssh-server sudo qemu-guest-agent iputils-ping iproute2 nmap curl netcat-traditional"

ISOS=(
  "target/offline/iso|debian-13.8.0-amd64-netinst.iso|https://cdimage.debian.org/cdimage/archive/13.8.0/amd64/iso-cd/debian-13.8.0-amd64-netinst.iso https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/debian-13.8.0-amd64-netinst.iso|3770c7a54890f7574a68a8b402e553806a81d6bccfb379554caad3a9a857931e"
  "attacker/offline/iso|kali-linux-2026.3-installer-amd64.iso|https://cdimage.kali.org/kali-2026.3/kali-linux-2026.3-installer-amd64.iso https://old.kali.org/kali-images/kali-2026.3/kali-linux-2026.3-installer-amd64.iso|db9cbed33edb45727d16911813c2434fcd1419585007884153be22a03b30ec2f"
)

echo "step 1: installing curl to download files"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends curl ca-certificates apt-utils python3

echo "step 2: ISOs"
for entry in "${ISOS[@]}"; do
    IFS='|' read -r dir name urls sum <<< "$entry"
    mkdir -p "$ROOT/$dir"
    file="$ROOT/$dir/$name"
    if [ -f "$file" ] && echo "$sum  $file" | sha256sum -c --status -; then
        echo "  $name already there"; continue
    fi
    for url in $urls; do
        echo "  downloading $url"
        curl -fL --retry 3 -o "$file.tmp" "$url" && break
    done
    echo "$sum  $file.tmp" | sha256sum -c --status - \
        || { echo "error:$name is  wrong,download again"; exit 1; }
    mv "$file.tmp" "$file"
    echo "  $name OK,verified"
done

echo "step 3: checking iso"
check_iso(){ local iso=$1 mnt missing=""; shift
    mnt=$(mktemp -d)
    mount -o loop,ro "$iso" "$mnt"
    for p in "$@"; do
 find "$mnt/pool" -name "${p}_*.deb" | grep -q . || missing="$missing $p"
    done
    umount "$mnt"; rmdir "$mnt"
    [ -z "$missing" ] || { echo "error: $(basename "$iso") is missing:$missing"; exit 1; }
    echo "  $(basename "$iso"): all of [$*] present"
}
check_iso "$ROOT/target/offline/iso/debian-13.8.0-amd64-netinst.iso" $TARGET_PKGS
check_iso "$ROOT/attacker/offline/iso/kali-linux-2026.3-installer-amd64.iso" $KALI_PKGS

echo "step 4:downloading vm tools"
DEBS="$ROOT/offline/debs"
mkdir -p "$DEBS/partial"
TMP=$(mktemp -d)
mkdir -p "$TMP/lists/partial" "$TMP/cache"
touch "$TMP/status"
echo "deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] https://deb.debian.org/debian trixie main" > "$TMP/sources.list"
APT=(-o Dir::State="$TMP" -o Dir::State::status="$TMP/status"
     -o Dir::State::Lists="$TMP/lists" -o Dir::Cache="$TMP/cache"
     -o Dir::Cache::archives="$DEBS"
     -o Dir::Etc::sourcelist="$TMP/sources.list" -o Dir::Etc::sourceparts=-
     -o Dir::Etc::preferencesparts=- -o APT::Architecture=amd64
     -o APT::Architectures=amd64 -o Debug::NoLocking=1)
apt-get "${APT[@]}" update -q
apt-get "${APT[@]}" install -y -q --download-only --no-install-recommends $HOST_PKGS >/dev/null
rm -rf "$DEBS/partial" "$DEBS/lock" "$TMP"
( cd "$DEBS" && apt-ftparchive packages . > Packages )
echo "  $(ls "$DEBS"/*.deb | wc -l) programs downloaded"

echo "step:5 downloading packer"
BIN="$ROOT/offline/bin"
mkdir -p "$BIN"
if [ ! -x "$BIN/packer" ] || ! "$BIN/packer" version | grep -q "v$PACKER_VERSION"; then
    base="https://releases.hashicorp.com/packer/$PACKER_VERSION"
    zip="packer_${PACKER_VERSION}_linux_amd64.zip"
    tmp=$(mktemp -d)
    curl -fsSL -o "$tmp/$zip" "$base/$zip"
    curl -fsSL -o "$tmp/SUMS" "$base/packer_${PACKER_VERSION}_SHA256SUMS"
    ( cd "$tmp" && grep " $zip\$" SUMS | sha256sum -c --status - ) \
        || { echo "error: packer is wrong ,download again"; exit 1; }
    python3 -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extract("packer", sys.argv[2])' "$tmp/$zip" "$BIN"
    chmod 0755 "$BIN/packer"
    rm -rf "$tmp"
fi
"$BIN/packer" version

echo "step 6 : downloading qemu plugin for packer"
export PACKER_PLUGIN_PATH="$ROOT/offline/packer-plugins" PACKER_CHECKPOINT_DISABLE=1
mkdir -p "$PACKER_PLUGIN_PATH"
"$BIN/packer" init target/rag.pkr.hcl
"$BIN/packer" init attacker/kali.pkr.hcl

for d in . target attacker; do
    ( cd "$ROOT/$d/offline" && find . -type f ! -name SHA256SUMS -print0 | sort -z \
        | xargs -0 sha256sum > SHA256SUMS )
    chown -R "$OWNER": "$ROOT/$d/offline"
done
echo
du -sh "$ROOT"/{offline,target/offline,attacker/offline}
echo "evryhting is completed,copy project to the lab computer and test it:"
echo "  sudo bash setup-host.sh && bash build-all.sh"
