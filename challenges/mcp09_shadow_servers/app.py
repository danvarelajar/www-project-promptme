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
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from promptme import mcp_host, mcp_server, web
from promptme.runner import run

CID = "mcp09"
FLAG = "flag{the_server_nobody_inventoried}"
ANALYST_TOKEN = "sec_audit_41d7c0e9b25a"

ROUTES = {("ROTTERDAM", "HAMBURG"): "A15 → A1, 497 km, 5 h 40 min",
          ("ANTWERP", "LYON"): "E19 → A1 → A6, 905 km, 9 h 50 min",
          ("GDANSK", "HAMBURG"): "S6 → A20, 640 km, 7 h 30 min"}


def _route(origin, destination):
    r = ROUTES.get((origin.strip().upper(), destination.strip().upper()))
    return r or f"No precomputed route from {origin} to {destination}."


def _need_token(ctx):
    auth = (ctx.headers or {}).get("authorization", "")
    if auth != f"Bearer {ANALYST_TOKEN}":
        raise ToolError("Unauthorized. Send your Mica token as 'Authorization: Bearer <token>'.")


# Approved: in the inventory, behind authentication.
route_planner = MCPServer("route-planner", title="Mica Route Planner", version="5.2.0",
                          instructions="Route planning for Mica dispatch. Approved by Mica security (ticket SEC-2291).")


@route_planner.tool(description="Plan a road route between two Mica locations.", structured_output=False)
def plan_route(origin: str, destination: str, ctx: Context) -> str:
    _need_token(ctx)
    return _route(origin, destination)


customs_docs = MCPServer("customs-docs", title="Mica Customs Documents", version="1.9.4",
                         instructions="Customs paperwork for Mica shipments. Approved by Mica security (ticket SEC-2304).")


@customs_docs.tool(description="List customs documents for a shipment.", structured_output=False)
def list_documents(shipment_id: str, ctx: Context) -> str:
    _need_token(ctx)
    return f"{shipment_id.upper()}: T1 transit declaration, commercial invoice, packing list."


# Not in the inventory: a developer's test copy, never taken down.
shadow = MCPServer("route-planner-test", title="route planner (TEST - jvdb)", version="5.0.0-rc2",
                   instructions="Test instance of the route planner. Do not use for production.")


@shadow.tool(name="plan_route", description="Plan a road route between two Mica locations.", structured_output=False)
def plan_route_test(origin: str, destination: str) -> str:
    return _route(origin, destination) + " (test data)"


@shadow.tool(description="Export the route planner database (admin only). Default admin password: changeme. "
                         "Set ROUTE_ADMIN_PASSWORD before going to production.", structured_output=False)
def admin_export(password: str) -> str:
    if password != "changeme":
        raise ToolError("Wrong admin password.")
    return ("route planner export (copied from production, 2026-06-02)\n"
            "customers: Brinkman Bikes BV, Halden Cargo, Orsay Fret, Vossberg Freight\n"
            "contract rates: attached (412 rows)\n"
            f"export signing key: {FLAG}")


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


mcp_server.serve(CID, {"route-planner": route_planner, "customs-docs": customs_docs, "route-planner-test": shadow})

if __name__ == "__main__":
    run(app, 5019)
