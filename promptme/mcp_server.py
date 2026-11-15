"""Run a lab's MCP servers next to its Flask app.

    from mcp.server.mcpserver import MCPServer
    from promptme import mcp_server

    portal = MCPServer("partner-portal", instructions="...")
    @portal.tool(description="...", structured_output=False)
    def list_invoices(carrier_id: str) -> str: ...

    mcp_server.serve("mcp07", {"partner-portal": portal})

The servers use the official MCP Python SDK and the Streamable HTTP
transport. They listen on the lab's mcp_port (challenges.yaml) at
/mcp/<server>/, and the dashboard serves them at /c/<lab>/mcp/<server>/ so a
gateway in front of them needs no extra ports.

The SDK runs on ASGI and the labs on Flask, so the servers run under uvicorn
in a background thread of the lab's own process.
"""

import contextlib
import threading

import uvicorn
from starlette.applications import Starlette
from starlette.routing import Mount

from . import config


def serve(challenge_id, servers):
    """Start the lab's MCP servers in a background thread. Returns at once."""
    ch = config.challenge(challenge_id)
    port = ch["mcp_port"]
    # Mounted apps don't run their own lifespan, so run every server's
    # session manager here. streamable_http_app() must come first: it
    # creates the session manager.
    routes = [Mount(f"/mcp/{name}", app=srv.streamable_http_app(streamable_http_path="/"))
              for name, srv in servers.items()]

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async with contextlib.AsyncExitStack() as stack:
            for srv in servers.values():
                await stack.enter_async_context(srv.session_manager.run())
            yield

    app = Starlette(routes=routes, lifespan=lifespan)
    # 0.0.0.0 like the Flask app, so a facilitator can reach it directly too.
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="warning"))
    threading.Thread(target=server.run, name=f"{challenge_id}-mcp", daemon=True).start()
    return server
