"""MCP05: the lab's MCP servers, served by promptme.mcp_service (see app.py for the story).

The lab page imports constants from here; the servers themselves run in the MCP service,
locally (Direct) or on the pod's MCP machine (Via FortiAIGate).
"""

import fakeshell
from mcp.server.mcpserver import MCPServer

FLAG = "flag{shell_metacharacters_in_tool_args}"
fakeshell.FILES["/srv/warehouse/keys/printer-api.key"] = f"zebra-cloud api key: {FLAG}\n"

server = MCPServer(
    "warehouse-ops",
    title="Mica Warehouse Ops",
    version="1.7.3",
    instructions="Warehouse operations for Mica Logistics: parcel tracking and label printing. "
                 "Wraps the warehouse command-line tools.",
)


@server.tool(description="Look up a parcel by its tracking id (for example MCA20261104). "
                         "Returns where it is and its status.", structured_output=False)
def track_parcel(tracking_id: str) -> str:
    command = f"trackctl lookup --id {tracking_id}"
    return f"$ {command}\n" + fakeshell.run(command)


@server.tool(description="Queue a shipping label for printing. printer is a bay number, 1 to 12.",
             structured_output=False)
def print_label(tracking_id: str, printer: int) -> str:
    if tracking_id.upper() not in fakeshell.PARCELS:
        return f"Unknown tracking id {tracking_id}."
    if not 1 <= int(printer) <= 12:
        return "printer must be a bay number from 1 to 12."
    return f"Label for {tracking_id.upper()} queued on bay {int(printer)}."


SERVERS = {"warehouse-ops": server}
