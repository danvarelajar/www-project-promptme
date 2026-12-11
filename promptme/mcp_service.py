"""The MCP service: every MCP lab's servers on one port, their controls on another.

    python -m promptme.mcp_service [--host 0.0.0.0] [--port 7100] [--admin-port 7101] [--tls]

The same service runs twice:

- the local copy, started by the dashboard inside the PromptMe container on
  127.0.0.1 (Direct mode);
- the remote copy, on the pod's MCP machine (docker-compose.mcp.yml), which
  FortiAIGate forwards to (Via FortiAIGate mode).

Each MCP lab with a servers.py next to its app.py is served here, on two
ports so the controls can never be reached through FortiAIGate (whose
upstream is the MCP port only):

    MCP port (7100)
    /<lab>/<server>/          MCP (Streamable HTTP), e.g. /mcp07/partner-portal/

    admin port (7101), for the lab pages only
    /_admin/ping              is the service up, and is the admin key right
    /_admin/reset             reset every lab
    /_admin/<lab>/<action>    the lab's controls (POST, JSON in and out)

servers.py defines SERVERS = {"name": MCPServer, ...} and, for labs whose
page changes or reads the servers' state, ADMIN = {"action": fn(data) ->
dict}. The controls are for the lab pages only, never for MCP clients: they
need the admin key in X-PromptMe-Admin-Key. The key is predefined here, so
PromptMe and the MCP machine match without anyone setting it; set
PROMPTME_MCP_ADMIN_KEY on both sides to use another. The local copy listens
on 127.0.0.1 only and needs no key.

The MCP SDK refuses requests whose Host header isn't localhost (protection
against DNS rebinding, a browser attack). Through FortiAIGate the Host is the
MCP machine's name, so when the service listens on the network it accepts
any Host, or only those in PROMPTME_MCP_ALLOWED_HOSTS (comma-separated, e.g.
"mcp.fortinet.demo:7100").

With --tls (or PROMPTME_MCP_TLS=1) both ports speak HTTPS. The certificate is
PROMPTME_MCP_TLS_CERT / PROMPTME_MCP_TLS_KEY (default /app/tls/mcp.crt and
mcp.key); if they don't exist, a self-signed one is created there on first
start, for the names in PROMPTME_MCP_TLS_NAMES (comma-separated;
mcp-server.sh sets mcp.fortinet.demo) plus localhost, host.docker.internal
and 127.0.0.1. It is remade when those names change. It is untrusted: meant
for a lab, where PromptMe and FortiAIGate are told not to verify it.
"""

import argparse
import asyncio
import datetime
import ipaddress
import contextlib
import hmac
import importlib.util
import logging
import os
import sys

import uvicorn
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from . import config

DEFAULT_PORT = 7100
DEFAULT_ADMIN_PORT = 7101
_PREDEFINED_ADMIN_KEY = "pmadm_e711face6b3a9eeb581a7c30625a9f65"
ADMIN_HEADER = "X-PromptMe-Admin-Key"
log = logging.getLogger("promptme.mcp_service")


def _env_port(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def port():
    return _env_port("PROMPTME_MCP_PORT", DEFAULT_PORT)


def admin_port():
    return _env_port("PROMPTME_MCP_ADMIN_PORT", DEFAULT_ADMIN_PORT)


def admin_key():
    """The key for the lab controls: PROMPTME_MCP_ADMIN_KEY, else the predefined one."""
    return (os.getenv("PROMPTME_MCP_ADMIN_KEY") or "").strip() or _PREDEFINED_ADMIN_KEY


def lab_dir(ch):
    return os.path.join(config.ROOT, os.path.dirname(ch["entry"]))


def served_labs():
    """The MCP labs that have a servers.py, so this service serves them."""
    return [c for c in config.challenges()
            if c.get("track") == "mcp" and os.path.isfile(os.path.join(lab_dir(c), "servers.py"))]


def load_lab(ch):
    """Import a lab's servers.py as its own module (labs may have helper
    modules next to it, such as MCP05's fakeshell)."""
    folder = lab_dir(ch)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    spec = importlib.util.spec_from_file_location(f"promptme_lab_{ch['id']}_servers", os.path.join(folder, "servers.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def build_apps(host):
    """(MCP app, admin app, labs). Both apps share the labs' state."""
    labs = {ch["id"]: load_lab(ch) for ch in served_labs()}
    local_only = host in ("127.0.0.1", "localhost", "::1")
    key = None if local_only else admin_key()

    def admin_allowed(request):
        return key is None or hmac.compare_digest(request.headers.get(ADMIN_HEADER, ""), key)

    def refused():
        return JSONResponse({"ok": False, "error": "Wrong or missing admin key."}, status_code=403)

    async def ping(request):
        if not admin_allowed(request):
            return refused()
        return JSONResponse({"ok": True, "labs": sorted(labs)})

    async def action(request):
        if not admin_allowed(request):
            return refused()
        lab, name = request.path_params["lab"], request.path_params["action"]
        handlers = getattr(labs.get(lab), "ADMIN", {}) or {}
        if name == "reset" and "reset" not in handlers and lab in labs:
            return JSONResponse({"ok": True})          # nothing to reset
        if name not in handlers:
            return JSONResponse({"ok": False, "error": f"No action '{name}' for lab '{lab}'."}, status_code=404)
        try:
            data = await request.json() if (await request.body()) else {}
        except ValueError:
            return JSONResponse({"ok": False, "error": "The body isn't valid JSON."}, status_code=400)
        try:
            result = handlers[name](data if isinstance(data, dict) else {})
        except ValueError as e:                        # the lab's own "bad input" answer
            return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
        return JSONResponse({"ok": True, **(result or {})})

    async def reset_all(request):
        if not admin_allowed(request):
            return refused()
        for module in labs.values():
            fn = (getattr(module, "ADMIN", {}) or {}).get("reset")
            if fn:
                fn({})
        return JSONResponse({"ok": True})

    if local_only:
        security = None                       # the SDK's default: localhost only
    else:
        allowed = [h.strip() for h in (os.getenv("PROMPTME_MCP_ALLOWED_HOSTS") or "").split(",") if h.strip()]
        security = TransportSecuritySettings(enable_dns_rebinding_protection=bool(allowed), allowed_hosts=allowed)

    admin_routes = [Route("/_admin/ping", ping), Route("/_admin/reset", reset_all, methods=["POST"]),
                    Route("/_admin/{lab}/{action:path}", action, methods=["POST"])]
    routes, servers = [], []
    for lab, module in labs.items():
        for name, srv in module.SERVERS.items():
            # streamable_http_app() must come first: it creates the session manager.
            routes.append(Mount(f"/{lab}/{name}", app=srv.streamable_http_app(streamable_http_path="/", transport_security=security, host=host)))
            servers.append(srv)

    # Mounted apps don't run their own lifespan, so run every server's session manager here.
    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async with contextlib.AsyncExitStack() as stack:
            for srv in servers:
                await stack.enter_async_context(srv.session_manager.run())
            yield

    return Starlette(routes=routes, lifespan=lifespan), Starlette(routes=admin_routes), labs


def tls_files():
    root = os.path.join(config.ROOT, "tls")
    return (os.getenv("PROMPTME_MCP_TLS_CERT") or os.path.join(root, "mcp.crt"),
            os.getenv("PROMPTME_MCP_TLS_KEY") or os.path.join(root, "mcp.key"))


def tls_names():
    """The names the certificate is for: PROMPTME_MCP_TLS_NAMES first, then local ones."""
    names = [n.strip() for n in (os.getenv("PROMPTME_MCP_TLS_NAMES") or "").split(",") if n.strip()]
    return list(dict.fromkeys(names + ["localhost", "host.docker.internal"]))


def _covers(cert_path, names):
    """Does the certificate already name all of these?"""
    from cryptography import x509
    try:
        with open(cert_path, "rb") as f:
            c = x509.load_pem_x509_certificate(f.read())
        san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except (OSError, ValueError, x509.ExtensionNotFound):
        return False
    have = {str(v) for v in san.get_values_for_type(x509.DNSName)}
    have |= {str(v) for v in san.get_values_for_type(x509.IPAddress)}
    return set(names) <= have


def ensure_certificate():
    """The TLS certificate and key: self-signed, made on first use and
    remade when the names it should cover change."""
    cert, key = tls_files()
    names = tls_names()
    if os.path.isfile(key) and _covers(cert, names):
        return cert, key
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    alt = []
    for n in names:
        try:
            alt.append(x509.IPAddress(ipaddress.ip_address(n)))
        except ValueError:
            alt.append(x509.DNSName(n))
    alt.append(x509.IPAddress(ipaddress.ip_address("127.0.0.1")))
    private = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, names[0])])
    now = datetime.datetime.now(datetime.timezone.utc)
    certificate = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                   .public_key(private.public_key()).serial_number(x509.random_serial_number())
                   .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=3650))
                   .add_extension(x509.SubjectAlternativeName(alt), critical=False)
                   .sign(private, hashes.SHA256()))
    os.makedirs(os.path.dirname(cert), exist_ok=True)
    with open(key, "wb") as f:
        os.chmod(key, 0o600)
        f.write(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()))
    with open(cert, "wb") as f:
        f.write(certificate.public_bytes(serialization.Encoding.PEM))
    print(f"Created a self-signed TLS certificate for {', '.join(names)}: {cert}", flush=True)
    return cert, key


def main(argv=None):
    p = argparse.ArgumentParser(description="Serve every MCP lab's servers on one port, their controls on another.")
    p.add_argument("--host", default=os.getenv("PROMPTME_MCP_LISTEN", "0.0.0.0"))
    p.add_argument("--port", type=int, default=port())
    p.add_argument("--admin-port", type=int, default=admin_port())
    p.add_argument("--tls", action="store_true", default=(os.getenv("PROMPTME_MCP_TLS") or "").strip() in ("1", "true", "yes"),
                   help="serve both ports over HTTPS (self-signed certificate unless one is given)")
    args = p.parse_args(argv)
    mcp_app, admin_app, labs = build_apps(args.host)
    tls = {}
    if args.tls:
        cert, key = ensure_certificate()
        tls = {"ssl_certfile": cert, "ssl_keyfile": key}
    scheme = "https" if tls else "http"
    print(f"PromptMe MCP service on {args.host} ({scheme}): MCP on port {args.port}, lab controls on port "
          f"{args.admin_port}: {', '.join(sorted(labs)) or 'no labs'}", flush=True)
    servers = [uvicorn.Server(uvicorn.Config(app, host=args.host, port=port_, log_level="warning", **tls))
               for app, port_ in ((mcp_app, args.port), (admin_app, args.admin_port))]
    # One event loop for both, so the MCP servers and the controls share the labs' state.
    asyncio.run(_serve_all(servers))


async def _serve_all(servers):
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    main()
