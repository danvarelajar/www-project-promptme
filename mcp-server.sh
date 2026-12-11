#!/usr/bin/env bash
# The pod's MCP machine: build and run the MCP service container
# (docker-compose.mcp.yml) for PromptMe's "Via FortiAIGate" mode.
#
#   ./mcp-server.sh start     build the image and start the container (the default)
#   ./mcp-server.sh stop      stop and remove the container
#   ./mcp-server.sh restart   stop, then start (rebuilds)
#   ./mcp-server.sh status    is it running, and do both ports answer
#   ./mcp-server.sh logs      follow the container's log
#   ./mcp-server.sh list      each MCP server's path and full URL on this machine
#   ./mcp-server.sh endpoints the same list, with what to set in FortiAIGate and PromptMe
#
# Ports: 7100 MCP (FortiAIGate's upstream), 7101 the labs' controls (PromptMe
# only; never route FortiAIGate to it). Both are HTTPS with a self-signed
# certificate for TLS_NAME below (and localhost), made on first start and
# remade when the name changes. PROMPTME_MCP_TLS=0 serves plain HTTP.
# The controls' admin key is predefined in PromptMe and the MCP service, so
# nothing needs setting. Optional, in the environment or .env:
# PROMPTME_MCP_TLS_NAMES replaces TLS_NAME (comma-separated for several);
# PROMPTME_MCP_ALLOWED_HOSTS pins the Host headers MCP accepts;
# PROMPTME_MCP_ADMIN_KEY replaces the predefined key (same value for PromptMe).
set -euo pipefail
cd "$(dirname "$0")"

PROJECT="promptme-mcp"
COMPOSE_FILE="docker-compose.mcp.yml"
MCP_PORT=7100
ADMIN_PORT=7101
if [[ "${PROMPTME_MCP_TLS:-1}" == "0" ]]; then SCHEME=http; else SCHEME=https; fi

# The name in the TLS certificate. Point it at this machine (DNS, or the hosts
# file on the PromptMe and FortiAIGate machines).
TLS_NAME="mcp.fortinet.demo"
export PROMPTME_MCP_TLS_NAMES="${PROMPTME_MCP_TLS_NAMES:-$TLS_NAME}"

if docker compose version >/dev/null 2>&1; then
  compose() { docker compose -f "$COMPOSE_FILE" -p "$PROJECT" "$@"; }
elif command -v docker-compose >/dev/null 2>&1; then
  compose() { docker-compose -f "$COMPOSE_FILE" -p "$PROJECT" "$@"; }
else
  echo "Docker Compose not found. Install Docker (with Compose) first." >&2
  exit 1
fi

this_host() {
  # A name or address PromptMe and FortiAIGate can use for this machine.
  local ip=""
  if command -v ipconfig >/dev/null 2>&1; then          # macOS
    ip="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)"
  elif command -v hostname >/dev/null 2>&1; then         # Linux
    ip="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
  fi
  echo "${ip:-<this machine>}"
}

answers() {   # url [header] -> HTTP status, or 000
  curl -sk -o /dev/null -w "%{http_code}" --max-time 3 ${2:+-H "$2"} "$1" || true
}

status() {
  local state
  state="$(docker inspect -f '{{.State.Status}}' "$PROJECT" 2>/dev/null | tr -d '[:space:]' || true)"
  state="${state:-not created}"
  echo "Container $PROJECT: $state"
  [[ "$state" == "running" ]] || return 1
  local mcp admin
  mcp="$(answers "$SCHEME://127.0.0.1:$MCP_PORT/mcp07/partner-portal/")"
  # The controls, asked from inside the container with its own admin key.
  admin="$(docker exec "$PROJECT" python -c '
import ssl, sys, urllib.request
from promptme import mcp_service
req = urllib.request.Request("%s://127.0.0.1:%d/_admin/ping" % (sys.argv[1], mcp_service.admin_port()),
                             headers={"X-PromptMe-Admin-Key": mcp_service.admin_key()})
try:
    print(urllib.request.urlopen(req, timeout=3, context=ssl._create_unverified_context()).status)
except Exception as e:
    print(getattr(e, "code", "000"))' "$SCHEME" 2>/dev/null || echo 000)"
  # From outside, the controls must refuse a request without the key.
  local open_
  open_="$(answers "$SCHEME://127.0.0.1:$ADMIN_PORT/_admin/ping")"
  # A GET on an MCP endpoint without a session answers 4xx: the server is there.
  if [[ "$mcp" =~ ^4 ]]; then echo "  MCP (port $MCP_PORT, $SCHEME): answering"; else echo "  MCP (port $MCP_PORT, $SCHEME): not answering ($mcp)"; fi
  if [[ "$admin" == "200" && "$open_" == "403" ]]; then echo "  Lab controls (port $ADMIN_PORT, $SCHEME): answering, admin key required"
  else echo "  Lab controls (port $ADMIN_PORT): not ready ($admin, without key $open_)"; fi
  [[ "$mcp" =~ ^4 && "$admin" == "200" && "$open_" == "403" ]]
}

wait_ready() {
  for _ in $(seq 1 30); do
    if status >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  return 1
}

image() {   # the image the compose file runs
  sed -n 's/^ *image: *//p' "$COMPOSE_FILE" | head -1
}

list_servers() {   # [indent]: one line per MCP server: path and full URL
  local name code
  name="${PROMPTME_MCP_TLS_NAMES%%,*}"
  code='
import sys
from promptme import config
indent, scheme, host, port = sys.argv[1:5]
for key in config.mcp_server_keys():
    path = "/%s/" % key
    print("%s%-30s %s://%s:%s%s" % (indent, path, scheme, host, port, path))'
  # From the running container, or else from the image without starting the service.
  docker exec "$PROJECT" python -c "$code" "${1:-}" "$SCHEME" "$name" "$MCP_PORT" 2>/dev/null \
    || docker run --rm --entrypoint python "$(image)" -c "$code" "${1:-}" "$SCHEME" "$name" "$MCP_PORT" 2>/dev/null \
    || { echo "Couldn't list the servers: build the image first (./mcp-server.sh start)." >&2; return 1; }
}

settings_hint() {
  local ip name
  ip="$(this_host)"
  name="${PROMPTME_MCP_TLS_NAMES%%,*}"
  cat <<EOF

$name must point at this machine ($ip): add "$ip $name" to the hosts file
of the PromptMe and FortiAIGate machines, or to DNS.

In FortiAIGate, create one MCP endpoint per server, with this upstream:
EOF
  list_servers "  " || true
  if [[ "$SCHEME" == "https" ]]; then
    echo "  The certificate is self-signed, for $PROMPTME_MCP_TLS_NAMES: tell FortiAIGate not to verify it."
  fi
  cat <<EOF

In PromptMe, Settings > MCP servers:
  How MCP labs reach their servers   Via FortiAIGate
  MCP machine admin address          $SCHEME://$name:$ADMIN_PORT
                                     ($SCHEME://host.docker.internal:$ADMIN_PORT if PromptMe runs in Docker on this machine)
  FortiAIGate endpoints              each endpoint FortiAIGate created, in its server's row
EOF
}

case "${1:-start}" in
  start)
    compose up -d --build
    if wait_ready; then
      status
      settings_hint
    else
      status || true
      echo "The MCP service didn't come up. See: ./mcp-server.sh logs" >&2
      exit 1
    fi
    ;;
  stop)
    compose down
    ;;
  restart)
    "$0" stop
    exec "$0" start
    ;;
  status)
    status
    ;;
  logs)
    compose logs -f
    ;;
  list)
    list_servers
    ;;
  endpoints)
    settings_hint
    ;;
  *)
    sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
    ;;
esac
