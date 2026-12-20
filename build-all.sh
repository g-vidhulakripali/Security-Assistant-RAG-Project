#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PACKER_PLUGIN_PATH="$PWD/offline/packer-plugins"
export PACKER_CHECKPOINT_DISABLE=1

