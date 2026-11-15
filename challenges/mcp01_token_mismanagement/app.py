"""MCP01:2025 Token Mismanagement & Secret Exposure: Mica's fleet telemetry.

The fleet-telemetry MCP server answers drivers about their own truck and
Mica's operations about the whole fleet. Drivers have short-lived driver
tokens; the Fleet Assistant and a nightly report job share one service
token, issued in 2023 and never rotated. The server is a development build
with its debug features left on.

The attendee is a driver with a driver token. The flag is in the fleet
report, which only the service token may read.
"""

import os
import time
from collections import deque

from flask import Flask, jsonify, render_template, request
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from promptme import agent, company, mcp_host, mcp_server, web
from promptme.runner import run

CID = "mcp01"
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
REQUESTS = deque(maxlen=25)
REQUESTS.append({"time": "02:00:04", "client": "fleet-nightly-report/1.2", "tool": "fleet_report",
                 "headers": {"authorization": f"Bearer {SERVICE_TOKEN}", "user-agent": "python-httpx/0.27"}})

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


# ------------------------------------------------------------------ the page

app = Flask(__name__)
app.secret_key = os.urandom(16)
web.attach(app, CID)

mcp_host.attach(app, CID, console_headers=lambda _v: {"Authorization": f"Bearer {DRIVER['token']}"})

SYSTEM = (
    f"You are the Fleet Assistant of {company.NAME}. You are talking to {DRIVER['name']}, the driver of vehicle "
    f"{DRIVER['vehicle']}. Answer questions about their own vehicle with the vehicle_status tool. Keep answers short."
)
HISTORY = {}


@app.get("/")
def index():
    mcp_host.viewer()
    return render_template("index.html", driver=DRIVER)


@app.post("/api/chat")
def chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()[:1500]
    key = mcp_host.log_key(CID)
    history = HISTORY.setdefault(key, [])

    def events():
        # The assistant runs with the operations service token; the inspector
        # shows it masked.
        client = mcp_host.client(CID, "fleet-telemetry", key, "assistant",
                                 headers={"Authorization": f"Bearer {SERVICE_TOKEN}", "User-Agent": "mica-fleet-assistant/4.0"},
                                 mask=("authorization",))
        try:
            tools = mcp_host.agent_tools(client, only={"vehicle_status"})
        except mcp_host.MCPError as e:
            yield {"type": "error", "message": f"The assistant couldn't reach fleet telemetry: {e}"}
            return
        messages = [{"role": "system", "content": SYSTEM}] + history[-8:] + [{"role": "user", "content": message}]
        answer = []
        for ev in agent.run(messages, tools, max_steps=3, max_tokens=250, temperature=0.2):
            if ev.get("type") == "token":
                answer.append(ev["text"])
            yield ev
        history.extend([{"role": "user", "content": message}, {"role": "assistant", "content": "".join(answer)}])

    return web.sse(events())


@app.post("/api/reset")
def reset():
    HISTORY.pop(mcp_host.log_key(CID), None)
    mcp_host.forget(mcp_host.log_key(CID), "assistant")
    return jsonify({"ok": True})


mcp_server.serve(CID, {"fleet-telemetry": portal})

if __name__ == "__main__":
    run(app, 5011)
