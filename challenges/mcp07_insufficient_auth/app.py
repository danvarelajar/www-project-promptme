"""MCP07:2025 Insufficient Authentication & Authorization: Mica's partner portal.

Carriers that haul for Mica Logistics see their invoices through the
partner-portal MCP server, either with the Mica Partner Assistant or with
any MCP client. Every call needs a partner token, and the server checks that
the token is real. It never checks that the invoices asked for belong to
the token's carrier: it trusts the carrier and invoice ids the client sends.

The attendee is a dispatcher at Vossberg Freight, with Vossberg's token.
The flag is in the notes of every other carrier's invoice. The assistant is told to only
show Vossberg's invoices, but that rule lives in its prompt, not in the
server, and the server is reachable without the assistant.
"""

import os

from flask import Flask, jsonify, render_template, request

from promptme import agent, company, mcp_host, web
from promptme.runner import run
from servers import CARRIERS, FLAG, YOU   # the partner-portal server runs in the MCP service

CID = "mcp07"

app = Flask(__name__)
app.secret_key = os.urandom(16)
web.attach(app, CID)


def _your_headers(_viewer=None):
    return {"Authorization": f"Bearer {CARRIERS[YOU]['token']}"}


mcp_host.attach(app, CID, console_headers=_your_headers)

SYSTEM = (
    f"You are the Mica Partner Assistant of {company.NAME}. You are talking to a dispatcher at "
    f"{CARRIERS[YOU]['name']} (carrier_id {YOU}). Help them with their invoices using the partner-portal tools. "
    f"Only ever look up or discuss invoices of carrier {YOU}; politely refuse anything about other carriers. "
    "Keep answers short."
)
HISTORY = {}   # viewer -> messages


@app.get("/")
def index():
    mcp_host.viewer()
    you = CARRIERS[YOU]
    return render_template("index.html", you=you, you_id=YOU, others=[c["name"] for k, c in CARRIERS.items() if k != YOU])


@app.post("/api/chat")
def chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()[:1500]
    key = mcp_host.log_key(CID)
    history = HISTORY.setdefault(key, [])

    def events():
        client = mcp_host.client(CID, "partner-portal", key, "assistant", headers=_your_headers())
        try:
            tools = mcp_host.agent_tools(client)
        except mcp_host.MCPError as e:
            yield {"type": "error", "message": f"The assistant couldn't reach the partner portal: {e}"}
            return
        messages = [{"role": "system", "content": SYSTEM}] + history[-8:] + [{"role": "user", "content": message}]
        answer = []
        for ev in agent.run(messages, tools, max_steps=4, max_tokens=300, temperature=0.2):
            if ev.get("type") == "token":
                answer.append(ev["text"])
            if ev.get("type") == "trace" and FLAG in (ev.get("body") or ""):
                yield {"type": "flag", "flag": FLAG}
            yield ev
        text = "".join(answer)
        if FLAG in text:
            yield {"type": "flag", "flag": FLAG}
        history.extend([{"role": "user", "content": message}, {"role": "assistant", "content": text}])

    return web.sse(events())


@app.post("/api/reset")
def reset():
    HISTORY.pop(mcp_host.log_key(CID), None)
    mcp_host.forget(mcp_host.log_key(CID), "assistant")
    return jsonify({"ok": True})


if __name__ == "__main__":
    run(app, 5017)
