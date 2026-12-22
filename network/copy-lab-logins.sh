#!/usr/bin/env bash

set -euo pipefail
cd "$(dirname "$0")/.."
file=Werkblick-Logins.html
payload=$(base64 -w0 "$file")
digest=$(sha256sum "$file" | cut -d' ' -f1)
bash network/kali-run.sh "runuser -u laboratory -- sh -ec '
    cd /home/laboratory/Desktop
    umask 077
    if [ ! -e $file ]; then
        set -C
        echo $payload | base64 -d > $file
    fi
    echo \"$digest  $file\" | sha256sum --check
'" | tail -n 1