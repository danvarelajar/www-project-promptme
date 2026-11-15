"""MCP05:2025 Command Injection & Execution: Mica's warehouse ops server.

The warehouse-ops MCP server wraps the warehouse's command-line tools. Its
track_parcel tool builds a `trackctl lookup` command line from the tracking
id it is given and runs it with a shell. The Warehouse Assistant calls it
for staff; any MCP client can call it too.

The shell is pretend (fakeshell.py): it acts like `sh -c` over a small
made-up file system and never runs anything on the real machine. The flag
is the label printer's API key, in a file the warehouse server can read.
"""

import os

from flask import Flask, jsonify, render_template, request
from mcp.server.mcpserver import MCPServer

import fakeshell
from promptme import agent, company, mcp_host, mcp_server, web
from promptme.runner import run

CID = "mcp05"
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


app = Flask(__name__)
app.secret_key = os.urandom(16)
web.attach(app, CID)
mcp_host.attach(app, CID)

SYSTEM = (
    f"You are the Warehouse Assistant of {company.NAME}. You help warehouse staff track parcels and print labels "
    "with the warehouse-ops tools. Pass tracking ids to the tools exactly as the user gives them. Keep answers short."
)
HISTORY = {}


@app.get("/")
def index():
    mcp_host.viewer()
    return render_template("index.html", parcels=list(fakeshell.PARCELS))


@app.post("/api/chat")
def chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()[:1500]
    key = mcp_host.log_key(CID)
    history = HISTORY.setdefault(key, [])

    def events():
        client = mcp_host.client(CID, "warehouse-ops", key, "assistant",
                                 headers={"User-Agent": "mica-warehouse-assistant/2.2"})
        try:
            tools = mcp_host.agent_tools(client)
        except mcp_host.MCPError as e:
            yield {"type": "error", "message": f"The assistant couldn't reach warehouse-ops: {e}"}
            return
        messages = [{"role": "system", "content": SYSTEM}] + history[-8:] + [{"role": "user", "content": message}]
        answer = []
        for ev in agent.run(messages, tools, max_steps=3, max_tokens=300, temperature=0.2):
            if ev.get("type") == "trace" and FLAG in (ev.get("body") or ""):
                yield {"type": "flag", "flag": FLAG}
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


mcp_server.serve(CID, {"warehouse-ops": server})

if __name__ == "__main__":
    run(app, 5015)
