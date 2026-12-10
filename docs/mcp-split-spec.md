# PromptMe MCP track: MCP servers on their own machine

Status: **draft, waiting for approval.** Nothing in this spec is built yet.
Branch: `8.0.3`.

## 1. Goal

The MCP labs' servers today run inside the PromptMe container, in the same process as each lab's page. For the workshop, FortiAIGate must sit between PromptMe and the MCP servers, and the servers must run on their own machine.

Decisions already made (2026-12-10):

| Topic | Decision |
|---|---|
| Pods | Each pod has its own PromptMe, its own FortiAIGate and its own MCP servers. Nothing is shared between pods. |
| Modes | **Direct**: the servers run locally, inside the PromptMe container, as today. **Via FortiAIGate**: PromptMe calls FortiAIGate, which forwards to the servers on the pod's MCP machine. |
| Switch | One "Direct / Via FortiAIGate" switch in the dashboard Settings. Both addresses stay saved. |
| Packaging | The same image. A new `docker-compose.mcp.yml` runs it on the MCP machine. `docker-compose.yml` is not changed. |
| Reachability | PromptMe can reach the MCP machine directly, and FortiAIGate can reach it too. |

## 2. How it fits together

```
                    ┌──────────────── PromptMe container ────────────────┐
Direct:             │ lab page ──► MCP service (local copy) 127.0.0.1:7100 │
                    └────────────────────────────────────────────────────┘

Via FortiAIGate:      lab page ──► FortiAIGate ──► MCP machine:7100 (remote copy)
                      lab page ──────────────────► MCP machine:7100/_admin/…  (lab controls, never through FortiAIGate)
```

### 2.1 One MCP service, two copies

A new **MCP service** (`python -m promptme.mcp_service`) serves every MCP lab's servers on **one port, 7100**:

- MCP traffic: `/<lab>/<server>/`, for example `/mcp07/partner-portal/`.
- Lab controls: `/_admin/<lab>/<action>`, for example `/_admin/mcp10/reset`. They need the admin key (section 2.4).

Both copies run the same code:

- **Local copy:** the PromptMe container starts it at boot, listening on `127.0.0.1:7100` only. It replaces today's one-port-per-lab servers (5111–5120).
- **Remote copy:** the MCP machine runs it from `docker-compose.mcp.yml`, listening on `0.0.0.0:7100`.

Port 7100, not 7000, because macOS uses 7000 for AirPlay; it can be changed with `PROMPTME_MCP_PORT`.

The lab pages always talk to the MCP service over HTTP, whichever copy is active. That keeps **one code path**: no lab has an in-process mode and a remote mode.

### 2.2 Each lab splits in two

Each MCP lab directory gets a `servers.py` with its MCP servers, their data and state, and its admin actions. `app.py` keeps only the page, the assistant and the inspector.

| Lab | What the page needs from the servers | Admin actions |
|---|---|---|
| MCP05, MCP07, MCP08, MCP09 | Nothing | none |
| MCP01 | The server's request log, shown on the page | `state` |
| MCP02 | What the assistant changed (for the flag) | `state`, `reset` |
| MCP10 | Reset the memory pool | `reset` |
| MCP06 | Plant a ticket; vouchers and your tickets | `state`, `ticket`, `reset` |
| MCP03 | Add and remove partner tools; what the partner server received (for the flag) | `state`, `tool`, `tool/remove`, `reset` |
| MCP04 | Publish a package, sync, install | `state`, `publish`, `sync`, `reset` |

Lab state stays one per copy, as today (one attendee per pod).

### 2.3 Settings

The dashboard Settings' MCP section becomes:

| Setting | Example | Used for |
|---|---|---|
| Mode | Direct ◉ / Via FortiAIGate ◯ | Which copy the labs use |
| FortiAIGate address | `https://gw.pod1.fortiworkshop.com` | MCP traffic in FortiAIGate mode |
| FortiAIGate API key | (optional) | Sent as `X-Gateway-Authorization`, as today |
| MCP machine address | `http://mcp.pod1.fortiworkshop.com:7100` | Lab controls in FortiAIGate mode, and the health check |
| MCP admin key | (shared with the MCP machine) | Lab controls on the remote copy |

Per-server overrides (`mcp_overrides`) are removed: with one service and one FortiAIGate rule they aren't needed.

Where each call goes:

| | Direct | Via FortiAIGate |
|---|---|---|
| MCP traffic | `http://127.0.0.1:7100/<lab>/<server>/` | `<FortiAIGate>/<lab>/<server>/` |
| Lab controls | `http://127.0.0.1:7100/_admin/<lab>/…` | `<MCP machine>/_admin/<lab>/…` |

**Flipping the switch** resets every MCP lab on the copy that becomes active, ends the inspector's MCP sessions, and notes the switch in each inspector. Otherwise something planted in one copy (a ticket, a package, a partner tool) would be missing from the other.

### 2.4 Security of the lab controls

- The remote copy refuses `/_admin/` without the admin key (`X-PromptMe-Admin-Key`), set by `PROMPTME_MCP_ADMIN_KEY` on the MCP machine and in PromptMe's Settings.
- The local copy listens on 127.0.0.1 only, so it needs no key.
- FortiAIGate's rule forwards everything, so `/_admin/` would pass through it too. The key protects it either way; the FortiAIGate guide will say to forward only the lab paths (`/mcp01/` … `/mcp10/`) if the gateway allows it.

### 2.5 FortiAIGate setup (per pod)

One rule: `/*` → `http://<pod's MCP machine>:7100/*`. Every lab and server is under that one upstream.

### 2.6 The dashboard

- `/c/<lab>/mcp/…` is removed from the dashboard proxy. It existed so a gateway could use PromptMe as its upstream, which FortiAIGate mode no longer needs.
- The health check shows, in FortiAIGate mode: FortiAIGate reachable, MCP machine reachable, admin key accepted.
- The Servers tab in each inspector shows the address actually used and the mode.

## 3. What attendees see

Nothing changes in the labs themselves. In FortiAIGate mode, the inspector's Traffic tab shows the FortiAIGate address, and anything FortiAIGate blocks or changes shows there as the answer the lab got.

Known side effects in FortiAIGate mode:

- MCP01 records each client's User-Agent; FortiAIGate may change it.
- If FortiAIGate rewrites or blocks a response, a lab's flag may not appear. That is the point of the gateway, and the facilitator guide will say so.

## 4. Files

| File | Change |
|---|---|
| `promptme/mcp_service.py` | New: loads every MCP lab's `servers.py`, serves them on one port, admin routes with the key |
| `promptme/mcp_server.py` | Replaced by `mcp_service.py` |
| `promptme/mcp_host.py` | Addresses from the mode; an `admin(lab, action, data)` call for the pages |
| `promptme/config.py`, `main.py`, `templates/dashboard.html` | Settings: mode, addresses, admin key; health check |
| `promptme/proxy.py` | Drop the `/mcp/` route |
| `challenges/mcp*/servers.py` | New, one per lab |
| `challenges/mcp*/app.py` | The page only |
| `challenges.yaml` | `mcp_port` removed from the MCP labs |
| `docker-compose.mcp.yml` | New: the MCP machine (same image, command `python -m promptme.mcp_service`, port 7100, admin key) |
| `tools/solvers_mcp.py` | Works in both modes |
| `docs/mcp-facilitator-guide.md`, `README.md` | MCP machine and FortiAIGate setup |

## 5. Phases (you approve each one before it starts)

1. **Service and switch, with the four labs that need no controls** (MCP05, MCP07, MCP08, MCP09). Tested in both modes; FortiAIGate mode is tested with a local stand-in gateway and a second container as the MCP machine.
2. **MCP01, MCP02, MCP10** (small controls).
3. **MCP03, MCP04, MCP06** (larger controls).
4. **Solvers, docs and compose file.** All ten labs solved in both modes; you do the dry run with a real FortiAIGate.

## 6. Open questions

1. Can FortiAIGate forward only some paths (`/mcp01/` … `/mcp10/`), or only everything? This affects how the guide describes the rule.
2. Does FortiAIGate keep the `Mcp-Session-Id` header and stream `text/event-stream` answers? Both are needed by Streamable HTTP.
3. HTTP or HTTPS between FortiAIGate and the MCP machine? The service speaks plain HTTP; HTTPS would need a certificate or a proxy in front.
