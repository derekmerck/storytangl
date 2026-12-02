#!/bin/sh
set -eu

export LC_ALL=C
app_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
output=${1:-build/TanglBit.pdx}
host=${TANGLBIT_HOST-}
port=${TANGLBIT_PORT-}
world=${TANGLBIT_WORLD-}

case "$host" in
    *[!a-zA-Z0-9.-]*)
        printf '%s\n' 'TANGLBIT_HOST must be a hostname or IPv4 address.' >&2
        exit 2
        ;;
esac
if [ -n "$port" ]; then
    case "$port" in
        *[!0-9]*|??????*) port=0 ;;
    esac
    if [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
        printf '%s\n' 'TANGLBIT_PORT must be an integer from 1 to 65535.' >&2
        exit 2
    fi
fi
case "$world" in
    *[!a-zA-Z0-9_.~-]*)
        printf '%s\n' 'TANGLBIT_WORLD must be a URL-safe world ID.' >&2
        exit 2
        ;;
esac

staging=$(mktemp -d)
trap 'rm -rf "$staging"' EXIT
cp -R "$app_dir/Source" "$staging/Source"
{
    printf 'tanglbitConfig = {\n'
    if [ -n "$host" ]; then printf '    host = "%s",\n' "$host"; fi
    if [ -n "$port" ]; then printf '    port = %s,\n' "$port"; fi
    if [ -n "$world" ]; then printf '    world = "%s",\n' "$world"; fi
    printf '}\n'
} > "$staging/Source/config.lua"

mkdir -p -- "$(dirname -- "$output")"
pdc "$staging/Source" "$output"
