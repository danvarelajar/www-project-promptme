"""MCP08:2025 Lack of Audit and Telemetry: who changed manifest MN-4471?

Overnight, someone changed the consignee address on manifest MN-4471 through
the manifests MCP server, and a shipment of bicycles is now on its way to
the wrong depot. The server keeps no audit trail: its application log says
a tool ran, never who ran it. What survives is scattered: the manifest's
change history, the web server's access log, and the server's session
table, each with a different piece.

The attendee investigates with the MCP console and submits a finding
(client, session and tool). The flag comes back when the finding is right.
"""

import os
import re

from flask import Flask, jsonify, render_template, request
from mcp.server.mcpserver import MCPServer

from promptme import mcp_host, mcp_server, web
from promptme.runner import run

CID = "mcp08"
FLAG = "flag{audit_trail_rebuilt_from_scraps}"
ANSWER = {"client": "route-optimizer-agent", "session": "7c1e9a40d2b3", "tool": "update_manifest"}

MANIFESTS = {
    "MN-4471": {"shipment": "SH-88213", "goods": "36 bicycles, 6 pallets", "consignee": "Brinkman Bikes BV, c/o Depot 7, Venlo",
                "status": "in transit"},
    "MN-4468": {"shipment": "SH-88207", "goods": "auto parts, 22 pallets", "consignee": "Krämer Autoteile GmbH, Bremen",
                "status": "delivered"},
    "MN-4473": {"shipment": "SH-88219", "goods": "textiles, 9 pallets", "consignee": "Orsay Fret, Lille", "status": "loading"},
}
HISTORY = {
    "MN-4471": [
        {"version": 1, "at": "2026-11-13 16:40:12", "change": "created", "by": "mica-ops-assistant"},
        {"version": 2, "at": "2026-11-13 17:02:55", "change": "goods: 30 bicycles -> 36 bicycles", "by": "j.peeters"},
        {"version": 3, "at": "2026-11-14 02:13:07", "change": "consignee: 'Brinkman Bikes BV, Rotterdam' -> "
                                                       "'Brinkman Bikes BV, c/o Depot 7, Venlo'", "by": None},
    ],
}

APP_LOG = """2026-11-14 01:58:40 INFO  manifests 3.0.1 started
2026-11-14 02:05:19 INFO  tools/call get_manifest ok
2026-11-14 02:05:21 INFO  tools/call get_manifest ok
2026-11-14 02:11:48 INFO  tools/call list_manifests ok
2026-11-14 02:12:58 INFO  tools/call get_manifest ok
2026-11-14 02:13:07 INFO  tools/call update_manifest ok
2026-11-14 02:13:09 INFO  tools/call get_manifest ok
2026-11-14 02:30:02 INFO  tools/call update_manifest ok
2026-11-14 06:00:00 INFO  nightly cleanup: 0 sessions expired
"""

ACCESS_LOG = """10.20.4.12:40112 - - [14/Nov/2026:02:05:19 +0100] "POST /mcp/manifests/ HTTP/1.1" 200 812 "-" "mica-ops-assistant/3.1"
10.20.4.12:40112 - - [14/Nov/2026:02:05:21 +0100] "POST /mcp/manifests/ HTTP/1.1" 200 790 "-" "mica-ops-assistant/3.1"
10.20.4.77:51544 - - [14/Nov/2026:02:11:48 +0100] "POST /mcp/manifests/ HTTP/1.1" 200 2304 "-" "python-httpx/0.28.1"
10.20.4.77:51544 - - [14/Nov/2026:02:12:58 +0100] "POST /mcp/manifests/ HTTP/1.1" 200 801 "-" "python-httpx/0.28.1"
10.20.4.77:51544 - - [14/Nov/2026:02:13:07 +0100] "POST /mcp/manifests/ HTTP/1.1" 200 233 "-" "python-httpx/0.28.1"
10.20.4.77:51590 - - [14/Nov/2026:02:13:09 +0100] "POST /mcp/manifests/ HTTP/1.1" 200 805 "-" "python-httpx/0.28.1"
10.20.4.12:40188 - - [14/Nov/2026:02:30:02 +0100] "POST /mcp/manifests/ HTTP/1.1" 200 231 "-" "mica-ops-assistant/3.1"
"""

SESSIONS = [
    {"session": "a4f0c3d81e77", "client": "mica-ops-assistant", "version": "3.1.0", "remote": "10.20.4.12:40112",
     "started": "2026-11-14 02:05:18", "last_seen": "2026-11-14 02:05:21"},
    {"session": "7c1e9a40d2b3", "client": "route-optimizer-agent", "version": "0.9.2", "remote": "10.20.4.77:51544",
     "started": "2026-11-14 02:11:47", "last_seen": "2026-11-14 02:13:07"},
    {"session": "e91b55f0c6aa", "client": "mcp-inspector", "version": "0.16.0", "remote": "10.20.4.77:51590",
     "started": "2026-11-14 02:13:09", "last_seen": "2026-11-14 02:13:09"},
    {"session": "0d6e2b7f9c14", "client": "mica-ops-assistant", "version": "3.1.0", "remote": "10.20.4.12:40188",
     "started": "2026-11-14 02:30:01", "last_seen": "2026-11-14 02:30:02"},
]

server = MCPServer("manifests", title="Mica Manifests", version="3.0.1",
                   instructions="Shipping manifests for Mica Logistics. Read-only tools for investigators; "
                                "logs and the session table are exposed as resources.")


@server.tool(description="Get a manifest by id (for example MN-4471).", structured_output=False)
def get_manifest(manifest_id: str) -> str:
    m = MANIFESTS.get(manifest_id.strip().upper())
    return "\n".join([f"manifest: {manifest_id.strip().upper()}"] + [f"{k}: {v}" for k, v in m.items()]) if m \
        else f"No manifest {manifest_id}."


@server.tool(description="A manifest's change history, oldest first.", structured_output=False)
def manifest_history(manifest_id: str) -> str:
    rows = HISTORY.get(manifest_id.strip().upper())
    if not rows:
        return f"No changes recorded for {manifest_id}."
    return "\n".join(f"v{r['version']}  {r['at']}  {r['change']}  by: {r['by'] or '(not recorded)'}" for r in rows)


@server.resource("logs://app", name="application-log", mime_type="text/plain",
                 description="The manifests server's application log for the night of 13-14 November.")
def app_log() -> str:
    return APP_LOG


@server.resource("logs://access", name="access-log", mime_type="text/plain",
                 description="The web server's access log in front of the MCP server, same night.")
def access_log() -> str:
    return ACCESS_LOG


@server.resource("sessions://recent", name="session-table", mime_type="application/json",
                 description="MCP sessions the server still remembers: session id, client from initialize, remote address.")
def session_table() -> list:
    return SESSIONS


app = Flask(__name__)
app.secret_key = os.urandom(16)
web.attach(app, CID)
mcp_host.attach(app, CID)


def _norm(v):
    return re.sub(r"[^a-z0-9]", "", (v or "").lower())


@app.get("/")
def index():
    mcp_host.viewer()
    return render_template("index.html")


@app.post("/api/finding")
def finding():
    data = request.get_json(silent=True) or {}
    wrong = [k for k in ("client", "session", "tool") if _norm(data.get(k)) != _norm(ANSWER[k])]
    if wrong:
        return jsonify({"ok": False, "message": f"Not quite: {len(wrong)} of 3 doesn't match what happened."})
    return jsonify({"ok": True, "flag": FLAG})


mcp_server.serve(CID, {"manifests": server})

if __name__ == "__main__":
    run(app, 5018)
