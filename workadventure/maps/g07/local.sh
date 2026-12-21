#!/usr/bin/env bash
set -euo pipefail
if [[ -n ${WSL_DISTRO_NAME:-} ]]; then
    PATH=/usr/local/bin:/usr/bin:/bin
fi
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
export G07_ROOM="$here/room"
src="${WA_SOURCE:-$root/workadventure}"
run="$HOME/.local/share/g07/security-assistant-1.33.11"
mode=${1:-up}

case "$mode" in
    up) exec bash "$root/build-all.sh" room ;;
    check) run="$src" ;;
    prepare|build|run)
        if [[ ! -f "$run/docker-compose.yaml" ]]; then
            [[ "$mode" != run ]] || { echo "No cached engine. Run bash build-all.sh room-build first." >&2; exit 1; }
            [[ -f "$src/docker-compose.yaml" ]] || { echo "Missing engine at $src" >&2; exit 1; }
            mkdir -p "$(dirname "$run")"
            tmp=$(mktemp -d "$run.XXXXXX")
            tar -C "$src" --exclude=.git --exclude=node_modules -cf - . | tar -C "$tmp" -xf -
            mv -T "$tmp" "$run"
        fi
        if [[ ! -s "$G07_ROOM/script.js" || "$here/g07.m4" -nt "$G07_ROOM/script.js" ]]; then
            python3 "$here/build_script.py"
        fi ;;
    refresh|serve|ps|logs|down) ;;
    *) echo "Use up, build, run, down, refresh, check, ps or logs" >&2; exit 2 ;;
esac

cd "$run"
compose=(docker compose -p g07local --env-file .env.template -f docker-compose.yaml -f "$here/runtime.yaml")
if [[ "${FULL:-0}" == 1 ]]; then
    compose+=(-f "$here/full.yaml")
else
    compose+=(-f "$here/local.yaml")
fi

case "$mode" in
    check) exec "${compose[@]}" config --quiet ;;
    serve) exec "${compose[@]}" up --pull never --no-build --abort-on-container-exit --remove-orphans ;;
    logs) exec "${compose[@]}" logs --tail=60 -f ;;
    ps) exec "${compose[@]}" ps --all ;;
    down) exec "${compose[@]}" down --timeout 5 --remove-orphans ;;
esac

provider=play/src/pusher/services/MatrixProvider.ts
if ! cmp -s "$src/$provider" "$run/$provider"; then
    cp "$src/$provider" "$run/$provider"
fi
classroom="$run/maps/professor-g07"
design="$root/repos/maps/hacking"
mkdir -p "$classroom"
if [[ -f "$design/g07.png" && -f "$design/map.json" ]]; then
    cp "$design/map.json" "$design/g07.png" "$classroom/"
else
    cp "$G07_ROOM/map.tmj" "$classroom/map.json"
    cp "$G07_ROOM/g07.png" "$classroom/"
fi
sed 's@maps.workadventure.localhost/g07/map.tmj@maps.workadventure.localhost/professor-g07/map.json@g' \
    "$G07_ROOM/script.js" > "$classroom/script.js"
[[ "$mode" != refresh ]] || exit 0

deps_ready() {
    [[ -x node_modules/.bin/tsx && -x node_modules/.bin/vite &&
       -x node_modules/.bin/concurrently && -s play/public/iframe_api.js &&
       -s play/src/i18n/i18n-util.ts && -s libs/messages/src/ts-proto-generated/messages.ts ]]
}

images=$("${compose[@]}" config --images | sort -u)
cached=$(docker image ls --format '{{.Repository}}:{{.Tag}}')
missing=()
while read -r image; do
    grep -Fxq "$image" <<< "$cached" || missing+=("$image")
done <<< "$images"

if [[ "$mode" != build ]] && deps_ready && (( ${#missing[@]} == 0 )); then
    touch .g07-built
    echo "Using cached WorkAdventure images and dependencies."
    exit 0
fi
if [[ "$mode" == run || ( "$mode" == prepare && -f .g07-built ) ]]; then
    echo "Incomplete WorkAdventure cache (${missing[*]:-generated files}). Run bash build-all.sh room-build online." >&2
    exit 1
fi

echo "==> Building WorkAdventure dependencies (internet allowed during build only)"
for image in "${missing[@]}"; do
    if [[ "$image" == g07local-synapse:* ]]; then
        docker build -f "$here/Synapse.Dockerfile" -t "$image" synapse
    else
        docker pull "$image"
    fi
done
if ! deps_ready || [[ "$mode" == build ]]; then
    node_image=$("${compose[@]}" config --images play)
    proto_image=$("${compose[@]}" --profile build config --images messages)
    node_run=(docker run --rm --pull missing --user "$(id -u):$(id -g)" -e HOME=/tmp
              -e HUSKY=0 --entrypoint /bin/bash)
    "${node_run[@]}" -v "$run/messages:/usr/src/app" -v "$run/libs:/usr/src/libs" \
        -w /usr/src/app "$proto_image" -ec 'npm install --no-audit --no-fund && npm run proto-all'
    "${node_run[@]}" -v "$run:/usr/src/app" -w /usr/src/app "$node_image" -ec \
        'npm install --no-audit --no-fund && cd play && npm run typesafe-i18n && npm run build-iframe-api'
fi
deps_ready || { echo "WorkAdventure build incomplete" >&2; exit 1; }
touch .g07-built
