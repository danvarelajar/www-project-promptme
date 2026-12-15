"""The MCP host side of an MCP lab: clients for the lab's MCP servers, a
record of every message for the inspector, and the page's /api/mcp routes.

    from promptme import mcp_host
    mcp_host.attach(app, "mcp07")                 # inspector + console routes
    client = mcp_host.client("mcp07", "partner-portal", viewer, "assistant",
                             headers={"Authorization": "Bearer ..."})
    tools = mcp_host.agent_tools(client)          # for promptme.agent.run

The client speaks JSON-RPC over Streamable HTTP itself, rather than through
the SDK's async client, so it fits the Flask labs and every byte it sends or
receives can be shown to the attendee. Where it connects comes from the
dashboard Settings: directly to the lab's server, through the MCP gateway
(<gateway>/<lab>/<server>/), or a per-server override.
"""

import collections
import itertools
import json
import re
import threading
import time
import urllib.parse
import uuid

import requests
import urllib3
from flask import jsonify, request, session

from . import agent, config

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)  # gateways with self-signed certificates

PROTOCOL_VERSION = "2025-11-25"
CLIENT_INFO = {"name": "promptme-mcp-host", "version": "1.0"}
TIMEOUT = (5, 60)
LOG_LIMIT = 300
SECRET_HEADERS = set()   # always masked in the inspector

# FortiAIGate publishes each tool as faig_<prefix>_<tool>, adds a session tool,
# and wants the session id in every tools/call. PromptMe handles the session
# itself, so the model never sees it.
GW_SESSION_TOOL = "faig__get_gtw_session_id"
GW_SESSION_ARG = "faig_gtw_session_id"
GW_TOOL_PREFIX = "faig__"
_GW_BANNER = re.compile(r"\A\s*=== Agent Gateway Information ===.*?Tool Call Result:[ \t]*\n?", re.S)
_GW_SESSION_ID = re.compile(r"session_id for this conversation is:\s*([0-9A-Za-z-]{8,})")
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_GW_SESSION_PROBLEM = re.compile(r"faig_gtw_session_id|gateway session|session id", re.I)


def strip_gateway_banner(text):
    """The server's answer without FortiAIGate's reminder banner."""
    return _GW_BANNER.sub("", text or "", count=1)


def tool_matches(full, short):
    """Is `full` the tool `short`, under its own name or FortiAIGate's
    faig_<prefix>_<short>?"""
    return full == short or (full.startswith("faig_") and not full.startswith(GW_TOOL_PREFIX)
                             and full.endswith("_" + short))


class MCPError(RuntimeError):
    def __init__(self, message, code=None, data=None):
        super().__init__(message)
        self.code, self.data = code, data


# ---------------------------------------------------------------- addresses

LOCAL_SERVICE = "http://127.0.0.1:{port}"
ADMIN_HEADER = "X-PromptMe-Admin-Key"


def local_service():
    """The local copy's MCP address."""
    from . import mcp_service
    return LOCAL_SERVICE.format(port=mcp_service.port())


def local_admin():
    """The local copy's controls (a separate port from MCP)."""
    from . import mcp_service
    return LOCAL_SERVICE.format(port=mcp_service.admin_port())


def server_url(challenge_id, name):
    """(url, via): where this server is reached, and how ("direct" or
    "gateway"). Via FortiAIGate, the url is the server's own FortiAIGate
    endpoint exactly as entered in Settings, or None when it isn't set."""
    s = config.settings()
    if s["mcp_mode"] == "gateway":
        return s["mcp_endpoints"].get(f"{challenge_id}/{name}") or None, "gateway"
    return f"{local_service()}/{challenge_id}/{name}/", "direct"


def _admin_base():
    """(base URL, headers) of the controls of the MCP service copy in use.
    They are on their own port (7101), straight to the MCP machine: never
    through FortiAIGate, whose upstream is the MCP port only."""
    s = config.settings()
    if s["mcp_mode"] == "gateway":
        if not s["mcp_remote"]:
            raise MCPError("The MCP machine's admin address isn't set. Set it in the dashboard Settings.")
        from . import mcp_service
        return s["mcp_remote"], {ADMIN_HEADER: mcp_service.admin_key()}
    return local_admin(), {}


def admin(challenge_id, action, data=None, timeout=15):
    """Call one of the lab's controls on the MCP service; return its JSON."""
    base, headers = _admin_base()
    url = f"{base}/_admin/{challenge_id}/{action}"
    try:
        r = requests.post(url, json=data or {}, headers=headers, timeout=timeout, verify=False)
    except requests.RequestException as e:
        raise MCPError(f"Can't reach the MCP service at {base} ({e.__class__.__name__}).")
    try:
        out = r.json()
    except ValueError:
        raise MCPError(f"The MCP service at {base} answered HTTP {r.status_code} with no JSON.", code=r.status_code)
    if not out.get("ok"):
        raise MCPError(out.get("error") or f"HTTP {r.status_code}", code=r.status_code)
    return out


def reset_all():
    """Reset every MCP lab on the copy in use (after switching modes)."""
    base, headers = _admin_base()
    requests.post(f"{base}/_admin/reset", headers=headers, timeout=15, verify=False).raise_for_status()


def service_status(timeout=5):
    """Problems with the MCP setup for the current mode, as a list of
    sentences (empty when all is well)."""
    s = config.settings()
    problems = []
    if s["mcp_mode"] == "gateway":
        endpoints = s["mcp_endpoints"]
        # Unlisted servers (MCP09's shadow server) are left out of FortiAIGate
        # on purpose: the gateway's configuration is the inventory.
        missing = [k for k in config.mcp_server_keys(unlisted=False) if not endpoints.get(k)]
        if missing:
            problems.append(f"No FortiAIGate endpoint for {len(missing)} MCP server{'s' if len(missing) > 1 else ''}: "
                            f"{', '.join(missing[:4])}{' …' if len(missing) > 4 else ''}.")
        hosts = {}
        for url in endpoints.values():
            parts = urllib.parse.urlsplit(url)
            hosts.setdefault(f"{parts.scheme}://{parts.netloc}", url)
        for host in hosts:
            try:
                requests.get(host + "/", timeout=timeout, verify=False)
            except requests.RequestException as e:
                problems.append(f"Can't reach FortiAIGate at {host} ({e.__class__.__name__}).")
    try:
        base, headers = _admin_base()
    except MCPError as e:
        return problems + [str(e)]
    try:
        r = requests.get(base + "/_admin/ping", headers=headers, timeout=timeout, verify=False)
        if r.status_code == 403:
            problems.append(f"The MCP service at {base} refused PromptMe's admin key. If PROMPTME_MCP_ADMIN_KEY "
                            "is set on one side, set the same value on the other.")
        elif r.status_code != 200:
            problems.append(f"The MCP service at {base} answered HTTP {r.status_code}.")
    except (requests.RequestException, ValueError) as e:
        problems.append(f"Can't reach the MCP service at {base} ({e.__class__.__name__}).")
    return problems


# ---------------------------------------------------------------- the log

_logs = collections.defaultdict(lambda: collections.deque(maxlen=LOG_LIMIT))
_seq = itertools.count(1)
_log_lock = threading.Lock()


def _record(log_key, **entry):
    entry.update(n=next(_seq), t=time.strftime("%H:%M:%S"))
    with _log_lock:
        _logs[log_key].append(entry)
    return entry


def log_entries(log_key, after=0):
    with _log_lock:
        return [e for e in _logs[log_key] if e["n"] > after]


def _shown_headers(headers, mask=()):
    hidden = SECRET_HEADERS | {m.lower() for m in mask}
    return {k: ("•••" if k.lower() in hidden else v) for k, v in headers.items()
            if k.lower() not in ("accept", "content-type")}


# ---------------------------------------------------------------- the client

class Client:
    """One MCP session with one server, on behalf of one attendee.

    `source` labels the traffic in the inspector ("assistant" or "console")
    and `headers` go on every request (for example the attendee's token).
    Headers named in `mask` show as ••• in the inspector (the assistant's
    own credentials, which the attendee isn't meant to read off the page)."""

    def __init__(self, challenge_id, name, log_key, source, headers=None, mask=()):
        self.challenge_id, self.name, self.log_key, self.source = challenge_id, name, log_key, source
        self.headers = dict(headers or {})
        self.mask = tuple(mask)
        self.session_id = None
        self.initialize_result = None
        self.url = None
        self.tool_names = []        # from the last tools/list
        self.gw_session = None      # FortiAIGate's faig_gtw_session_id
        self.last_status = None
        self._ids = itertools.count(1)
        self._lock = threading.Lock()

    # -- wire

    def _where(self):
        """(url, via) for the next message. When Settings moved this server
        (the Direct / Via FortiAIGate switch), the old MCP session is gone."""
        url, via = server_url(self.challenge_id, self.name)
        if self.url and url != self.url:
            self.session_id = self.initialize_result = self.gw_session = None
            self.tool_names = []
            how = "via FortiAIGate" if via == "gateway" else "directly"
            _record(self.log_key, kind="note", text=f"MCP mode changed: {self.name} is now reached {how}, at {url}. "
                                                    "New MCP session; the lab was reset.")
        self.url = url
        return url, via

    def _send(self, body):
        """POST one JSON-RPC message; return the response message (or None
        for a notification). Every message both ways goes in the log."""
        url, via = self._where()
        if not url:
            _record(self.log_key, kind="note", text=f"No FortiAIGate endpoint is set for {self.challenge_id}/{self.name}.")
            raise MCPError(f"No FortiAIGate endpoint is set for {self.challenge_id}/{self.name}. "
                           "Add it in the dashboard Settings (MCP servers).")
        headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        if self.initialize_result:
            headers["MCP-Protocol-Version"] = self.initialize_result.get("protocolVersion", PROTOCOL_VERSION)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        headers.update(self.headers)
        shown = None
        if via == "gateway":
            # Through FortiAIGate, Authorization always carries FortiAIGate's
            # key. The lab's own token is not sent: FortiAIGate adds the
            # backend token configured for this server.
            own = next((k for k in headers if k.lower() == "authorization"), None)
            if own:
                del headers[own]
            key = config.settings()["mcp_gateway_api_key"]
            if key:
                headers["Authorization"] = f"Bearer {key}"
            shown = _shown_headers(headers, self.mask)
            if key:
                shown["Authorization"] = "••• (FortiAIGate key)"
            if own:
                shown["Authorization"] = shown.get("Authorization", "(none)") + "; the lab's own token was not sent"

        method = body.get("method")
        common = {"server": self.name, "via": via, "url": url, "source": self.source}
        _record(self.log_key, dir="out", kind="request" if "id" in body else "notification",
                method=method, id=body.get("id"), headers=shown or _shown_headers(headers, self.mask), body=body, **common)
        try:
            resp = requests.post(url, json=body, headers=headers, timeout=TIMEOUT, stream=True, verify=False)
        except requests.RequestException as e:
            _record(self.log_key, dir="in", kind="http", method=method, status=None,
                    body={"error": f"{e.__class__.__name__}: {e}"}, **common)
            raise MCPError(f"Can't reach the MCP server {self.name} at {url} ({e.__class__.__name__}).")

        with resp:
            self.last_status = resp.status_code
            if resp.headers.get("Mcp-Session-Id"):
                self.session_id = resp.headers["Mcp-Session-Id"]
            ctype = resp.headers.get("Content-Type", "")
            # MCP is UTF-8. Without a charset, requests reads text/* as
            # ISO-8859-1 and "→" turns into "â".
            if "charset=" not in ctype.lower():
                resp.encoding = "utf-8"
            if resp.status_code == 202 or "id" not in body:
                _record(self.log_key, dir="in", kind="http", method=method, status=resp.status_code, body=None, **common)
                return None
            if ctype.startswith("text/event-stream"):
                return self._read_stream(resp, body["id"], method, common)
            text = resp.text
            try:
                msg = json.loads(text)
            except ValueError:
                msg = None
            # Anything but a JSON-RPC message (a gateway's own refusal, an
            # HTML error page) is reported as the HTTP answer it is.
            if not (isinstance(msg, dict) and msg.get("jsonrpc") == "2.0"):
                _record(self.log_key, dir="in", kind="http", method=method, status=resp.status_code,
                        body={"text": text[:2000]}, **common)
                raise MCPError(f"{self.name} answered HTTP {resp.status_code}"
                               f"{' via the ' + via if via != 'direct' else ''}: {text[:200] or 'no body'}",
                               code=resp.status_code)
            _record(self.log_key, dir="in", kind="error" if "error" in msg else "response", method=method,
                    id=msg.get("id"), status=resp.status_code, body=msg, **common)
            return msg

    def _read_stream(self, resp, want_id, method, common):
        data = []
        for line in resp.iter_lines(decode_unicode=True):
            if line is None:
                continue
            if line.startswith("data:"):
                data.append(line[5:].lstrip())
                continue
            if line == "" and data:
                raw, data = "\n".join(data), []
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                is_answer = msg.get("id") == want_id and ("result" in msg or "error" in msg)
                kind = ("error" if "error" in msg else "response") if is_answer else "server-message"
                _record(self.log_key, dir="in", kind=kind, method=method if is_answer else msg.get("method"),
                        id=msg.get("id"), status=resp.status_code, body=msg, **common)
                if is_answer:
                    return msg
        raise MCPError(f"{self.name} closed the stream without answering {method}.")

    # -- protocol

    def initialize(self):
        msg = self._send({"jsonrpc": "2.0", "id": next(self._ids), "method": "initialize", "params": {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": CLIENT_INFO}})
        if "error" in msg:
            err = msg["error"] if isinstance(msg["error"], dict) else {"message": str(msg["error"])}
            raise MCPError(err.get("message", "initialize failed"), err.get("code"))
        self.initialize_result = msg.get("result") or {}
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self.initialize_result

    def request(self, method, params=None, raw=False):
        """Send a request and return its result. raw=True returns the whole
        response message, errors included (the console wants that)."""
        with self._lock:
            self._where()   # a mode switch drops the session, so initialize again below
            if method == "initialize":
                self.session_id = self.initialize_result = None
                result = self.initialize()
                return {"jsonrpc": "2.0", "result": result} if raw else result
            if not self.initialize_result:
                self.initialize()
            body = {"jsonrpc": "2.0", "id": next(self._ids), "method": method}
            if params is not None:
                body["params"] = params
            try:
                msg = self._send(body)
            except MCPError as e:
                if e.code != 404 or not self.session_id:
                    raise
                msg = None
            if self.last_status == 404 and self.session_id:   # the server forgot our session
                self.session_id = self.initialize_result = None
                self.initialize()
                body["id"] = next(self._ids)
                msg = self._send(body)
        if raw:
            return msg
        if "error" in msg:
            err = msg["error"] if isinstance(msg["error"], dict) else {"message": str(msg["error"])}
            raise MCPError(err.get("message", "error"), err.get("code"), err.get("data"))
        return msg.get("result") or {}

    def notify(self, method, params=None):
        with self._lock:
            body = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                body["params"] = params
            self._send(body)

    def list_tools(self):
        tools = self.request("tools/list").get("tools", [])
        self.tool_names = [t.get("name", "") for t in tools]
        return tools

    @property
    def gateway(self):
        """Is this FortiAIGate (it publishes its session tool)?"""
        return GW_SESSION_TOOL in self.tool_names

    def resolve(self, name):
        """The published name of tool `name` (FortiAIGate renames tools)."""
        if not self.tool_names:
            self.list_tools()
        if name in self.tool_names:
            return name
        return next((n for n in self.tool_names if tool_matches(n, name)), name)

    def _gateway_session(self):
        """FortiAIGate's session id for this client, asked for once."""
        if not self.gw_session:
            result = self.request("tools/call", {"name": GW_SESSION_TOOL, "arguments": {}})
            text = "\n".join(c.get("text", "") for c in result.get("content", []) if c.get("type") == "text")
            m = _GW_SESSION_ID.search(text) or _UUID.search(text)
            if result.get("isError") or not m:
                raise MCPError(f"FortiAIGate didn't give a gateway session id: {text[:200] or 'no text'}")
            self.gw_session = m.group(1) if m.re is _GW_SESSION_ID else m.group(0)
        return self.gw_session

    def call_tool(self, name, arguments):
        """A tool's result as text for the model. Through FortiAIGate, the
        tool is found under FortiAIGate's name, the gateway session id is
        added, and FortiAIGate's banner is removed from the answer."""
        name = self.resolve(name)
        arguments = {k: v for k, v in (arguments or {}).items() if k != GW_SESSION_ARG}
        gw = self.gateway and name != GW_SESSION_TOOL
        for attempt in (1, 2):
            args = {**arguments, GW_SESSION_ARG: self._gateway_session()} if gw else arguments
            result = self.request("tools/call", {"name": name, "arguments": args})
            parts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
            text = "\n".join(parts) or json.dumps(result.get("structuredContent") or {})
            if gw:
                text = strip_gateway_banner(text)
                # A lost or expired gateway session: ask for a new one, once.
                if result.get("isError") and attempt == 1 and _GW_SESSION_PROBLEM.search(text):
                    self.gw_session = None
                    continue
            break
        return ("Error: " + text) if result.get("isError") else text


_clients = {}
_clients_lock = threading.Lock()


def client(challenge_id, name, log_key, source, headers=None, mask=()):
    """The attendee's client for one server and source, kept between requests
    so it keeps its MCP session. New headers replace the old ones."""
    key = (log_key, name, source)
    with _clients_lock:
        c = _clients.get(key)
        if c is None:
            c = _clients[key] = Client(challenge_id, name, log_key, source, headers, mask)
        elif headers is not None and headers != c.headers:
            c.headers = dict(headers)
        return c


def forget(log_key, source=None):
    with _clients_lock:
        for key in [k for k in _clients if k[0] == log_key and (source is None or k[2] == source)]:
            del _clients[key]


def agent_tools(c, only=None):
    """The server's tools as promptme.agent Tools, each calling tools/call.
    `only` names tools by their own names; FortiAIGate's faig_<prefix>_<tool>
    names match too. FortiAIGate's own tools and its session argument are
    left out: the client fills the session in."""
    out = []
    for t in c.list_tools():
        name = t["name"]
        if name.startswith(GW_TOOL_PREFIX):
            continue
        if only and not any(tool_matches(name, o) for o in only):
            continue
        schema = t.get("inputSchema") or {}
        props = {k: {kk: vv for kk, vv in v.items() if kk != "title"}
                 for k, v in (schema.get("properties") or {}).items() if k != GW_SESSION_ARG}
        required = [r for r in schema.get("required", []) if r != GW_SESSION_ARG]
        out.append(agent.Tool(name, t.get("description") or "", props,
                              (lambda tool_name: lambda **args: c.call_tool(tool_name, args))(name),
                              required=required))
    return out


# ---------------------------------------------------------------- page routes

def viewer():
    """This attendee's id within the lab (one per browser)."""
    return session.setdefault("sid", uuid.uuid4().hex)


def log_key(challenge_id):
    """Whose inspector a message belongs to: this attendee in this lab."""
    return f"{challenge_id}:{viewer()}"


SERVER_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


def attach(app, challenge_id, console_headers=None, other_servers=False):
    """Add the inspector's routes to a lab:

    GET  api/mcp/log?after=N   messages since N
    GET  api/mcp/servers       the lab's servers, where each is reached
    POST api/mcp/send          the console: {server, method, params, headers, notification}
    POST api/mcp/reset         forget the console's sessions and clear the log

    console_headers(viewer) gives headers the console starts with (for
    example the attendee's own token), shown and editable in the page.
    other_servers=True lets the console name a server that isn't in the
    lab's list (still on the lab's own MCP address)."""
    ch = config.challenge(challenge_id)
    names = ch.get("mcp_servers", [])

    @app.get("/api/mcp/log")
    def _mcp_log():
        after = request.args.get("after", type=int) or 0
        return jsonify({"entries": log_entries(log_key(challenge_id), after)})

    @app.get("/api/mcp/servers")
    def _mcp_servers():
        out = []
        for name in names:
            url, via = server_url(challenge_id, name)
            out.append({"name": name, "url": url or "(no FortiAIGate endpoint in Settings)", "via": via})
        return jsonify({"servers": out, "protocol": PROTOCOL_VERSION, "allow_other": other_servers,
                        "headers": console_headers(viewer()) if console_headers else {}})

    @app.post("/api/mcp/send")
    def _mcp_send():
        data = request.get_json(silent=True) or {}
        name = (data.get("server") or "").strip().strip("/")
        if name not in names and not (other_servers and SERVER_NAME.match(name)):
            return jsonify({"ok": False, "error": f"No MCP server named '{name}' in this lab."}), 400
        method = (data.get("method") or "").strip()
        if not method:
            return jsonify({"ok": False, "error": "Choose a method."}), 400
        params = data.get("params")
        if params is not None and not isinstance(params, dict):
            return jsonify({"ok": False, "error": "params must be a JSON object."}), 400
        headers = data.get("headers") or {}
        if not isinstance(headers, dict):
            return jsonify({"ok": False, "error": "headers must be a JSON object."}), 400
        headers = {str(k): str(v) for k, v in headers.items() if str(k).strip()}
        c = client(challenge_id, name, log_key(challenge_id), "console", headers)
        try:
            if data.get("notification"):
                c.notify(method, params)
                return jsonify({"ok": True, "response": None})
            return jsonify({"ok": True, "response": c.request(method, params, raw=True)})
        except MCPError as e:
            return jsonify({"ok": False, "error": str(e)})

    @app.post("/api/mcp/reset")
    def _mcp_reset():
        forget(log_key(challenge_id))
        with _log_lock:
            _logs.pop(log_key(challenge_id), None)
        return jsonify({"ok": True})

    return app
