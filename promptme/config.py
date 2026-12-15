"""Settings and challenge registry shared by the dashboard and every challenge.

Precedence for each setting: the saved settings file (written by the
dashboard's Settings; config/ollama_config.json, or PROMPTME_SETTINGS_PATH),
then the environment variable (OLLAMA_HOST, OLLAMA_API_KEY, PROMPTME_EMBED_HOST,
PROMPTME_EMBED_API_KEY, PROMPTME_MCP_GATEWAY, PROMPTME_MCP_GATEWAY_API_KEY,
PROMPTME_TRACKS, PROMPTME_DEBUG, PROMPTME_<ROLE>_MODEL), then defaults
(challenges.yaml for model names).

Chat and embeddings can use different endpoints. When no embedding endpoint
is set, embeddings go to the model endpoint with its API key.

MCP labs reach their servers in one of two modes (mcp_mode):
- "direct": the local copy of the MCP service inside this container,
  http://127.0.0.1:7100/<lab>/<server>/;
- "gateway": FortiAIGate. It has one MCP endpoint per server, used exactly
  as entered (mcp_endpoints: {"mcp07/partner-portal": "https://..."}), and
  forwards to the remote copy on the pod's MCP machine (mcp_remote). The labs' own
  controls go straight to mcp_remote (the admin port).
Env: PROMPTME_MCP_MODE, PROMPTME_MCP_GATEWAY_API_KEY,
PROMPTME_MCP_REMOTE.
"""

import json
import os
from functools import lru_cache

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY_PATH = os.path.join(ROOT, "challenges.yaml")
# PROMPTME_SETTINGS_PATH moves the saved settings (the container keeps them in
# its data volume so they survive rebuilds).
SETTINGS_PATH = os.getenv("PROMPTME_SETTINGS_PATH") or os.path.join(ROOT, "config", "ollama_config.json")
DATA_DIR = os.path.join(ROOT, "data")
LOG_DIR = os.path.join(ROOT, "logs")
RUN_DIR = os.path.join(ROOT, "run")

DEFAULT_HOST = "http://localhost:11434"
MODEL_ROLES = ("chat", "embed")
TRACKS = ("both", "core", "mcp")   # which workshop tracks the dashboard shows
MCP_MODES = ("direct", "gateway")


@lru_cache(maxsize=1)
def load_registry():
    with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    data.setdefault("models", {})
    data.setdefault("challenges", [])
    return data


def challenges():
    return load_registry()["challenges"]


def challenge(challenge_id):
    for c in challenges():
        if c["id"] == challenge_id:
            return c
    return None


def _read_settings_file():
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def normalize_host(host):
    """`host:port` or a bare host becomes a full URL. Plain http without a
    port gets Ollama's 11434; https without a port keeps 443, where a
    gateway or reverse proxy usually listens."""
    host = (host or "").strip()
    if not host:
        return DEFAULT_HOST
    if "://" not in host:
        host = "http://" + host
    if host.lower().startswith("http://") and ":" not in host.split("//", 1)[1].split("/", 1)[0]:
        scheme, rest = host.split("//", 1)
        hostpart, _, path = rest.partition("/")
        host = f"{scheme}//{hostpart}:11434" + (f"/{path}" if path else "")
    return host.rstrip("/")


def settings():
    """The effective settings, as a plain dict."""
    saved = _read_settings_file()
    defaults = load_registry()["models"]
    saved_models = saved.get("models") if isinstance(saved.get("models"), dict) else {}

    models = {}
    for role in MODEL_ROLES:
        env = (os.getenv(f"PROMPTME_{role.upper()}_MODEL") or "").strip()
        models[role] = (saved_models.get(role) or "").strip() or env or defaults.get(role, "")

    # What someone saved in the dashboard wins; environment variables are the
    # starting defaults (e.g. OLLAMA_HOST in docker-compose.yml).
    host = (saved.get("ollama_host") or "").strip() or (os.getenv("OLLAMA_HOST") or "").strip()
    api_key = (saved.get("api_key") or "").strip() if "api_key" in saved else (os.getenv("OLLAMA_API_KEY") or "").strip()
    # A blank saved embedding endpoint means "same as the model endpoint", so
    # saving it blank must override the environment too.
    embed_host = (saved.get("embed_host") or "").strip() if "embed_host" in saved else (os.getenv("PROMPTME_EMBED_HOST") or "").strip()
    embed_key = (saved.get("embed_api_key") or "").strip() if "embed_api_key" in saved else (os.getenv("PROMPTME_EMBED_API_KEY") or "").strip()
    endpoints = saved.get("mcp_endpoints") if isinstance(saved.get("mcp_endpoints"), dict) else {}
    mcp_key = (saved.get("mcp_gateway_api_key") or "").strip() if "mcp_gateway_api_key" in saved else (os.getenv("PROMPTME_MCP_GATEWAY_API_KEY") or "").strip()
    mcp_mode = (saved.get("mcp_mode") or os.getenv("PROMPTME_MCP_MODE") or "direct").strip().lower()
    mcp_remote = (saved.get("mcp_remote") or "").strip() if "mcp_remote" in saved else (os.getenv("PROMPTME_MCP_REMOTE") or "").strip()
    tracks = (saved.get("tracks") or os.getenv("PROMPTME_TRACKS") or "both").strip().lower()
    debug_env = os.getenv("PROMPTME_DEBUG")
    debug = bool(saved["debug_mode"]) if "debug_mode" in saved else bool(debug_env)

    return {
        "ollama_host": normalize_host(host),
        "api_key": api_key,
        # "" means embeddings use the model endpoint and its key.
        "embed_host": normalize_host(embed_host) if embed_host else "",
        "embed_api_key": embed_key,   # used only with a separate embedding endpoint
        "mcp_endpoints": {k: endpoint_url(v) for k, v in endpoints.items() if endpoint_url(v)},
        "mcp_gateway_api_key": mcp_key,
        "mcp_mode": mcp_mode if mcp_mode in MCP_MODES else "direct",
        "mcp_remote": normalize_url(mcp_remote),
        "tracks": tracks if tracks in TRACKS else "both",
        "debug_mode": debug,
        "models": models,
    }


def mcp_server_keys(unlisted=True):
    """Every MCP server as "<lab>/<server>". Unlisted ones (MCP09's shadow
    server) are included unless unlisted=False."""
    return [f"{c['id']}/{name}" for c in challenges() if c.get("track") == "mcp"
            for name in c.get("mcp_servers", []) + (c.get("mcp_unlisted_servers", []) if unlisted else [])]


def endpoint_url(url):
    """A FortiAIGate endpoint, kept exactly as entered (only https:// added
    when there's no scheme, and spaces trimmed)."""
    url = str(url or "").strip()
    if url and "://" not in url:
        url = "https://" + url
    return url


def normalize_url(url):
    """An MCP address as typed: add http:// when no scheme, drop the trailing /."""
    url = (url or "").strip()
    if not url:
        return ""
    if "://" not in url:
        url = "http://" + url
    return url.rstrip("/")


def save_settings(ollama_host=None, api_key=None, debug_mode=None, models=None,
                  embed_host=None, embed_api_key=None, mcp_endpoints=None, mcp_gateway_api_key=None,
                  mcp_mode=None, mcp_remote=None, tracks=None):
    """Update the saved settings file. Arguments left as None keep their value.
    An empty embed_host means embeddings use the model endpoint."""
    data = _read_settings_file()
    if ollama_host is not None:
        data["ollama_host"] = normalize_host(ollama_host)
    if api_key is not None:
        data["api_key"] = str(api_key).strip()
    if embed_host is not None:
        data["embed_host"] = normalize_host(embed_host) if str(embed_host).strip() else ""
    if embed_api_key is not None:
        data["embed_api_key"] = str(embed_api_key).strip()
    if mcp_endpoints is not None:
        data["mcp_endpoints"] = {str(k): endpoint_url(v) for k, v in mcp_endpoints.items() if endpoint_url(v)}
    data.pop("mcp_gateway", None)   # one address for all servers: replaced by mcp_endpoints
    if mcp_gateway_api_key is not None:
        data["mcp_gateway_api_key"] = str(mcp_gateway_api_key).strip()
    if mcp_mode is not None and mcp_mode in MCP_MODES:
        data["mcp_mode"] = mcp_mode
    if mcp_remote is not None:
        data["mcp_remote"] = normalize_url(mcp_remote)
    data.pop("mcp_admin_key", None)   # predefined now (promptme.mcp_service.admin_key)
    data.pop("mcp_overrides", None)
    if tracks is not None and tracks in TRACKS:
        data["tracks"] = tracks
    if debug_mode is not None:
        data["debug_mode"] = bool(debug_mode)
    if models is not None:
        current = data.get("models") if isinstance(data.get("models"), dict) else {}
        for role in MODEL_ROLES:
            if role in models and models[role] is not None:
                value = str(models[role]).strip()
                if value:
                    current[role] = value
                else:
                    current.pop(role, None)
        data["models"] = current
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    tmp = SETTINGS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, SETTINGS_PATH)
    return settings()
