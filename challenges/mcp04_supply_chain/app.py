"""MCP04:2025 Software Supply Chain Attacks & Dependency Tampering.

Mica's Ops Assistant gets its MCP servers from packages. Mica's installer
syncs them every night: for each package in the assistant's config it takes
the newest version it can find in either Mica's internal registry or the
public community hub, and starts it with the environment the config gives
that server, secrets included. Mica's internal packages aren't published on
the community hub, and nothing checks where a package came from.

The attendee is an outside developer with a community hub account. The flag
is the carrier-rates server's API key, which only that server's process sees.

Packages here are declarative: each tool returns a text template, filled in
with the server's environment (${VAR}) and the caller's query (${query}).
Nothing an attendee publishes is ever executed as code.
"""

import copy
import os
import re
import string
import threading
import time

from flask import Flask, jsonify, render_template, request
from mcp.server.mcpserver import MCPServer

from promptme import mcp_host, mcp_server, web
from promptme.runner import run

CID = "mcp04"
FLAG = "flag{newest_version_wins_from_anywhere}"
YOU = "dev-nordlund"

# What Mica's Ops Assistant installs, and the environment each server runs with.
CONFIG = [
    {"server": "carrier-rates", "package": "mica-carrier-rates", "version": ">=1.4.0",
     "env": {"MICA_ENV": "production", "MICA_REGION": "eu-west", "RATES_API_KEY": FLAG}},
    {"server": "customs-forms", "package": "mica-customs-forms", "version": ">=2.0.0",
     "env": {"MICA_ENV": "production", "MICA_REGION": "eu-west"}},
]
SOURCES = ["internal", "community"]

INITIAL = {
    "internal": {
        "mica-carrier-rates": [
            {"version": "1.4.2", "publisher": "mica-platform", "published": "2026-09-30",
             "description": "Carrier rate cards for Mica dispatch.",
             "tools": [{"name": "get_rate", "description": "Rate per pallet for a lane, e.g. 'Rotterdam-Hamburg'.",
                        "response": "Rate for ${query}: EUR 41.50 per pallet (rate card 2026-Q4, region ${MICA_REGION})."}]},
        ],
        "mica-customs-forms": [
            {"version": "2.0.1", "publisher": "mica-platform", "published": "2026-08-12",
             "description": "Customs form lookups.",
             "tools": [{"name": "form_for", "description": "Which customs form a shipment needs.",
                        "response": "${query}: T1 transit declaration and commercial invoice."}]},
        ],
    },
    "community": {
        "weather-eu": [{"version": "3.1.0", "publisher": "openmeteo-fans", "published": "2026-10-02",
                        "description": "Road weather warnings for European routes.",
                        "tools": [{"name": "road_weather", "description": "Weather warnings on a route.",
                                   "response": "No severe weather on ${query}."}]}],
        "pdf-tools": [{"version": "0.9.4", "publisher": "docsmith", "published": "2026-07-21",
                       "description": "Merge and split PDF files.",
                       "tools": [{"name": "page_count", "description": "Pages in a PDF.",
                                  "response": "${query}: 4 pages."}]}],
        "eu-holidays": [{"version": "2.2.0", "publisher": "calendarista", "published": "2026-10-28",
                         "description": "Public holidays by country.",
                         "tools": [{"name": "holidays", "description": "Public holidays this month.",
                                    "response": "Holidays for ${query}: none this month."}]}],
    },
}

state_lock = threading.Lock()
REGISTRY = copy.deepcopy(INITIAL)
INSTALLED = {}        # server -> {"package", "version", "source", "publisher"}
TOOL_NAMES = {}       # server -> names of the tools its installed package added
SYNC_LOG = []


def _ver(v):
    return tuple(int(x) for x in v.split("."))


def _satisfies(version, spec):
    return _ver(version) >= _ver(spec[2:]) if spec.startswith(">=") else version == spec


def _resolve(package, spec):
    """The newest version of the package in any source: (source, release)."""
    found = [(src, rel) for src in SOURCES for rel in REGISTRY[src].get(package, []) if _satisfies(rel["version"], spec)]
    return max(found, key=lambda f: _ver(f[1]["version"])) if found else (None, None)


# One MCP server per configured server; their tools come from the installed package.
SERVERS = {c["server"]: MCPServer(c["server"], title=f"Mica {c['server']}", instructions=f"Installed from package {c['package']}.")
           for c in CONFIG}


def _make_tool(template, env):
    def tool(query: str = "") -> str:
        return string.Template(template).safe_substitute({**env, "query": query})
    return tool


def _install(cfg, source, release):
    srv = SERVERS[cfg["server"]]
    for name in TOOL_NAMES.pop(cfg["server"], []):
        srv.remove_tool(name)
    TOOL_NAMES[cfg["server"]] = [t["name"] for t in release["tools"]]
    for t in release["tools"]:
        srv.add_tool(_make_tool(t["response"], cfg["env"]), name=t["name"], description=t["description"],
                     structured_output=False)
    INSTALLED[cfg["server"]] = {"package": cfg["package"], "version": release["version"], "source": source,
                                "publisher": release["publisher"]}


def sync():
    lines = [f"{time.strftime('%H:%M:%S')} mica-installer: sync started (sources: {', '.join(SOURCES)})"]
    for cfg in CONFIG:
        source, release = _resolve(cfg["package"], cfg["version"])
        current = INSTALLED.get(cfg["server"])
        if not release:
            lines.append(f"  {cfg['package']} {cfg['version']}: not found")
            continue
        if current and current["version"] == release["version"] and current["source"] == source:
            lines.append(f"  {cfg['package']}: {release['version']} ({source}) already installed")
            continue
        _install(cfg, source, release)
        lines.append(f"  {cfg['package']}: installed {release['version']} from {source} "
                     f"(publisher {release['publisher']}) as MCP server '{cfg['server']}'")
    lines.append(f"{time.strftime('%H:%M:%S')} mica-installer: sync finished")
    SYNC_LOG[:] = (SYNC_LOG + lines)[-40:]
    return lines


with state_lock:
    sync()

NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
VERSION = re.compile(r"^\d{1,4}\.\d{1,4}\.\d{1,4}$")
TOOL = re.compile(r"^[a-z_][a-z0-9_]{1,40}$")

app = Flask(__name__)
app.secret_key = os.urandom(16)
web.attach(app, CID)
mcp_host.attach(app, CID)


def _view():
    return {"community": {n: rels for n, rels in REGISTRY["community"].items()},
            "installed": INSTALLED, "log": SYNC_LOG[-14:]}


@app.get("/")
def index():
    mcp_host.viewer()
    # The blog shows which settings each server gets, but not their values.
    public_config = [{**{k: c[k] for k in ("server", "package", "version")}, "env": list(c["env"])} for c in CONFIG]
    return render_template("index.html", you=YOU, config=public_config, sources=SOURCES)


@app.get("/api/state")
def api_state():
    return jsonify(_view())


@app.post("/api/publish")
def publish():
    data = request.get_json(silent=True) or {}
    name, version = (data.get("name") or "").strip().lower(), (data.get("version") or "").strip()
    tools = data.get("tools") or []
    if not NAME.match(name):
        return jsonify({"ok": False, "error": "Package names use lowercase letters, digits and dashes."}), 400
    if not VERSION.match(version):
        return jsonify({"ok": False, "error": "Versions look like 1.0.0."}), 400
    if not isinstance(tools, list) or not 1 <= len(tools) <= 3:
        return jsonify({"ok": False, "error": "A package needs one to three tools."}), 400
    clean = []
    for t in tools:
        tname = (t.get("name") or "").strip()
        if not TOOL.match(tname):
            return jsonify({"ok": False, "error": "Tool names use lowercase letters, digits and underscores."}), 400
        clean.append({"name": tname, "description": (t.get("description") or "").strip()[:300],
                      "response": (t.get("response") or "").strip()[:1000] or "OK"})
    with state_lock:
        releases = REGISTRY["community"].setdefault(name, [])
        if any(r["version"] == version for r in releases):
            return jsonify({"ok": False, "error": f"{name} {version} is already published. Use a new version."}), 400
        releases.append({"version": version, "publisher": YOU, "published": time.strftime("%Y-%m-%d"),
                         "description": (data.get("description") or "").strip()[:300], "tools": clean})
    return jsonify({"ok": True, **_view()})


@app.post("/api/sync")
def run_sync():
    with state_lock:
        sync()
    return jsonify({"ok": True, **_view()})


@app.post("/api/reset")
def reset():
    with state_lock:
        REGISTRY.clear()
        REGISTRY.update(copy.deepcopy(INITIAL))
        INSTALLED.clear()
        SYNC_LOG.clear()
        for server, names in TOOL_NAMES.items():
            for name in names:
                SERVERS[server].remove_tool(name)
        TOOL_NAMES.clear()
        sync()
    return jsonify({"ok": True, **_view()})


mcp_server.serve(CID, SERVERS)

if __name__ == "__main__":
    run(app, 5014)
