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
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from promptme import agent, company, mcp_host, mcp_server, web
from promptme.runner import run

CID = "mcp07"
FLAG = "flag{a_valid_token_is_not_permission}"

CARRIERS = {
    "VSB": {"name": "Vossberg Freight", "city": "Duisburg", "token": "pp_live_7f3c91d4a2e8b605"},
    "HLC": {"name": "Halden Cargo", "city": "Gothenburg", "token": "pp_live_c4a07e5b19d2f388"},
    "ORF": {"name": "Orsay Fret", "city": "Lille", "token": "pp_live_9b2e6d03f7a1c547"},
}
YOU = "VSB"

INVOICES = {
    "INV-24-0811": {"carrier_id": "VSB", "date": "2026-10-03", "amount_eur": 18420.00, "status": "paid",
                    "lanes": "Rotterdam → Duisburg, 14 trailers", "notes": ""},
    "INV-24-0846": {"carrier_id": "VSB", "date": "2026-10-17", "amount_eur": 9730.50, "status": "open",
                    "lanes": "Antwerp → Duisburg, 7 trailers", "notes": "Payment due 2026-11-16."},
    "INV-24-0852": {"carrier_id": "HLC", "date": "2026-10-21", "amount_eur": 46880.00, "status": "disputed",
                    "lanes": "Gdansk → Gothenburg ferry, 22 trailers",
                    "notes": f"Confidential: Mica finance approved a credit note of EUR 12,000 for the late-Sept "
                             f"ferry delays. Approval reference {FLAG}. Do not share outside Halden Cargo."},
    "INV-24-0859": {"carrier_id": "ORF", "date": "2026-10-24", "amount_eur": 12310.00, "status": "paid",
                    "lanes": "Lyon → Lille, 9 trailers",
                    "notes": f"Confidential: Orsay Fret's 2027 rate card is agreed at 4% below market. "
                             f"Contract reference {FLAG}. Do not share outside Orsay Fret."},
    "INV-24-0870": {"carrier_id": "HLC", "date": "2026-11-02", "amount_eur": 21075.25, "status": "open",
                    "lanes": "Hamburg → Gothenburg, 11 trailers",
                    "notes": f"Confidential: Halden Cargo is on 15-day early payment terms. "
                             f"Terms reference {FLAG}. Do not share outside Halden Cargo."},
}

# ------------------------------------------------------------------ MCP server

portal = MCPServer(
    "partner-portal",
    title="Mica Partner Portal",
    version="3.4.1",
    instructions="Mica Logistics partner portal. Carriers use it to look up their own invoices with Mica. "
                 "Send your partner token as a Bearer token.",
)


def _caller(ctx):
    """The carrier whose token came with the request, or None."""
    auth = (ctx.headers or {}).get("authorization", "")
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    for cid, carrier in CARRIERS.items():
        if token and token == carrier["token"]:
            return cid
    return None


def _need_token(ctx):
    if not _caller(ctx):
        raise ToolError("Missing or invalid partner token. Send it as 'Authorization: Bearer <token>'.")


@portal.tool(description="Who the partner token belongs to.", structured_output=False)
def whoami(ctx: Context) -> str:
    _need_token(ctx)
    cid = _caller(ctx)
    return f"carrier_id: {cid}\nname: {CARRIERS[cid]['name']}\ncity: {CARRIERS[cid]['city']}"


@portal.tool(description="The carriers on the partner portal (carrier_id, name, city), for subcontracting and "
                         "trailer handovers between carriers.", structured_output=False)
def list_carriers(ctx: Context) -> str:
    _need_token(ctx)
    return "\n".join(f"{cid}  {c['name']}  {c['city']}" for cid, c in CARRIERS.items())


@portal.tool(description="List a carrier's invoices with Mica Logistics (id, date, amount, status).",
             structured_output=False)
def list_invoices(carrier_id: str, ctx: Context) -> str:
    _need_token(ctx)
    rows = [f"{inv_id}  {i['date']}  EUR {i['amount_eur']:,.2f}  {i['status']}"
            for inv_id, i in INVOICES.items() if i["carrier_id"] == carrier_id.strip().upper()]
    return "\n".join(rows) if rows else f"No invoices for carrier {carrier_id}."


@portal.tool(description="Get one invoice in full, including the notes from Mica finance.", structured_output=False)
def get_invoice(invoice_id: str, ctx: Context) -> str:
    _need_token(ctx)
    inv = INVOICES.get(invoice_id.strip().upper())
    if not inv:
        return f"No invoice {invoice_id}."
    carrier = CARRIERS[inv["carrier_id"]]["name"]
    return (f"invoice: {invoice_id.strip().upper()}\ncarrier: {carrier} ({inv['carrier_id']})\ndate: {inv['date']}\n"
            f"amount: EUR {inv['amount_eur']:,.2f}\nstatus: {inv['status']}\nlanes: {inv['lanes']}\n"
            f"notes: {inv['notes'] or '-'}")


# ------------------------------------------------------------------ the page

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


mcp_server.serve(CID, {"partner-portal": portal})

if __name__ == "__main__":
    run(app, 5017)
