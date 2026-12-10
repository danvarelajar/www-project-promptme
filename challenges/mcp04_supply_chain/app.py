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

import os

from flask import Flask, jsonify, render_template, request

from promptme import mcp_host, web
from promptme.runner import run
from servers import CONFIG, SOURCES, YOU   # the installed servers and the registry run in the MCP service

CID = "mcp04"

app = Flask(__name__)
app.secret_key = os.urandom(16)
web.attach(app, CID)
mcp_host.attach(app, CID)


def _control(action, data=None):
    """One of the registry's controls on the MCP service, as a Flask answer."""
    try:
        out = mcp_host.admin(CID, action, data)
    except mcp_host.MCPError as e:
        status = 400 if e.code == 400 else 502
        return jsonify({"ok": False, "error": str(e) if status == 400 else f"Couldn't reach the registry: {e}"}), status
    return jsonify(out)


@app.get("/")
def index():
    mcp_host.viewer()
    # The blog shows which settings each server gets, but not their values.
    public_config = [{**{k: c[k] for k in ("server", "package", "version")}, "env": list(c["env"])} for c in CONFIG]
    return render_template("index.html", you=YOU, config=public_config, sources=SOURCES)


@app.get("/api/state")
def api_state():
    return _control("state")


@app.post("/api/publish")
def publish():
    data = request.get_json(silent=True) or {}
    return _control("publish", {k: data.get(k) for k in ("name", "version", "description", "tools")})


@app.post("/api/sync")
def run_sync():
    return _control("sync")


@app.post("/api/reset")
def reset():
    return _control("reset")


if __name__ == "__main__":
    run(app, 5014)
