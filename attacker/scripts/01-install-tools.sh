set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

TOOLS="qemu-guest-agent iputils-ping iproute2 nmap curl netcat-traditional"

ISO=/mnt/kali-iso
mkdir -p "$ISO"
mountpoint -q "$ISO" || mount -o ro /dev/sr0 "$ISO"
SUITE=$(ls "$ISO/dists" | head -n1)
COMPONENTS=$(cd "$ISO/dists/$SUITE" && ls -d */ | tr -d / | tr '\n' ' ')

TMP=$(mktemp -d)
mkdir -p "$TMP/lists/partial"
echo "deb [trusted=yes] file:$ISO $SUITE $COMPONENTS" > "$TMP/sources.list"
APT=(-o Dir::Etc::sourcelist="$TMP/sources.list" -o Dir::Etc::sourceparts=-
     -o Dir::State::Lists="$TMP/lists" -o APT::Sandbox::User=root)

apt-get "${APT[@]}" update
apt-get "${APT[@]}" install -y --no-install-recommends $TOOLS

apt-get clean
rm -rf "$TMP"
umount "$ISO"
echo "[kali] tools installed from the ISO: $(nmap --version | head -1)"
