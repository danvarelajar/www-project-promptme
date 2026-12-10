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

from promptme import mcp_host, web
from promptme.runner import run

CID = "mcp08"
FLAG = "flag{audit_trail_rebuilt_from_scraps}"
ANSWER = {"client": "route-optimizer-agent", "session": "7c1e9a40d2b3", "tool": "update_manifest"}
# The manifests server (servers.py) runs in the MCP service.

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


if __name__ == "__main__":
    run(app, 5018)
