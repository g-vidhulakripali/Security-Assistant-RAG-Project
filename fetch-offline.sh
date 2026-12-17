#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$PWD"

if [ "$(id -u)" != 0 ]; then
    echo "please run with sudo"
    exit 1
fi

OWNER="${SUDO_USER:-${LAB_USER:-root}}"
