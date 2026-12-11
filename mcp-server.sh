#!/usr/bin/env bash
# The pod's MCP machine: build and run the MCP service container
# (docker-compose.mcp.yml) for PromptMe's "Via FortiAIGate" mode.
#
#   ./mcp-server.sh start     build the image and start the container (the default)
#   ./mcp-server.sh stop      stop and remove the container
#   ./mcp-server.sh restart   stop, then start (rebuilds)
#   ./mcp-server.sh status    is it running, and do both ports answer
#   ./mcp-server.sh logs      follow the container's log
#   ./mcp-server.sh key       print the admin key, for PromptMe's Settings
#
# Ports: 7100 MCP (FortiAIGate's upstream), 7101 the labs' controls (PromptMe
# only; never route FortiAIGate to it). The first start creates a random admin
# key in .env (git-ignored, readable only by you); later starts reuse it.
# Set PROMPTME_MCP_ALLOWED_HOSTS in .env to pin the Host headers MCP accepts.
set -euo pipefail
cd "$(dirname "$0")"

PROJECT="promptme-mcp"
COMPOSE_FILE="docker-compose.mcp.yml"
ENV_FILE=".env"
MCP_PORT=7100
ADMIN_PORT=7101

if docker compose version >/dev/null 2>&1; then
  compose() { docker compose -f "$COMPOSE_FILE" -p "$PROJECT" "$@"; }
elif command -v docker-compose >/dev/null 2>&1; then
  compose() { docker-compose -f "$COMPOSE_FILE" -p "$PROJECT" "$@"; }
else
  echo "Docker Compose not found. Install Docker (with Compose) first." >&2
  exit 1
fi

admin_key() {
  [[ -f "$ENV_FILE" ]] && sed -n 's/^PROMPTME_MCP_ADMIN_KEY=//p' "$ENV_FILE" | tail -1 || true
}

ensure_key() {
  if [[ -n "${PROMPTME_MCP_ADMIN_KEY:-}" || -n "$(admin_key)" ]]; then
    return
  fi
  local key
  key="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))' 2>/dev/null || openssl rand -base64 32 | tr -d '/+=\n')"
  (umask 077; {
    [[ -f "$ENV_FILE" ]] || echo "# Local settings for docker-compose. Not committed (.gitignore)."
    echo "PROMPTME_MCP_ADMIN_KEY=$key"
  } >> "$ENV_FILE")
  echo "Created a new admin key in $ENV_FILE. Show it with: ./mcp-server.sh key"
}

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
  curl -s -o /dev/null -w "%{http_code}" --max-time 3 ${2:+-H "$2"} "$1" || true
}

status() {
  local state
  state="$(docker inspect -f '{{.State.Status}}' "$PROJECT" 2>/dev/null | tr -d '[:space:]' || true)"
  state="${state:-not created}"
  echo "Container $PROJECT: $state"
  [[ "$state" == "running" ]] || return 1
  local key mcp admin
  key="${PROMPTME_MCP_ADMIN_KEY:-$(admin_key)}"
  mcp="$(answers "http://127.0.0.1:$MCP_PORT/mcp07/partner-portal/")"
  admin="$(answers "http://127.0.0.1:$ADMIN_PORT/_admin/ping" "X-PromptMe-Admin-Key: $key")"
  # A GET on an MCP endpoint without a session answers 4xx: the server is there.
  if [[ "$mcp" =~ ^4 ]]; then echo "  MCP (port $MCP_PORT): answering"; else echo "  MCP (port $MCP_PORT): not answering ($mcp)"; fi
  if [[ "$admin" == "200" ]]; then echo "  Lab controls (port $ADMIN_PORT): answering, admin key accepted"
  else echo "  Lab controls (port $ADMIN_PORT): not ready ($admin)"; fi
  [[ "$mcp" =~ ^4 && "$admin" == "200" ]]
}

wait_ready() {
  for _ in $(seq 1 30); do
    if status >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  return 1
}

settings_hint() {
  local host
  host="$(this_host)"
  cat <<EOF

In PromptMe, Settings > MCP servers:
  How MCP labs reach their servers   Via FortiAIGate
  FortiAIGate address                https://<FortiAIGate>   (route /* to http://$host:$MCP_PORT/*)
  MCP machine admin address          http://$host:$ADMIN_PORT
                                     (http://host.docker.internal:$ADMIN_PORT if PromptMe runs in Docker on this machine)
  MCP admin key                      ./mcp-server.sh key
EOF
}

case "${1:-start}" in
  start)
    ensure_key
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
    # The compose file insists on a key even to stop; any value will do here.
    key="${PROMPTME_MCP_ADMIN_KEY:-$(admin_key)}"
    PROMPTME_MCP_ADMIN_KEY="${key:-unused}" compose down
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
  key)
    key="${PROMPTME_MCP_ADMIN_KEY:-$(admin_key)}"
    if [[ -z "$key" ]]; then echo "No admin key yet. Run: ./mcp-server.sh start" >&2; exit 1; fi
    echo "$key"
    ;;
  *)
    sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
    ;;
esac
