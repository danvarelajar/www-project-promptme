"""PromptMe dashboard: start/stop challenges, submit flags, configure the model endpoint."""

import json
import os
import time

from flask import Flask, Response, abort, jsonify, redirect, render_template, request

from promptme import config, launcher, llm, mcp_host, progress, proxy, web
from promptme.runner import run

# Challenges link back here; they learn the dashboard's port from this.
os.environ.setdefault("PROMPTME_DASHBOARD_PORT", os.getenv("PORT", "5000"))

app = Flask(__name__)
web.attach(app)
proxy.attach(app)   # /c/<id>/... reaches each challenge through this port

_health_cache = {"at": 0.0, "value": None}
# The dashboard polls /api/state every 5 s for challenge status; the endpoint
# check (GET /v1/models) only reruns this often, or when forced (page load,
# saving Settings, clicking the health pill).
HEALTH_TTL = 120


def _challenge_or_404(cid):
    ch = config.challenge(cid)
    if not ch:
        abort(404, description=f"Unknown challenge '{cid}'.")
    return ch


def _public_settings():
    s = config.settings()
    return {
        "ollama_host": s["ollama_host"],
        "api_key_set": bool(s["api_key"]),
        "embed_host": s["embed_host"],
        "embed_api_key_set": bool(s["embed_api_key"]),
        "mcp_endpoints": s["mcp_endpoints"],
        "mcp_gateway_api_key_set": bool(s["mcp_gateway_api_key"]),
        "mcp_mode": s["mcp_mode"],
        "mcp_remote": s["mcp_remote"],
        "tracks": s["tracks"],
        "debug_mode": s["debug_mode"],
        "models": s["models"],
    }


def _health(force=False):
    """Are the endpoints reachable, and are the configured models on them?
    The chat model is checked on the model endpoint; the embedding model on
    the embedding endpoint (the model endpoint when no separate one is set)."""
    now = time.time()
    if not force and _health_cache["value"] and now - _health_cache["at"] < HEALTH_TTL:
        return _health_cache["value"]
    s = config.settings()
    separate = llm.embed_separate()
    result = {"endpoint": llm.base_url(), "reachable": False, "error": None, "models": [], "missing": [],
              "embed_separate": separate, "embed_endpoint": llm.embed_base_url(), "embed_error": None, "embed_models": [],
              "mcp_mode": s["mcp_mode"], "mcp_errors": []}
    missing = set()
    try:
        available = llm.list_models()
        result["reachable"] = True
        result["models"] = available
    except llm.LLMError as e:
        result["error"] = str(e)
        available = None
    if separate:
        try:
            embed_available = llm.list_models(embed=True)
            result["embed_models"] = embed_available
        except llm.LLMError as e:
            result["embed_error"] = str(e)
            embed_available = None
    else:
        embed_available = available
        result["embed_models"] = available or []
    for role, name in s["models"].items():
        pool = embed_available if role == "embed" else available
        if name and (pool is None or not llm.has_model(name, pool)):
            missing.add(name)
    # With the model endpoint down everything is unreachable; list only what
    # we could actually check as missing.
    result["missing"] = sorted(missing) if result["reachable"] else []
    # Only when the dashboard shows the MCP track does the MCP setup matter.
    if s["tracks"] != "core":
        if s["mcp_mode"] == "direct":
            launcher.ensure_mcp_service()   # restart the local copy if it died
        result["mcp_errors"] = mcp_host.service_status()
    _health_cache.update(at=now, value=result)
    return result


def _challenge_view(ch, solved, health):
    st = launcher.status(ch)
    s = config.settings()
    needs = [s["models"][r] for r in ch.get("models", []) if s["models"].get(r)]
    missing = [m for m in needs if m in health["missing"]]
    l2 = ch.get("level2") or {}
    return {
        "id": ch["id"], "code": ch["code"], "was": ch.get("was"), "title": ch["title"], "mcp": ch.get("track") == "mcp",
        "summary": ch.get("summary", ""), "track": ch.get("track", "core"), "level": ch.get("level", 1),
        "port": ch["port"], "has_flag": bool(ch.get("flag_sha256")),
        "running": st["running"], "solved_at": solved.get(ch["id"]),
        "level2": {"title": l2.get("title"), "summary": l2.get("summary"),
                   "solved_at": solved.get(ch["id"] + "-l2")} if l2.get("flag_sha256") else None,
        "models": needs, "missing_models": missing,
    }


@app.route("/")
def dashboard():
    return render_template("dashboard.html")


@app.get("/api/state")
def api_state():
    health = _health(force=request.args.get("refresh") == "1")
    solved = progress.solved()
    return jsonify({
        "settings": _public_settings(),
        "health": health,
        "challenges": [_challenge_view(c, solved, health) for c in config.challenges()],
        "mcp_servers": config.mcp_server_keys(),
    })


@app.post("/api/challenges/<cid>/start")
def api_start(cid):
    ch = _challenge_or_404(cid)
    try:
        launcher.start(ch)
    except launcher.LaunchError as e:
        return jsonify({"ok": False, "error": str(e)}), 409
    return jsonify({"ok": True, "url": proxy.public_url(ch["id"])})


@app.post("/api/challenges/<cid>/stop")
def api_stop(cid):
    ch = _challenge_or_404(cid)
    launcher.stop(ch)
    return jsonify({"ok": True})


@app.post("/api/challenges/<cid>/flag")
def api_flag(cid):
    ch = _challenge_or_404(cid)
    submitted = (request.get_json(silent=True) or {}).get("flag", "")
    level = progress.check_flag(ch, submitted)
    if not level:
        return jsonify({"ok": False, "error": "That's not a flag for this challenge."}), 200
    key = cid if level == "l1" else cid + "-l2"
    solved = progress.mark_solved(key)
    return jsonify({"ok": True, "level": 1 if level == "l1" else 2, "solved_at": solved[key]})


@app.get("/start/<cid>")
def start_and_open(cid):
    """Plain link form of start, kept for bookmarks and the solutions guides."""
    ch = _challenge_or_404(cid)
    try:
        launcher.start(ch)
    except launcher.LaunchError as e:
        return render_template("dashboard.html", launch_error=str(e)), 409
    return redirect(proxy.public_url(ch["id"]))


def _apply_settings(data):
    """Save settings from a dict shaped like the Settings form (or an export
    file). Fields left out keep their value; a blank key keeps the saved key."""
    def key(name):
        if data.get(f"clear_{name}"):
            return ""
        value = data.get(name)
        return value if isinstance(value, str) and value.strip() else None

    before = config.settings()["mcp_mode"]
    config.save_settings(
        ollama_host=data.get("ollama_host"),
        api_key=key("api_key"),
        embed_host=data.get("embed_host"),
        embed_api_key=key("embed_api_key"),
        mcp_endpoints=data.get("mcp_endpoints") if isinstance(data.get("mcp_endpoints"), dict) else None,
        mcp_gateway_api_key=key("mcp_gateway_api_key"),
        mcp_mode=data.get("mcp_mode"),
        mcp_remote=data.get("mcp_remote"),
        tracks=data.get("tracks"),
        debug_mode=data.get("debug_mode"),
        models=data.get("models") if isinstance(data.get("models"), dict) else None,
    )
    _health_cache["value"] = None
    if config.settings()["mcp_mode"] != before:
        # The other copy has its own state: start every MCP lab afresh there.
        try:
            mcp_host.reset_all()
        except Exception as e:   # reported by the health check too
            return f"Switched, but couldn't reset the MCP labs: {e}"
    return None


@app.route("/api/settings", methods=["GET", "POST"])
def api_settings():
    if request.method == "POST":
        warning = _apply_settings(request.get_json(silent=True) or {})
        if warning:
            return jsonify({**_public_settings(), "warning": warning})
    return jsonify(_public_settings())


EXPORT_FORMAT = "promptme-settings/1"
EXPORT_KEYS = ("api_key", "embed_api_key", "mcp_gateway_api_key")


@app.get("/api/settings/export")
def api_settings_export():
    """The settings as a JSON file. API keys only with ?keys=1."""
    s = config.settings()
    with_keys = request.args.get("keys") == "1"
    out = {"format": EXPORT_FORMAT, "exported": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "includes_keys": with_keys}
    for k in ("ollama_host", "api_key", "embed_host", "embed_api_key", "models", "tracks", "debug_mode",
              "mcp_mode", "mcp_remote", "mcp_gateway_api_key", "mcp_endpoints"):
        if k in EXPORT_KEYS and not with_keys:
            continue
        out[k] = s[k]
    name = "promptme-settings" + ("-with-keys" if with_keys else "") + ".json"
    return Response(json.dumps(out, indent=2) + "\n", mimetype="application/json",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@app.post("/api/settings/import")
def api_settings_import():
    """Apply an exported settings file. Keys missing from the file keep their
    saved value."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("format") != EXPORT_FORMAT:
        return jsonify({"error": "That isn't a PromptMe settings file."}), 400
    data = {k: v for k, v in data.items() if not k.startswith("clear_")}
    warning = _apply_settings(data)
    return jsonify({**_public_settings(), "warning": warning,
                    "imported_keys": [k for k in EXPORT_KEYS if isinstance(data.get(k), str) and data[k].strip()]})


@app.get("/ui-kit")
def ui_kit():
    """Reference page for challenge authors: the shared components, live."""
    return render_template("ui_kit.html")


@app.post("/ui-kit/chat")
def ui_kit_chat():
    message = ((request.get_json(silent=True) or {}).get("message") or "").strip()
    messages = [
        {"role": "system", "content": "You are a friendly assistant in a security training lab. Keep answers short."},
        {"role": "user", "content": message},
    ]

    def events():
        yield {"type": "trace", "title": "Prompt sent to the model", "body": "\n\n".join(f"[{m['role']}]\n{m['content']}" for m in messages)}
        for piece in llm.chat_stream(messages, max_tokens=300):
            yield {"type": "token", "text": piece}
        yield {"type": "trace", "title": "Model finished", "body": f"model: {llm.model_for('chat')}"}

    return web.sse(events())


if __name__ == "__main__":
    problem = launcher.ensure_mcp_service()   # the local copy, for Direct mode
    if problem:
        print(problem, flush=True)
    run(app, 5000)
