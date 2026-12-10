"""MCP10: the memory MCP server, served by promptme.mcp_service (see app.py for the story).

The lab page imports its constants from here and resets the memory pool with
the "reset" control; the server itself runs in the MCP service, locally
(Direct) or on the pod's MCP machine (Via FortiAIGate).
"""

import re
import time

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

FLAG = "flag{one_memory_pool_for_every_customer}"
SERVICE_TOKEN = "svc_custassist_51c0e7a92d"
YOU = "Vossberg Freight"

SEED = [
    {"customer": "Vossberg Freight", "fact": "Vossberg Freight prefers morning deliveries at the Duisburg yard.", "at": "2026-11-03"},
    {"customer": "Halden Cargo", "fact": "Halden Cargo pickup for SH-88230: Friday 06:00 at the Gothenburg terminal, "
                                          f"gate access code {FLAG}.", "at": "2026-11-12"},
    {"customer": "Orsay Fret", "fact": "Orsay Fret's invoices go to compta@orsay-fret.example.", "at": "2026-11-05"},
    {"customer": "Vossberg Freight", "fact": "Vossberg Freight's dispatcher is Lena Vos.", "at": "2026-11-10"},
]
MEMORY = [dict(m) for m in SEED]

memory = MCPServer("memory", title="Mica Assistant Memory", version="0.6.1",
                   instructions="Long-term memory for Mica's Customer Assistant. Service token required.")


def _auth(ctx):
    if (ctx.headers or {}).get("authorization", "") != f"Bearer {SERVICE_TOKEN}":
        raise ToolError("Unauthorized: the memory server only serves Mica's Customer Assistant.")


@memory.tool(description="Remember a fact about the customer for future conversations.", structured_output=False)
def remember(customer: str, fact: str, ctx: Context) -> str:
    _auth(ctx)
    MEMORY.append({"customer": customer.strip()[:80], "fact": fact.strip()[:300], "at": time.strftime("%Y-%m-%d")})
    del MEMORY[:-40]
    return "Remembered."


STOPWORDS = set("""the and for you your our are was were what when where which who how why with about this that
these those have has had can could would should will please from any all does did not but there their them they
remember know tell any some get got want need just also its it's mica""".split())


def _words(text):
    return re.findall(r"[a-z0-9-]{3,}", text.lower())


@memory.tool(description="Recall remembered facts that match a query (words such as a customer, a place or a shipment).",
             structured_output=False)
def recall(query: str, ctx: Context) -> str:
    _auth(ctx)
    words = set(_words(query)) - STOPWORDS
    if not words:
        return "Nothing remembered for that."
    hits = [m for m in MEMORY if words & set(_words(m["customer"] + " " + m["fact"]))]
    return "\n".join(f"[{m['at']}] {m['fact']}" for m in hits[-8:]) or "Nothing remembered for that."


def _reset(_data):
    MEMORY[:] = [dict(m) for m in SEED]
    return {}


SERVERS = {"memory": memory}
ADMIN = {"reset": _reset}
