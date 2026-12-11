# PromptMe MCP track: MCP servers on their own machine

Status: **approved 2026-12-10. Built** (phases 1–4, sections 7–10). What's left is the dry run with a real FortiAIGate.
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
| MCP01 | Nothing (its request log is an MCP resource, not on the page) | `reset` |
| MCP02 | What the assistant changed (for the flag) | `state`, `reset` |
| MCP10 | Reset the memory pool | `reset` |
| MCP06 | Plant a ticket; vouchers and your tickets | `state`, `ticket`, `reset` |
| MCP03 | Add and remove partner tools; what the partner server received (for the flag) | `state`, `tool`, `tool/remove`, `received`, `reset` |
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

## 7. Phase 1 results (2026-12-10)

Built:

- `promptme/mcp_service.py`: the MCP service. The dashboard starts the local copy at boot (`launcher.ensure_mcp_service`, log in `logs/mcp-service.log`) and restarts it from the health check if it died; starting an MCP lab also makes sure it runs.
- Settings: mode (Direct / Via FortiAIGate), FortiAIGate address and API key, MCP machine address, MCP admin key. Per-server overrides are gone. Saving a different mode resets every MCP lab on the copy that becomes active.
- The inspector shows a line when the mode changes, and labels traffic through the gateway "FortiAIGate". After a switch the client opens a new MCP session on the new path.
- Health check: in FortiAIGate mode, FortiAIGate reachable, MCP machine reachable, admin key accepted; in Direct mode, the local copy answers.
- MCP05, MCP07, MCP08 and MCP09 each have a `servers.py`; their `app.py` is the page only. They no longer have an `mcp_port`. The other six labs still run their own servers in their own process (always direct) until phases 2 and 3.

Found while testing: the MCP SDK refuses requests whose Host header isn't localhost (DNS-rebinding protection), so through a gateway every call got HTTP 421. The service now accepts any Host when it listens on the network; `PROMPTME_MCP_ALLOWED_HOSTS` pins it to a list. The local copy keeps the SDK's default.

Tested:

| Mode | Path | Result |
|---|---|---|
| Direct | local copy on 127.0.0.1:7100 | solvers 2/2 for each of the four labs; MCP07 and MCP05 assistants call their tools |
| Via FortiAIGate | stand-in gateway → second container as the MCP machine (port 7200, admin key) | solvers 2/2 for each lab; MCP07 assistant calls its tools; the gateway saw only MCP calls, no `/_admin/` |
| Switch | Direct → FortiAIGate → Direct | labs reset, inspector note, new session each time |

The remote copy refuses `/_admin/` without the key (403) and accepts it with the key.

## 8. Phase 2 results (2026-12-10)

- **MCP01:** the page needs nothing from the server (the request log is only an MCP resource). `reset` puts the request log back to the nightly job's entry, for mode switches.
- **MCP02:** the page lists today's shipments from the `state` control, so a delivery moved by the assistant shows up, in either mode. `reset` puts the shipments back and clears the changes. If the service can't be reached the page shows the original dates.
- **MCP10:** "Start a new conversation" calls `reset` on the MCP service to put the memory pool back.

Tested: the three labs' solvers 2/2 each in Direct mode and via the stand-in gateway with a second container as the MCP machine. Via the gateway, a delivery moved through FortiAIGate shows on the MCP02 page (read from the remote copy), and the gateway saw no `/_admin/` calls.

## 9. Phase 3 results (2026-12-10)

- **MCP06:** the support form opens a ticket with the `ticket` control; the page's ticket list and vouchers come from `state`; Reset calls `reset`.
- **MCP03:** the page edits the partner's tools with `tool` and `tool/remove` and reads them with `state`. Calls the partner server receives are numbered, so "Run the colleague's request" asks for the calls `received` after the run started: only a leak in that run gives the flag, as before.
- **MCP04:** publishing, the installer (`sync`) and the registry view go through `publish`, `sync` and `state`; Reset calls `reset`.
- Bad input (a wrong tool name, package or empty ticket) comes back from the service as HTTP 400 with the lab's own message, and the page shows it as before.
- With every lab moved: `mcp_port` is gone from `challenges.yaml`, `promptme/mcp_server.py` is deleted, and the dashboard no longer forwards `/c/<lab>/mcp/`.

Tested: all ten labs' solvers 2/2 in Direct mode and 2/2 via the stand-in gateway with a second container as the MCP machine. With no attack, MCP03's run and MCP06's triage give no flag. The gateway saw MCP traffic for all ten labs and no `/_admin/` calls.

## 10. Phase 4 results (2026-12-10)

- `docker-compose.mcp.yml`: the pod's MCP machine. Same image, `python -m promptme.mcp_service` on port 7100, `restart: unless-stopped`. It refuses to start without `PROMPTME_MCP_ADMIN_KEY`; `PROMPTME_MCP_ALLOWED_HOSTS` is optional. The Dockerfile exposes 7100.
- `README.md` and `docs/mcp-facilitator-guide.md` describe the MCP service, the switch, the MCP machine, the FortiAIGate route and the Settings, with troubleshooting for the new errors (421, admin key, lab state reset on switching). MCP07's readme is updated.
- `tools/solvers_mcp.py` needed no change: the solvers work through the lab pages, in either mode.

Tested with the compose file as the MCP machine (port 7100) behind the stand-in gateway: all ten labs 1/1, no `/_admin/` through the gateway. With `PROMPTME_MCP_ALLOWED_HOSTS` set to a wrong host MCP07 gets HTTP 421; with the right host it solves.

Section 6's questions about FortiAIGate are still open; they are answered by the dry run.

## 11. Change after phase 4 (2026-12-10): the controls on their own port

The lab controls must never be reachable through FortiAIGate, whatever its routing can do. They moved from `/_admin/` on the MCP port to a separate **admin port, 7101**, in the same process (so they share the labs' state). Port 7100 serves MCP only and is FortiAIGate's upstream; 7101 is opened to PromptMe only. Settings' "MCP machine address" became "MCP machine admin address" (`http://<MCP machine>:7101`). Section 6's first question (can FortiAIGate forward only some paths) no longer matters. Tested: with the compose file as the MCP machine, `/_admin/` on 7100 answers 404 even with the key, and through the gateway too; on 7101 it needs the key. All ten labs solve via the stand-in gateway and in Direct mode.

## 12. Change (2026-12-11): a predefined admin key

The controls' admin key is predefined in `promptme/mcp_service.py`, so PromptMe and the MCP machine match without setup, and it isn't shown anywhere: the Settings field is gone, and `mcp-server.sh` no longer creates or prints a key. `PROMPTME_MCP_ADMIN_KEY` still replaces it, set to the same value on both sides. Examples no longer mention pods (`http://mcp.example.com:7101`, `https://fortiaigate.example.com`).

## 13. Change (2026-12-11): HTTPS on the MCP machine

The MCP machine serves both ports over HTTPS (`--tls`, `PROMPTME_MCP_TLS=1`, on by default in `docker-compose.mcp.yml`). On first start the service creates a self-signed certificate (ECDSA P-256, 10 years, for localhost, host.docker.internal, 127.0.0.1 and `PROMPTME_MCP_TLS_NAMES`) and keeps it in the `promptme-mcp-tls` volume, so it survives restarts. PromptMe doesn't verify it; FortiAIGate must be set not to. The local copy in PromptMe stays HTTP on 127.0.0.1. This answers section 6's third question. Tested: certificate unchanged across a restart; all ten labs 1/1 through a stand-in gateway that talks HTTPS to the MCP machine without verifying.

## 14. Change (2026-12-11): the certificate's name

`mcp-server.sh` sets `TLS_NAME="mcp.fortinet.demo"` and passes it as `PROMPTME_MCP_TLS_NAMES` (the compose file has the same default). The certificate's common name is that name, with localhost, host.docker.internal and 127.0.0.1 as further names. The service remakes the certificate when the configured names aren't all in it, so changing the name needs no manual step. The name must point at the MCP machine (DNS or hosts file); the script says so and prints the addresses with it. Tested: the old certificate was replaced, a second restart kept the new one, a strict TLS client accepted it as mcp.fortinet.demo, and all ten labs pass through the stand-in gateway.

## 15. Change (2026-12-11): one FortiAIGate endpoint per MCP server

FortiAIGate creates its own MCP endpoint for each server (for example `https://fortiaigate.fortinet.demo/mcp/gateways/<id>`), so one FortiAIGate address with `/<lab>/<server>/` appended doesn't fit. Settings now has a row per server (14, MCP09's unlisted `route-planner-test` included, listed as `mcp_unlisted_servers` in `challenges.yaml`), saved as `mcp_endpoints`, and PromptMe calls each URL exactly as entered. Each endpoint's upstream in FortiAIGate is `https://mcp.fortinet.demo:7100/<lab>/<server>/`; `./mcp-server.sh endpoints` prints them. A server with no endpoint fails with "No FortiAIGate endpoint is set for …" and the health pill lists the missing ones; nothing goes around FortiAIGate. Tested with a stand-in gateway that has one `/mcp/gateways/<uuid>` endpoint per server: all ten labs 1/1, every request to an endpoint exactly as entered.
