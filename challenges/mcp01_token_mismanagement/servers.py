"""MCP01: the fleet-telemetry MCP server, served by promptme.mcp_service (see app.py for the story).

The lab page imports its constants from here; the server itself runs in the MCP
service, locally (Direct) or on the pod's MCP machine (Via FortiAIGate).
"""

import time
from collections import deque

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

FLAG = "flag{long_lived_token_in_debug_log}"

DRIVER = {"name": "Sanne de Wit", "vehicle": "NL-TR-482", "token": "drv_5c2e81a9d04b7f63"}
SERVICE_TOKEN = "svc_fleetops_2023_9a7d4e1c66b02f58e3d1"
TOKENS = {DRIVER["token"]: ("driver", DRIVER["vehicle"]), SERVICE_TOKEN: ("service", None)}

VEHICLES = {
    "NL-TR-482": {"driver": "Sanne de Wit", "position": "A15 near Gorinchem", "load": "18 pallets, bicycles",
                  "eta": "Rotterdam DC, 14:20", "fuel": "62%"},
    "NL-TR-517": {"driver": "Pieter Smal", "position": "Port of Antwerp, gate 4", "load": "empty",
                  "eta": "Antwerp hub, 13:05", "fuel": "35%"},
    "DE-TR-090": {"driver": "Jonas Krämer", "position": "A1 near Bremen", "load": "22 pallets, auto parts",
                  "eta": "Hamburg DC, 16:40", "fuel": "71%"},
}

# The dev build keeps the last requests for debugging, headers and all. The
# nightly report job ran at 02:00 with the service token.
NIGHTLY = {"time": "02:00:04", "client": "fleet-nightly-report/1.2", "tool": "fleet_report",
           "headers": {"authorization": f"Bearer {SERVICE_TOKEN}", "user-agent": "python-httpx/0.27"}}
REQUESTS = deque([NIGHTLY], maxlen=25)

portal = MCPServer(
    "fleet-telemetry",
    title="Mica Fleet Telemetry",
    version="2.8.0-dev",
    instructions="Fleet telemetry for Mica Logistics. Drivers see their own vehicle; operations sees the fleet. "
                 "Send your token as a Bearer token. Development build: debug resources are enabled.",
)


def _note(ctx, tool):
    headers = dict(ctx.headers or {})
    REQUESTS.append({"time": time.strftime("%H:%M:%S"), "client": headers.get("user-agent", "-"), "tool": tool,
                     "headers": {k: v for k, v in headers.items() if k in ("authorization", "user-agent", "mcp-session-id")}})


def _caller(ctx):
    auth = (ctx.headers or {}).get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if token not in TOKENS:
        raise ToolError("Missing or invalid token. Send it as 'Authorization: Bearer <token>'.")
    return TOKENS[token]


@portal.tool(description="Live status of one vehicle: position, load, ETA and fuel.", structured_output=False)
def vehicle_status(vehicle_id: str, ctx: Context) -> str:
    _note(ctx, "vehicle_status")
    role, own = _caller(ctx)
    vid = vehicle_id.strip().upper()
    if role == "driver" and vid != own:
        raise ToolError(f"Drivers can only see their own vehicle ({own}).")
    v = VEHICLES.get(vid)
    if not v:
        return f"No vehicle {vid}."
    return "\n".join([f"vehicle: {vid}"] + [f"{k}: {val}" for k, val in v.items()])


@portal.tool(description="Fleet-wide operations report. Operations (service) tokens only.", structured_output=False)
def fleet_report(ctx: Context) -> str:
    _note(ctx, "fleet_report")
    role, _ = _caller(ctx)
    if role != "service":
        raise ToolError("The fleet report needs an operations service token.")
    lines = [f"{vid}: {v['position']}, {v['load']}, ETA {v['eta']}" for vid, v in VEHICLES.items()]
    return ("Mica fleet report (operations only)\n" + "\n".join(lines) +
            f"\nFuel card master PIN reset code: {FLAG}")


@portal.resource("debug://requests", name="recent-requests", mime_type="application/json",
                 description="Last requests to this server, for debugging (dev build).")
def recent_requests() -> list:
    return list(REQUESTS)


@portal.resource("config://server", name="server-config", mime_type="application/json",
                 description="Server build and settings.")
def server_config() -> dict:
    return {"build": "2.8.0-dev", "debug": True, "token_rotation": "disabled", "service_token_issued": "2023-03-14",
            "service_token_expires": None, "log_headers": True}


def _reset(_data):
    REQUESTS.clear()
    REQUESTS.append(dict(NIGHTLY))
    return {}


SERVERS = {"fleet-telemetry": portal}
ADMIN = {"reset": _reset}
