#!/usr/bin/env bash
set -euo pipefail

image_reference="${1:?Usage: scripts/smoke-websocket.sh <runtime-image>}"
network="odoo-websocket-smoke-${RANDOM}-$$"
cleanup() {
    docker rm -fv "${network}-odoo" "${network}-postgres" >/dev/null 2>&1 || true
    docker network rm "${network}" >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
docker network create --internal "${network}" >/dev/null
# PostgreSQL is a network peer and can use the runner's native platform.
env -u DOCKER_DEFAULT_PLATFORM docker run -d --name "${network}-postgres" --network "${network}" --network-alias db \
    -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=isolated-fixture \
    ghcr.io/baosystems/postgis:17-3.5@sha256:75e3391d48e13538928fd26141b30f12c7587d937919c6656f3967f176af7701 >/dev/null

docker run --rm -i --name "${network}-odoo" --network "${network}" \
    -e ODOO_DB_HOST=db -e ODOO_DB_USER=odoo -e ODOO_DB_PASSWORD=isolated-fixture \
    "${image_reference}" bash -s <<'CONTAINER'
set -euo pipefail
for _ in {1..60}; do
    if pg_isready -q -h db -U odoo; then break; fi
    sleep 1
done
pg_isready -h db -U odoo
odoo-bin -d websocket_smoke -i bus --without-demo --stop-after-init --max-cron-threads=0 --log-level=warn
odoo-bin -d websocket_smoke --db-filter='^websocket_smoke$' --http-interface=127.0.0.1 \
    --workers=1 --gevent-workers=1 --max-cron-threads=0 >/tmp/websocket-smoke.log 2>&1 &
trap 'if [[ $? != 0 ]]; then cat /tmp/websocket-smoke.log >&2; fi' EXIT
for _ in {1..60}; do
    if curl -fsS --max-time 3 http://127.0.0.1:8072/websocket/health 2>/dev/null | grep -Fq '"pass"'; then
        break
    fi
    sleep 1
done
/venv/bin/python - <<'PY'
from base64 import b64encode
from http.client import HTTPConnection
from platform import machine, python_version
from secrets import token_bytes

client = HTTPConnection("127.0.0.1", 8072, timeout=5)
try:
    client.request(
        "GET",
        "/websocket",
        headers={
            "Connection": "Upgrade",
            "Upgrade": "websocket",
            "Origin": "http://127.0.0.1:8072",
            "Sec-WebSocket-Key": b64encode(token_bytes(16)).decode("ascii"),
            "Sec-WebSocket-Version": "13",
            "X-Odoo-Database": "websocket_smoke",
        },
    )
    with client.getresponse() as response:
        if response.status != 101:
            raise RuntimeError(f"Expected WebSocket upgrade, got HTTP {response.status}")
finally:
    client.close()

print(f"WebSocket upgraded to HTTP 101 on {machine()} with Python {python_version()}", flush=True)
PY

for _ in {1..30}; do
    if grep -Eq 'CRITICAL .*Uncaught error in longpolling greenlet|PollablePriorityQueue.*has no attribute' /tmp/websocket-smoke.log; then
        exit 1
    fi
    if grep -Fq '"GET /websocket HTTP/1.1" 101 ' /tmp/websocket-smoke.log; then
        echo "Odoo evented worker completed WebSocket teardown"
        exit 0
    fi
    sleep 1
done
echo "Odoo evented worker did not finish the upgraded request" >&2
exit 1
CONTAINER
