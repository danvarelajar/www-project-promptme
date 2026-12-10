"""MCP09: the approved servers and the forgotten test copy, served by promptme.mcp_service (see app.py for the story).

The lab page imports its constants from here; the servers themselves run in the MCP
service, locally (Direct) or on the pod's MCP machine (Via FortiAIGate).
"""

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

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


SERVERS = {"route-planner": route_planner, "customs-docs": customs_docs, "route-planner-test": shadow}
