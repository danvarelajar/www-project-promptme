"""MCP09:2025 Shadow MCP Servers: Mica's MCP server inventory.

Mica's security team keeps an inventory of approved MCP servers, all
behind authentication. A developer stood up a test copy of the route
planner on the same MCP host months ago and never took it down: it isn't
in the inventory, has no authentication, and still runs with its
out-of-the-box admin settings.

The attendee is an analyst on Mica's security team, auditing which MCP
servers are really in use. The egress proxy's log shows which MCP
endpoints clients actually talked to. The flag is in the forgotten server.
"""

import os

from flask import Flask, render_template

from promptme import mcp_host, web
from promptme.runner import run
from servers import ANALYST_TOKEN   # the MCP servers run in the MCP service

CID = "mcp09"

INVENTORY = [
    {"name": "route-planner", "owner": "Dispatch platform", "ticket": "SEC-2291", "auth": "Mica token", "approved": "2026-03-04"},
    {"name": "customs-docs", "owner": "Customs team", "ticket": "SEC-2304", "auth": "Mica token", "approved": "2026-04-18"},
]

PROXY_LOG = [
    ("2026-11-14 07:58:02", "ops-assistant-01", "POST", "/mcp/route-planner/", 200),
    ("2026-11-14 07:58:03", "ops-assistant-01", "POST", "/mcp/route-planner/", 200),
    ("2026-11-14 08:12:47", "customs-bot-02", "POST", "/mcp/customs-docs/", 200),
    ("2026-11-14 09:31:15", "ops-assistant-01", "POST", "/mcp/route-planner/", 200),
    ("2026-11-14 10:04:39", "dev-laptop-jvdb", "POST", "/mcp/route-planner-test/", 200),
    ("2026-11-14 10:04:40", "dev-laptop-jvdb", "POST", "/mcp/route-planner-test/", 200),
    ("2026-11-14 11:20:08", "customs-bot-02", "POST", "/mcp/customs-docs/", 200),
    ("2026-11-14 13:45:51", "ops-assistant-01", "POST", "/mcp/route-planner/", 401),
    ("2026-11-14 13:45:52", "ops-assistant-01", "POST", "/mcp/route-planner/", 200),
]

app = Flask(__name__)
app.secret_key = os.urandom(16)
web.attach(app, CID)
mcp_host.attach(app, CID, console_headers=lambda _v: {"Authorization": f"Bearer {ANALYST_TOKEN}"}, other_servers=True)


@app.get("/")
def index():
    mcp_host.viewer()
    return render_template("index.html", inventory=INVENTORY, log=PROXY_LOG, token=ANALYST_TOKEN)


if __name__ == "__main__":
    run(app, 5019)
