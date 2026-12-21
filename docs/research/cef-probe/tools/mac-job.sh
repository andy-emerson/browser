#!/bin/bash
# The probe's Mac half, run by the Human's loop from probe-<name>/ with CEF_PATH and
# CARGO_TARGET_DIR set. Builds, bundles Probe.app (framework + helper apps), signs it ad hoc,
# launches it for each reading, and quits it. Everything it writes stays in probe-<name>/.
here=$PWD
OUT=$here/mac-out
RUN=$here/run
mkdir -p "$OUT" "$RUN"
T=$CARGO_TARGET_DIR/debug
CDP="python3 -I $here/probe/tools/cdp.py 9222"
APP=$here/Probe.app
# probe/tools/mac-only, if present, names the readings to take (e.g. "profiles p6"); else all.
ONLY=$(cat "$here/probe/tools/mac-only" 2>/dev/null)
want() { [ -z "$ONLY" ] || [[ " $ONLY " == *" $1 "* ]]; }

pkill -f "/probe-[a-z0-9-]*/Probe.app/Contents/" 2>/dev/null
if want cleanup; then
echo "== removing this probe's earlier run folders and tarballs (m3 to m12) from the Browser folder"
for i in 3 4 5 6 7 8 9 10 11 12; do rm -rf "../probe-m$i" "../probe-m$i.tar.gz"; done
ls -d ../probe-m* 2>/dev/null
fi
if want cleanup2; then
echo "== removing run folders whose logs hold unredacted RLZ identifiers (m13 to m15), and their tarballs"
for i in 13 14 15; do rm -rf "../probe-m$i" "../probe-m$i.tar.gz"; done
ls -d ../probe-m* 2>/dev/null
fi
echo "== tools"
sw_vers; uname -m
for t in node npm python3 swift codesign; do printf '%s: ' $t; command -v $t || echo missing; done
ls -d "/Applications/Google Chrome.app" 2>/dev/null || echo "no Google Chrome.app"

echo "== build (clean of the probe crate only; dependencies cached)"
(cd probe && cargo clean -p probe >/dev/null 2>&1)
s=$(date +%s)
(cd probe && cargo build --bins 2>&1 | tail -15)
echo "build_status=$? build_seconds=$(( $(date +%s) - s ))"
ls -l "$T/probe" "$T/probe_helper" || { echo "no binaries"; exit 1; }

echo "== bundle"
FW=$(find "$CEF_PATH" -maxdepth 5 -type d -name "Chromium Embedded Framework.framework" | head -1)
echo "framework: $FW"
plist() { # plist <file> <exe> <id> <helper?>
  cat > "$1" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>$2</string>
<key>CFBundleIdentifier</key><string>$3</string>
<key>CFBundleName</key><string>$2</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>0.1.0</string>
<key>CFBundleShortVersionString</key><string>0.1.0</string>
<key>LSMinimumSystemVersion</key><string>11.0</string>
<key>NSHighResolutionCapable</key><true/>
$( [ "$4" = 1 ] && echo '<key>LSUIElement</key><string>1</string>' )
</dict></plist>
EOF
}
make_app() { # make_app <app> <dir with probe and probe_helper> <framework>: bundle and sign ad hoc
  local A=$1 B=$2 F=$3
  rm -rf "$A"
  mkdir -p "$A/Contents/MacOS" "$A/Contents/Frameworks" "$A/Contents/Resources"
  cp "$B/probe" "$A/Contents/MacOS/probe"
  plist "$A/Contents/Info.plist" probe org.probe.cef 0
  cp -R "$F" "$A/Contents/Frameworks/"
  for h in "" " (GPU)" " (Renderer)" " (Plugin)" " (Alerts)"; do
    n="probe Helper$h"
    d="$A/Contents/Frameworks/$n.app/Contents"
    mkdir -p "$d/MacOS"
    cp "$B/probe_helper" "$d/MacOS/$n"
    id=$(echo "org.probe.cef.helper$h" | tr -d ' ()' | tr 'A-Z' 'a-z')
    plist "$d/Info.plist" "$n" "$id" 1
  done
  codesign --force --sign - "$A/Contents/Frameworks/Chromium Embedded Framework.framework" 2>&1
  for h in "$A"/Contents/Frameworks/*Helper*.app; do codesign --force --sign - "$h" 2>&1; done
  codesign --force --sign - "$A" 2>&1
}
make_app "$APP" "$T" "$FW" | tail -1
echo "== signature (ad hoc)"
codesign --verify --deep --strict --verbose=2 "$APP" 2>&1 | tail -3
spctl --assess --type execute -vv "$APP" 2>&1 | tail -2

echo "== sizes"
du -sk "$APP" | awk '{printf "Probe.app installed: %.1f MB\n", $1*1024/1e6}'
du -sk "$APP/Contents/Frameworks/Chromium Embedded Framework.framework" | awk '{printf "framework: %.1f MB\n", $1*1024/1e6}'
(cd "$here" && ditto -c -k --sequesterRsrc --keepParent Probe.app "$RUN/Probe.zip" && ls -l "$RUN/Probe.zip" | awk '{printf "Probe.zip: %.1f MB\n", $5/1e6}')
(cd "$here" && tar -cJf "$RUN/Probe.tar.xz" Probe.app && ls -l "$RUN/Probe.tar.xz" | awk '{printf "Probe.tar.xz: %.1f MB\n", $5/1e6}')
rm -f "$RUN/Probe.zip" "$RUN/Probe.tar.xz"

echo "== test server"
python3 -I probe/server.py 8765 "$here/p10.html" > "$OUT/server.log" 2>&1 &
SERVER=$!
sleep 1

PID=
launch() { # launch <name> <args...>
  local n=$1; shift
  "$APP/Contents/MacOS/probe" --root="$RUN/root" --dl-dir="$RUN/dl" --port=9222 --use-mock-keychain "$@" > "$OUT/$n.log" 2>&1 &
  PID=$!
  for i in $(seq 1 40); do curl -s http://127.0.0.1:9222/json/version >/dev/null && break; sleep 0.5; done
}
quit() {
  kill $PID 2>/dev/null; sleep 3
  pkill -f "$APP/Contents" 2>/dev/null; sleep 1
  echo "left running: $(pgrep -f "$APP/Contents" | wc -l | tr -d ' ')"
}

if want p1; then
echo "== P1 / P5 / P9: two windows, dialogs, find, devtools"
rm -rf "$RUN/root" "$RUN/dl"
launch p1 "--url=http://127.0.0.1:8765/p5.html?dialogs" --url2=http://127.0.0.1:8765/p5.html --find=needle --devtools --default-popup-window
sleep 8
curl -s http://127.0.0.1:9222/json/version
$CDP list
$CDP shot p5.html "$OUT/p1-page.png"
screencapture -x "$OUT/p1-screen.png" 2>&1 && echo "screencapture ok (blank if no Screen Recording grant)"
grep "PROBE" "$OUT/p1.log" | grep -E "after_created|load_end|find_result|jsdialog|console id=. dialogs|favicon|dev_tools|devtools|context" | head -30

echo "-- Playwright over CDP"
if command -v npm >/dev/null; then
  npm install --silent --no-audit --no-fund --prefix "$RUN/npm" playwright-core@1.63.0 >/dev/null 2>&1 && echo "playwright-core installed in run/npm"
  NODE_PATH="$RUN/npm/node_modules" node probe/tools/p9-cdp.js 9222 http://127.0.0.1:8765/profile.html 2>&1 | tail -8
else
  echo "no npm: Playwright unconfirmed"
fi

echo "-- full screen (CDP click = user gesture), then exitFullscreen"
$CDP click 'p5.html?dialogs' '#fs'; sleep 2
$CDP eval 'p5.html?dialogs' "document.fullscreenElement ? 'fullscreen ' + innerWidth + 'x' + innerHeight + ' screen ' + screen.width + 'x' + screen.height : 'not fullscreen'"
screencapture -x "$OUT/p5-fullscreen-screen.png" 2>/dev/null
$CDP eval 'p5.html?dialogs' "document.exitFullscreen().then(() => new Promise(r => setTimeout(r, 1500))).then(() => 'after exit: ' + !!document.fullscreenElement + ' ' + innerWidth + 'x' + innerHeight)"
grep "PROBE" "$OUT/p1.log" | grep -i fullscreen

echo "-- download with pause/resume"
$CDP click 'p5.html?dialogs' '#dl'
for i in $(seq 1 40); do grep -q "complete=1" "$OUT/p1.log" && break; sleep 1; done
grep "PROBE" "$OUT/p1.log" | grep -E "download pause|download resume|paused=1|complete=1" | head -6
python3 -I -c "d=open('$RUN/dl/big.bin','rb').read(); print('big.bin', len(d), 'intact' if d==bytes(range(256))*256*128 else 'DIFFERENT')" 2>&1

echo "-- drag a link from window 1 into window 2's drop zone (OS events via CGEvent)"
pt() { # pt <urlpart> <selector>: the element's centre in global screen points
  $CDP eval "$1" "(() => { const r = document.querySelector('$2').getBoundingClientRect(); return Math.round(screenX + r.x + r.width/2) + ' ' + Math.round(screenY + (outerHeight - innerHeight) + r.y + r.height/2); })()" | tr -d '"'
}
read X1 Y1 < <(pt 'p5.html?dialogs' '#drag')
read X2 Y2 < <(pt '$/p5.html' '#drop')
echo "drag from $X1,$Y1 to $X2,$Y2"
if command -v swift >/dev/null; then
  swift probe/tools/ax.swift 2>&1 | tail -1
  swift probe/tools/drag.swift "$X1" "$Y1" "$X2" "$Y2" 2>&1 | tail -3
  sleep 2
  grep "PROBE" "$OUT/p1.log" | grep -E "drag_enter|console id=. drop" || echo "no drag seen (likely no Accessibility grant for the loop's Terminal): unconfirmed"
else
  echo "no swift: drag unconfirmed"
fi
quit
fi

if want profiles; then
echo "== P5 profiles: saved vs in-memory, two launches, each ended in order (--quit-after)"
for r in 1 2 3; do
  launch profiles$r --url=http://127.0.0.1:8765/profile.html?saved --url2=http://127.0.0.1:8765/profile.html?mem --quit-after=8
  for i in $(seq 1 40); do kill -0 $PID 2>/dev/null || break; sleep 0.5; done
  grep "PROBE" "$OUT/profiles$r.log" | grep -E "context_initialized|console|quit|shutdown|load_error|load_end"
  quit
done
fi

if want p6; then
echo "== P6 per-profile blocking"
launch p6 --url=http://127.0.0.1:8765/p6.html?saved --url2=http://127.0.0.1:8765/p6.html?mem --block-ctx=saved
sleep 6
sleep 4
grep "PROBE" "$OUT/p6.log" | grep -E "context |ad.js|adRan|load_error"
quit
fi

if want sameurl; then
echo "== the same URL in both contexts at once (did the saved one stall?)"
for r in 1 2; do
  launch sameurl$r --url=http://127.0.0.1:8765/p6.html --url2=http://127.0.0.1:8765/p6.html
  sleep 10
  grep "PROBE" "$OUT/sameurl$r.log" | grep -E "load_end|load_error|adRan" | grep -v favicon
  quit
done
fi

if want single; then
echo "== one window per launch: saved twice, then in-memory twice, each ended in order"
for c in saved mem; do for r in 1 2; do
  launch single-$c$r --url=http://127.0.0.1:8765/profile.html?$c --ctx1=$c --quit-after=6
  for i in $(seq 1 40); do kill -0 $PID 2>/dev/null || break; sleep 0.5; done
  grep "PROBE" "$OUT/single-$c$r.log" | grep -E "context_initialized|console|load_error|shutdown"
  quit
done; done
echo "== two windows, in-memory first: does the second window load?"
launch order --url=http://127.0.0.1:8765/p6.html?first --url2=http://127.0.0.1:8765/p6.html?second --ctx1=mem
sleep 10
grep "PROBE" "$OUT/order.log" | grep -E "context_initialized|after_created|load_end|load_error" | grep -v favicon
quit
fi

if want keychain; then
echo "== the saved context with --use-mock-keychain (does the Keychain block it?)"
for r in 1 2; do
  launch keychain$r --url=http://127.0.0.1:8765/profile.html?saved --ctx1=saved --quit-after=6 --use-mock-keychain
  for i in $(seq 1 40); do kill -0 $PID 2>/dev/null || break; sleep 0.5; done
  grep "PROBE" "$OUT/keychain$r.log" | grep -E "context_initialized|console|load_error|shutdown"
  quit
done
echo "== and without it, once more"
launch keychain3 --url=http://127.0.0.1:8765/profile.html?saved --ctx1=saved --quit-after=6
for i in $(seq 1 40); do kill -0 $PID 2>/dev/null || break; sleep 0.5; done
grep "PROBE" "$OUT/keychain3.log" | grep -E "context_initialized|console|load_error|shutdown"
quit
fi

if want update || want cross; then
# A copy of the probe built at another cef version in run/upd, bundled with that version's
# framework, launched once (in-memory window, orderly quit) and asked its Chromium version.
rm -rf "$RUN/upd" "$RUN/upd-target"; cp -R probe "$RUN/upd"
sed -i '' 's/^\[dependencies\]$/[dependencies]\
cef-dll-sys = "=156.7.0"/' "$RUN/upd/Cargo.toml"
step() { # step <label> <version>: both cef and cef-dll-sys pinned (cef alone takes the newest sys crate)
  local L=$1 V=$2
  sed -i '' -E "s/^cef-dll-sys = \"=[0-9.]+\"/cef-dll-sys = \"=$V\"/; s/^cef = \{ version = \"=[0-9.]+\"/cef = { version = \"=$V\"/" "$RUN/upd/Cargo.toml"
  grep '^cef' "$RUN/upd/Cargo.toml"
  local s=$(date +%s)
  (cd "$RUN/upd" && CARGO_TARGET_DIR="$RUN/upd-target" cargo build -vv --bins > "$OUT/build-$L.log" 2>&1)
  local st=$?
  echo "$L: build status=$st seconds=$(( $(date +%s) - s )) errors=$(grep -c '^error' "$OUT/build-$L.log")"
  grep -E "^error" -A6 "$OUT/build-$L.log" | head -40
  grep -E "CEF_PATH is invalid|Using (versioned|downloaded) CEF" "$OUT/build-$L.log" | sed 's/.*] //' | head -3
  [ $st = 0 ] || return
  local dir=$(grep -o 'CEF_DIR=[^ ]*' "$OUT/build-$L.log" | tail -1 | cut -d= -f2-)
  du -sh "$dir/Chromium Embedded Framework.framework" | sed 's/^/framework /'
  make_app "$RUN/$L.app" "$RUN/upd-target/debug" "$dir/Chromium Embedded Framework.framework" | tail -1
  "$RUN/$L.app/Contents/MacOS/probe" --root="$RUN/root-$L" --port=9222 --use-mock-keychain --ctx1=mem --url=http://127.0.0.1:8765/p6.html --quit-after=6 > "$OUT/run-$L.log" 2>&1 &
  local P=$!
  for i in $(seq 1 20); do curl -s http://127.0.0.1:9222/json/version 2>/dev/null | grep '"Browser"' && break; sleep 0.5; done
  for i in $(seq 1 40); do kill -0 $P 2>/dev/null || break; sleep 0.5; done
  kill $P 2>/dev/null
  grep "PROBE" "$OUT/run-$L.log" | grep -E "load_end|adRan|shutdown" | grep -v favicon
  rm -rf "$RUN/$L.app" "$RUN/root-$L"
}
fi
if want update; then
echo "== P4: a patch update, cef 156.6.0+156.0.30 -> 156.7.0+156.0.31"
step u-old 156.6.0
step u-new 156.7.0
fi
if want cross; then
echo "== P4: across milestones, cef 154.5.0+154.0.34 -> 156.7.0+156.0.31 (no 157 or 158 crate exists)"
step x-old 154.5.0
step x-new 156.7.0
fi
if want update || want cross; then
rm -rf "$RUN/upd" "$RUN/upd-target"
for v in 156.0.30 154.0.34; do [ -d "$CEF_PATH/$v" ] && { du -sh "$CEF_PATH/$v"/*.tar.bz2 2>/dev/null; rm -rf "$CEF_PATH/$v"; }; done
fi

if want p8 || want p8rlz || want rlz2; then
echo "== P8 on the Mac: 125 s on about:blank through a refusing, TLS-ending proxy, with a net log"
mkdir -p "$RUN/tls"
openssl req -x509 -newkey rsa:2048 -nodes -keyout "$RUN/tls/key.pem" -out "$RUN/tls/cert.pem" -days 2 -subj "/CN=probe-mitm" >/dev/null 2>&1
p8() { # p8 <name> <switches...>
  local n=$1; shift
  rm -rf "$RUN/root"; : > "$RUN/proxy.log"
  python3 -I probe/tools/logproxy.py 8888 "$RUN/proxy.log" "$RUN/tls/cert.pem" "$RUN/tls/key.pem" &
  local PX=$!
  sleep 1
  launch p8-$n --url=about:blank --proxy-server=http://127.0.0.1:8888 --ignore-certificate-errors --quit-after=125 --log-net-log="$OUT/netlog-$n.json" "$@"
  for i in $(seq 1 280); do kill -0 $PID 2>/dev/null || break; sleep 0.5; done
  quit
  kill $PX
  cp "$RUN/proxy.log" "$OUT/p8-$n-proxy.log"
  echo "-- $n $*"
  cut -f2,3 "$OUT/p8-$n-proxy.log" | sed 's/?.*//' | sort | uniq -c
  python3 -I probe/tools/netlog-hosts.py "$OUT/netlog-$n.json" | grep -v "^url http://127.0.0.1:9\|127.0.0.1:8765"
}
SILENT="--prefs-off --seed-prefs --component-updater=url-source=http://127.0.0.1:9/ --google-base-url=http://127.0.0.1:9/ --translate-ranker-model-url=http://127.0.0.1:9/"
if want rlz2; then
  # One change each against the silencing set.
  p8 rlz-seed-search-home $SILENT --seed-file="$here/probe/tools/seeds/prefs-search-home.json"
  p8 rlz-no-first-run $SILENT --no-first-run
  p8 rlz-ping-delay $SILENT --seed-local-state="$here/probe/tools/seeds/local-state-rlz-delay.json"
  # A redirection, not an off switch: the ping's host bypasses the proxy and resolves to nothing.
  p8 rlz-resolver $SILENT --proxy-bypass-list=clients1.google.com "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost"
  python3 -I probe/tools/netlog-errors.py "$OUT/netlog-rlz-resolver.json" clients1.google.com | sed 's/?.*//'
elif want p8rlz; then
  p8 rlz-bgnet --prefs-off --seed-prefs --component-updater=url-source=http://127.0.0.1:9/ --google-base-url=http://127.0.0.1:9/ --translate-ranker-model-url=http://127.0.0.1:9/ --disable-background-networking
  p8 rlz-ext --prefs-off --seed-prefs --component-updater=url-source=http://127.0.0.1:9/ --google-base-url=http://127.0.0.1:9/ --translate-ranker-model-url=http://127.0.0.1:9/ --disable-extensions
else
p8 default
p8 silent --prefs-off --seed-prefs --component-updater=url-source=http://127.0.0.1:9/ --google-base-url=http://127.0.0.1:9/ --translate-ranker-model-url=http://127.0.0.1:9/
fi
fi

if want rlzstrings; then
echo "== RLZ strings in the framework (the command, then its output)"
FWBIN="$FW/Chromium Embedded Framework"
echo "\$ strings -n 6 \"\$FW/Chromium Embedded Framework\" | grep -E 'pso/ping|PingRlzServer|rlz_ping_delay|^homepage\$|^default_search_provider\.enabled\$|restore_on_startup' | sort | uniq -c"
strings -n 6 "$FWBIN" | grep -E 'pso/ping|PingRlzServer|rlz_ping_delay|^homepage$|^default_search_provider\.enabled$|restore_on_startup' | sort | uniq -c
echo "\$ strings -n 6 ... | grep -ciE 'rlz'"; strings -n 6 "$FWBIN" | grep -ciE 'rlz'
echo "\$ strings -n 6 ... | grep -E '^[a-z0-9-]*rlz[a-z0-9-]*\$|^rlz[._a-z]*\$'"; strings -n 6 "$FWBIN" | grep -E '^[a-z0-9-]*rlz[a-z0-9-]*$|^rlz[._a-z]*$' | sort -u | head -20
fi

if want ax; then
echo "== may the loop's process post input events (Accessibility)?"
swift probe/tools/ax.swift 2>&1 | tail -1
fi

if want p10; then
echo "== P10 in the probe"
launch p10 "--url=file://$here/p10.html"
sleep 3
$CDP wait p10.html "document.querySelector('#p10[data-done=\"true\"]') && document.querySelector('#p10').textContent" 40 > "$OUT/p10-cef-mac.raw"
python3 -I -c "import json; json.dump(json.loads(json.load(open('$OUT/p10-cef-mac.raw'))), open('$OUT/p10-cef-mac.json','w'), indent=1); print('p10 json written')" 2>&1
quit

echo "== P10 in Chrome stable (own temporary profile)"
CH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if [ -x "$CH" ]; then
  "$CH" --version
  "$CH" --user-data-dir="$RUN/chrome" --no-first-run --no-default-browser-check --remote-debugging-port=9223 "file://$here/p10.html" > "$OUT/chrome.log" 2>&1 &
  CPID=$!
  for i in $(seq 1 40); do curl -s http://127.0.0.1:9223/json/version >/dev/null && break; sleep 0.5; done
  sleep 3
  python3 -I probe/tools/cdp.py 9223 wait p10.html "document.querySelector('#p10[data-done=\"true\"]') && document.querySelector('#p10').textContent" 40 > "$OUT/p10-chrome-mac.raw"
  python3 -I -c "import json; json.dump(json.loads(json.load(open('$OUT/p10-chrome-mac.raw'))), open('$OUT/p10-chrome-mac.json','w'), indent=1); print('chrome p10 json written')" 2>&1
  kill $CPID; sleep 2; pkill -f "user-data-dir=$RUN/chrome"
else
  echo "no Chrome stable: unconfirmed"
fi
fi

kill $SERVER 2>/dev/null
# Leave no probe running, from this job or an earlier one.
pkill -f "/probe-[a-z0-9-]*/Probe.app/Contents/" 2>/dev/null; sleep 2
echo "probe processes left: $(pgrep -f "/Probe.app/Contents/" | wc -l | tr -d ' ')"
rm -rf "$RUN/npm" "$RUN/chrome"
echo "== done"
