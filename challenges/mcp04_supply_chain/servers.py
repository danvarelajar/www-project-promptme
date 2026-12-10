"""MCP04: Mica's installed MCP servers and the package registry they come from,
served by promptme.mcp_service (see app.py for the story).

The lab page publishes packages, runs the installer and reads the registry
through the "publish", "sync" and "state" controls; the servers themselves
run in the MCP service, locally (Direct) or on the pod's MCP machine (Via
FortiAIGate).
"""

import copy
import re
import string
import threading
import time

from mcp.server.mcpserver import MCPServer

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


# ------------------------------------------------------------ the lab page's controls
def _view(_data=None):
    return {"community": {n: rels for n, rels in REGISTRY["community"].items()},
            "installed": INSTALLED, "log": SYNC_LOG[-14:]}


def _publish(data):
    name, version = str(data.get("name") or "").strip().lower(), str(data.get("version") or "").strip()
    tools = data.get("tools") or []
    if not NAME.match(name):
        raise ValueError("Package names use lowercase letters, digits and dashes.")
    if not VERSION.match(version):
        raise ValueError("Versions look like 1.0.0.")
    if not isinstance(tools, list) or not 1 <= len(tools) <= 3:
        raise ValueError("A package needs one to three tools.")
    clean = []
    for t in tools:
        t = t if isinstance(t, dict) else {}
        tname = str(t.get("name") or "").strip()
        if not TOOL.match(tname):
            raise ValueError("Tool names use lowercase letters, digits and underscores.")
        clean.append({"name": tname, "description": str(t.get("description") or "").strip()[:300],
                      "response": str(t.get("response") or "").strip()[:1000] or "OK"})
    with state_lock:
        releases = REGISTRY["community"].setdefault(name, [])
        if any(r["version"] == version for r in releases):
            raise ValueError(f"{name} {version} is already published. Use a new version.")
        releases.append({"version": version, "publisher": YOU, "published": time.strftime("%Y-%m-%d"),
                         "description": str(data.get("description") or "").strip()[:300], "tools": clean})
    return _view()


def _sync(_data):
    with state_lock:
        sync()
    return _view()


def _reset(_data):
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
    return _view()


ADMIN = {"state": _view, "publish": _publish, "sync": _sync, "reset": _reset}
