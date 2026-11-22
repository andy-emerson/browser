#!/bin/bash
# A screenshot of the 822-character address in an alert (www/url.html).
# Usage: shoot.sh BINARY OUT.png, with the page served and the X server
# up as for the other scripts. BINARY is a build of the product itself
# (cargo build --release --features test-hooks), not the measuring copy.
cd "$(dirname "$0")"
bin=$(realpath "$1"); out=$(realpath -m "$2")
home=$(mktemp -d -p .); mkdir -p work/run; chmod 700 work/run
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME="$PWD/$home" DISPLAY=:57 XDG_RUNTIME_DIR="$PWD/work/run" \
  LANG=C.UTF-8 NO_AT_BRIDGE=1 DBUS_SYSTEM_BUS_ADDRESS=unix:path="$PWD/work/no-bus" MAKO_DATA_DIR="$PWD/$home/data" \
  MAKO_START_URL=http://127.0.0.1:8795/url.html setsid dbus-run-session -- "$bin" >/dev/null 2>&1 &
pid=$!
sleep 8
DISPLAY=:57 import -window root "$out"
kill -- -"$pid" 2>/dev/null; sleep 1; kill -9 -- -"$pid" 2>/dev/null
rm -rf "$home"
