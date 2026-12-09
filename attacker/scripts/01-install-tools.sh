set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

TOOLS="qemu-guest-agent iputils-ping iproute2 nmap curl netcat-traditional"

ISO=/mnt/kali-iso
mkdir -p "$ISO"
mountpoint -q "$ISO" || mount -o ro /dev/sr0 "$ISO"
SUITE=$(ls "$ISO/dists" | head -n1)
COMPONENTS=$(cd "$ISO/dists/$SUITE" && ls -d */ | tr -d / | tr '\n' ' ')

