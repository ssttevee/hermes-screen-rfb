#!/usr/bin/env bash
# Run on a Linux amd64 Docker host with local paths visible to the daemon.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
w=$(mktemp -d); n=rfb-test-$(basename "$w" | tr '[:upper:].' '[:lower:]-')
sha=1c564a2fd25c49406bca36156b46b381412d6b55
cleanup(){
  docker stop -t 8 "$n-test" "$n-fox" >/dev/null 2>&1 || true
  docker network rm "$n" "$n-out" >/dev/null 2>&1 || true
  rm -rf -- "$w"
}
trap cleanup EXIT
mkdir "$w/core"
if [[ -z ${CORE_HOST:-} ]]; then
  curl -fsSL "https://codeload.github.com/NousResearch/hermes-agent/tar.gz/$sha" | tar xz -C "$w/core" --strip-components=1
fi
npm --prefix "$w/ui" install --ignore-scripts --no-audit --no-fund playwright-core@1.66.1 @sparticuz/chromium@158.0.1 @novnc/novnc@1.7.0 esbuild@0.28.2 react@19.3.1 react-dom@19.3.1 nanostores@1.5.5 @nanostores/react@2.0.1
"${PIP:-pip}" install --target "$w/py" pytest==9.2.0
docker network create --internal "$n"
docker network create "$n-out"
opts=(--rm -d --cap-drop ALL --security-opt no-new-privileges)
docker run "${opts[@]}" --name "$n-fox" --network "$n-out" --shm-size 1g -e ENABLE_VNC=1 -e VNC_BIND=0.0.0.0 ghcr.io/jo-inc/camofox-browser@sha256:49f8e02f9fb0e191b406845482745efc72f835db06789e3a34e77a6ff1497046 node --max-old-space-size=512 server.js
docker network connect "$n" "$n-fox"
docker run "${opts[@]}" --name "$n-test" --network "$n" --user 10000 --tmpfs /work:uid=10000,mode=700 --tmpfs /opt/data:uid=10000,mode=700 -v "${CORE_HOST:-$w/core}:/core:ro" -v "${PLUGIN_HOST:-$root}:/plugin:ro" -w /core -e PYTHONDONTWRITEBYTECODE=1 -e HERMES_HOME=/work/a -e HOME=/work -e PYTHONPATH=/core -e FOX="$n-fox" --entrypoint sleep nousresearch/hermes-agent@sha256:31757ca295c4f050a47c2712bf9f2dcb5bc5d0ce3478c9709aa730d81388638b 900
run(){ docker exec "$n-test" "$@"; }
tar -C "$w" -cf - ui py | docker exec -i "$n-test" tar -C /work -xf -
run cp /plugin/tests/pane.mjs /plugin/tests/viewer.mjs /work/ui/
run cp /work/ui/node_modules/@esbuild/linux-x64/bin/esbuild /tmp/esbuild
run python -c 'import os,requests,time
url="http://"+os.environ["FOX"]+":9377"
for _ in range(60):
 try:
  if requests.get(url+"/health",timeout=2).json()["browserConnected"]: break
 except requests.RequestException: pass
 time.sleep(1)
else: raise RuntimeError("browser did not start")
assert requests.post(url+"/tabs",json=dict(userId="bench",sessionKey="proof",url="https://example.com"),timeout=60).json()["navigationOk"]'
docker network disconnect "$n-out" "$n-fox"
run env PYTHONPATH=/core:/work/py HERMES_HOME=/work/upstream python -m pytest -c /dev/null --noconftest tests/bots/desktop/test_bot_desktop_screen_provider.py -q -p no:cacheprovider
run python /plugin/tests/probe.py
run python /plugin/tests/faults.py
run python /plugin/tests/cooperative.py
run env ESBUILD_BINARY_PATH=/tmp/esbuild timeout 65 python -u /plugin/tests/bridge.py
run python -m hermes_cli.main plugins validate /plugin
run python -m hermes_cli.main plugins doctor --ci hermes-screen-rfb
run tar -C /work -cf - pane.png | tar -xf -
