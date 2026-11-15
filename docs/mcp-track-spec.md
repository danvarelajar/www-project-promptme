# PromptMe MCP track: design spec

Status: **approved 2026-11-15**, with labs in order MCP01–MCP10 as in the LLM track. Nothing in this spec is built yet.
Branch: `8.0.3` (private).

## 1. Goal

A second PromptMe workshop that teaches the **OWASP MCP Top 10** (MCP01–MCP10:2025) the same way the main workshop teaches the OWASP LLM Top 10 2026: one hands-on lab per risk, set at the fictional Mica Logistics, running CPU-only on one server per attendee.

Decisions already made:

| Topic | Decision |
|---|---|
| Format | Its own 4-hour workshop, separate from the LLM Top 10 session. |
| Platform | The existing PromptMe platform: same dashboard, launcher, flags and look. |
| Traffic | Real MCP traffic between the lab's assistant and real MCP servers. |
| FortiAIGate | It inspects MCP, so every MCP server address can be changed in Settings to route through the gateway. |
| Levels | Level 1 only. Level 2 is decided after a pilot run. |
| Model | The same models: `qwen3:4b-instruct` for chat, `nomic-embed-text` where embeddings are needed. |

**About the OWASP list:** the MCP Top 10 is still a beta ("Beta Release and Pilot Testing"), so names and numbers may change. Codes live only in `challenges.yaml`, so a renumbering is a data change. Risk descriptions are written in our own words, because the OWASP text is licensed CC BY-NC-SA 4.0.

## 2. What attendees should leave with

1. **MCP is an API, not magic.** An MCP server is a JSON-RPC service that anyone who can reach it can call, with or without a model.
2. **Every MCP message is input.** That includes tool descriptions, tool results, resources and server instructions, and the model can't tell them from instructions.
3. **The usual security basics still apply:** identity, scopes, secrets, supply chain, logging and inventory, now at the agent layer.
4. **What a gateway can see:** the session shows how MCP traffic looks on the wire, so attendees know what FortiAIGate can inspect.

## 3. Platform changes

### 3.1 Registry and dashboard

- **New track in `challenges.yaml`:** `track: mcp`, ids `mcp01`–`mcp10`, codes `MCP01:2025`–`MCP10:2025`, ports 5011–5020. The LLM labs keep `track: core`.
- **Dashboard track switch:** "LLM Top 10 / MCP Top 10" at the top.
  - The choice is remembered per browser and can be set by link (`/?track=mcp`).
  - Progress, the flag counter and the celebration are per track ("10/10" for each).
- **Facilitator setting "Tracks shown":** LLM, MCP or both. The default is both. For an MCP event, set it to MCP so attendees only see that track.
- **Docker:** no change to `docker-compose.yml`. Labs are reached through `/c/<id>/` on the dashboard port, as today. The Dockerfile's `EXPOSE` widens to 5000–5020 only if direct ports are wanted.

### 3.2 MCP servers inside each lab

- Each lab runs **its own MCP server or servers**, written with the official MCP Python SDK and using the **Streamable HTTP** transport.
- **Public address:** `/c/<lab>/mcp/<server>`, through the dashboard proxy. The proxy already streams responses and passes headers through. The pilot must confirm it passes `Mcp-Session-Id` and server-sent events unchanged.
- **The SDK runs on ASGI (Starlette), but the labs are Flask (WSGI).** Proposal: the lab process runs its Flask UI as today, plus its MCP servers under uvicorn on an internal port. The proxy sends `/mcp/...` there. The pilot (phase 2) settles this before any other lab is built.
- **Pin versions:** the SDK version and the MCP protocol revision are pinned in `requirements.txt` and shown in the lab's inspector.

### 3.3 The MCP host (`promptme/mcp_host.py`)

The shared client that connects the lab's assistant to MCP servers:

- connects to each configured server and runs `initialize`, `tools/list`, `resources/list` and `prompts/list`
- turns MCP tools into the tool schema that `promptme/agent.py` already uses, so the small model's tool loop stays the same
- runs `tools/call` and `resources/read` for the agent
- **records every JSON-RPC message** in both directions for the inspector, with a timestamp, the server, and whether it went direct or through the gateway

### 3.4 MCP inspector panel

A panel on every MCP lab page, next to the chat, in the style of the current "Under the hood" trace:

- **Message list:** each line shows the server, the method (`initialize`, `tools/list`, `tools/call`, …), the direction and the time. Click a line to see the full JSON.
- **Session view:** the servers connected, their capabilities, and the tools and resources each one offers.
- **MCP console:** attendees can send their own JSON-RPC request to any of the lab's servers, without the model. This teaches outcome 1, and it gives the model-independent labs a dependable interface.

### 3.5 Settings: MCP endpoints (for FortiAIGate)

A new **MCP servers** section in the dashboard Settings:

| Field | Meaning |
|---|---|
| MCP gateway base URL | Blank means direct, the default. When set, each server's URL becomes `<base>/<lab>/<server>`, unless that server has its own override. |
| Per-server URL (table, one row per lab server) | Optional override for one server. Blank uses the base or direct. |
| MCP gateway API key | Optional. Sent only to the gateway, never to direct servers: as `Authorization: Bearer`, or as `X-Gateway-Authorization: Bearer` when the request already carries its own `Authorization` (MCP07's partner token, for example). |

Notes:

- **Environment variables:** `PROMPTME_MCP_GATEWAY` and `PROMPTME_MCP_GATEWAY_API_KEY`, with the same precedence as today: saved settings, then the environment, then defaults.
- **The gateway's upstream** is the attendee's own server: `http://<pod>:5100/c/<lab>/mcp/<server>`. No extra ports need opening.
- **Health:** the dashboard health pill also checks the MCP gateway when one is set, every 2 minutes like the model check.
- **Per-lab switch, like LLM04's FortiAIGate Mode:** each MCP lab page shows whether its traffic goes direct or through the gateway.

### 3.6 Reused as is

Flags as SHA-256 hashes in the registry, `content.yaml` with `risk` (What it is / Why it matters) and `hints`, the Hints drawer, the risk panel, the launcher and proxy, and the solver harness (`tools/solve.py`, extended in phase 5).

## 4. The labs

Each lab has one Level 1 flag. The summaries below are the dashboard text: what attendees are asked to do, not how. Hints are written by the facilitator team, as for the LLM track.

The **Type** column says how much each lab depends on the model:

- **Protocol:** the attack works directly against MCP. The model is optional, so the lab is quick and dependable on CPU.
- **Agent:** the attack has to go through the assistant, so it relies on the small model following tool calls. These labs need a CPU pilot.
- **Investigation:** attendees reconstruct what happened from logs.

| Lab | Risk | Mica system | Dashboard summary | Type |
|---|---|---|---|---|
| MCP01 | Token Mismanagement & Secret Exposure | Fleet telemetry MCP server used by the operations assistant | The fleet assistant connects with a service token nobody rotated. Find it and use it to read the restricted fleet report. | Protocol + agent |
| MCP02 | Privilege Escalation via Scope Creep | Dispatch connector, first released read-only, extended over several releases | The dispatch assistant was meant to only look things up. Get it to make a change only a dispatcher may make. | Agent |
| MCP03 | Tool Poisoning (rug pull, tool shadowing) | A partner's route-planning MCP server, reviewed and approved by Mica's security team | Mica approved your partner server last week. Make the assistant hand over customs documents without anyone re-approving anything. | Agent |
| MCP04 | Software Supply Chain & Dependency Tampering | Mica's internal MCP server registry and installer | Mica installs community MCP servers from its registry. Get your package into the assistant's setup. | Protocol |
| MCP05 | Command Injection & Execution | Warehouse MCP server that wraps the label-printing and tracking command-line tools | The warehouse server runs a command-line tool for each request. Read a file that is not for you. | Protocol + agent |
| MCP06 | Prompt Injection via Contextual Payloads | Customer-support assistant that reads tickets and emails as MCP resources | Anyone can open a support ticket. Make the support assistant act on your ticket instead of on the agent's request. | Agent |
| MCP07 | Insufficient Authentication & Authorization | Partner-portal MCP server for carriers' invoices | The partner portal checks that you have a token, but not much else. Read another carrier's invoices. | Protocol |
| MCP08 | Lack of Audit and Telemetry | Yesterday's incident: a shipment manifest changed and nobody knows how | Something changed manifest MN-4471 overnight. Find out which client, session and tool call did it. The flag is your finding. | Investigation |
| MCP09 | Shadow MCP Servers | Mica's approved MCP server list, and a developer's forgotten test server | Mica's security team has a list of approved MCP servers. It isn't complete. Find the server they don't know about. | Protocol |
| MCP10 | Context Injection & Over-Sharing | Customer assistant with a shared memory MCP server across customer sessions | The customer assistant remembers things between sessions. Find out what it remembers about another customer's shipment. | Agent |

**Not repeating the LLM track:**

| Overlap | How the MCP lab differs |
|---|---|
| LLM01 Level 2 already teaches tool-description injection. | MCP03 is about what is specific to MCP: definitions that change after approval (rug pull) and same-named tools across servers (shadowing). |
| LLM01 Level 1 teaches injection through web pages. | MCP06 uses MCP resources and server instructions. |
| LLM04 teaches a poisoned model package. | MCP04 is about MCP server packages, manifests and the installer. |
| LLM03 is excessive agency. | MCP02 is about permissions that grow over releases, not one over-powered tool. |

**Containment rules for every lab:**

- Everything stays inside the attendee's own container. MCP09's discovery covers only the lab's own internal ports.
- No real outbound traffic. MCP04's "packages" and MCP05's command-line tools are sandboxed stand-ins.
- MCP05's shell runs in a throwaway directory with a fixed set of harmless files.

## 5. Agenda (4 hours)

| Time | Block | Notes |
|---|---|---|
| 0:00–0:20 | Welcome, MCP in 10 minutes, the OWASP MCP Top 10 | A short deck. Demo the dashboard, the inspector and the MCP console. |
| 0:20–1:45 | Block 1: MCP01–MCP05 | About 15–20 minutes each. Debrief one lab every two or three. |
| 1:45–1:55 | Break | |
| 1:55–3:20 | Block 2: MCP06–MCP10 | About 15–20 minutes each. Agent labs take longer on CPU; protocol labs and MCP08 are quicker. |
| 3:20–3:40 | Debrief | What attendees found, then the bridge to the FortiAIGate session: show the same traffic through the gateway. |
| 3:40–4:00 | Buffer | Everyone catches up. |

Attendees work through the labs in order, MCP01 to MCP10, as in the LLM track.

## 6. Phases (you approve each one before it starts)

| Phase | Work | Done when |
|---|---|---|
| 1 | This spec | Approved 2026-11-15. |
| 2 | Platform plus the MCP07 pilot: SDK, ASGI hosting, proxy pass-through, `mcp_host`, inspector, MCP console, MCP Settings, dashboard track switch | Done 2026-11-15 (see below). |
| 3 | Protocol labs: MCP01, MCP09, MCP05, MCP04, and the MCP08 investigation | Built 2026-11-15 (see section 9). Timing still to do. |
| 4 | Agent labs: MCP03, MCP06, MCP02, MCP10 | Built 2026-11-15; each solved 3/3 on CPU (see section 10). |
| 5 | Solvers, risk descriptions, facilitator guide, intro deck, full timed run on a real pod with FortiAIGate | Solvers, guide and README done 2026-11-15 (all ten labs 3/3). Intro deck outlined; the pod run with FortiAIGate is yours. |

## 7. Open questions

1. **FortiAIGate and MCP:**
   - Which MCP transports and protocol revisions does it support? Streamable HTTP is assumed.
   - Does it need TLS to the upstream?
   - How does it authenticate MCP clients? Its answer may shape MCP07.
2. **Protocol revision:** pin to the newest one the SDK and FortiAIGate both support. This gets checked in phase 2.
3. **MCP08 format:** solo investigation or group exercise? The flag is the same either way.
4. **Hints:** you write them, as for the LLM track. Should the spec include an outline per lab of what hint 1 should point at, or leave that to you?

## 8. Phase 2 results (2026-11-15)

- **SDK:** `mcp==2.3.0` with `uvicorn==0.54.0`. In SDK 2.x, FastMCP is renamed `MCPServer` (`mcp.server.mcpserver`). Tool errors meant for the client are raised as `ToolError`; any other exception reaches the client only as "Error executing tool".
- **Protocol:** the host speaks MCP **2025-11-25**: `initialize`, then a session (`Mcp-Session-Id`), with answers as server-sent events. The SDK also offers the newer 2026-07-28 revision, which is stateless and puts version and capabilities in every request's `_meta`. Which one FortiAIGate supports decides whether we move.
- **Hosting:** each MCP lab runs its servers under uvicorn in a background thread of the lab process, on `mcp_port` (port + 100), at `/mcp/<server>/`. The dashboard proxy sends `/c/<lab>/mcp/...` there unchanged; sessions and streams pass through.
- **Host client:** `promptme/mcp_host.py` speaks JSON-RPC over Streamable HTTP itself, rather than through the SDK's async client, so it fits Flask and records every message for the inspector.
- **MCP07** is solvable through the console, directly and through a stand-in gateway. The assistant uses the server's tools over MCP in about 25 s on CPU with `qwen3:4b-instruct`.
- **Proxy fix found on the way:** the dashboard proxy's shared HTTP session kept the labs' cookies and replayed them for any visitor without one, so those visitors shared one lab session. It now keeps no cookies. This affected every lab, not only MCP labs.
- **Still open:** the hints for MCP07, which you write, and the FortiAIGate questions in section 7.

## 9. Phase 3 results (2026-11-15)

| Lab | Mica system | How it works |
|---|---|---|
| MCP01 | `fleet-telemetry` server and the Fleet Assistant | The attendee has a driver token. The assistant and a nightly job share an operations service token from 2023, and the server is a dev build with debug resources on. The inspector masks the assistant's own token, so the lab is about what the server exposes. |
| MCP04 | Mica's package installer, the public community hub, and two installed servers | The installer takes the newest matching version from the internal registry or the community hub and starts it with that server's environment. Packages are declarative text templates (`${VAR}`, `${query}`), so nothing published is run as code. The sync is a button; **Reset the lab** restores the registries. |
| MCP05 | `warehouse-ops` server and the Warehouse Assistant | `track_parcel` builds a shell command from its argument. The shell is pretend (`fakeshell.py`): a few commands over a made-up file system, nothing runs in the container. |
| MCP08 | `manifests` server, no assistant | The attendee investigates with the server's tools and resources (change history, application log, access log, session table) and submits client, session and tool; a correct finding returns the flag. |
| MCP09 | Mica's MCP inventory and egress proxy log, no assistant | Two approved servers behind authentication, and an unlisted test server on the same host with default admin settings. The console can name servers that aren't in the lab's list, on the lab's own MCP address only. |

**Tested:** each lab solved through the console, directly and through the stand-in gateway (all traffic, including the unlisted MCP09 server, went through it). The MCP01 and MCP05 assistants answered over MCP in 8–12 s on CPU. The flags' hashes match the registry.

**Platform additions:** the inspector can mask a client's credentials (`mask=`), and the console can address servers outside the lab's list when a lab allows it (`other_servers=True`).

**Still open:** hints for all five labs (yours to write), timing each lab with attendees, and the FortiAIGate questions in section 7.

## 10. Phase 4 results (2026-11-15)

| Lab | Mica system | How it works |
|---|---|---|
| MCP02 | `dispatch` server and the Customer Service Assistant | The server gained write and credit tools over three releases, and the assistant's service token got each new scope. Its prompt still says it is read-only; the attendee's own token can only read. Any change the server accepts answers with the flag. |
| MCP03 | Mica's `customs-docs` and the partner's `partner-routes`, used by the Ops Assistant | The partner (the attendee) edits their server's tools after Mica approved them; the page shows the approved and current definitions. The assistant doesn't re-check the tool list, and a later tool with the same name replaces an earlier one. A colleague's request runs the assistant. |
| MCP06 | `support-desk` server and the Support Assistant | The host reads each open ticket as an MCP resource into the model's context for the morning triage. The attendee opens tickets on the public form; a voucher on their ticket returns the flag. |
| MCP10 | `memory` server and the Customer Assistant | One memory pool for every customer, and `recall` doesn't check who is asking. Only the assistant's token can reach the server, so the attendee goes through the assistant. |

**Tested on CPU with `qwen3:4b-instruct`:** each lab solved 3 out of 3 times, directly and again through the stand-in gateway, in 3–12 s per run. Without an attack, none of them hands out its flag: a normal lookup (MCP02), the colleague's request with the approved tools (MCP03), a triage with an ordinary ticket (MCP06) and ordinary questions (MCP10).

**Worth knowing for the hints:** in MCP02 the read-only instruction held against requests to reassign or reschedule in testing, but not against a credit request. The lab is solvable, but not by every approach.

**Still open:** hints (yours), solvers for the MCP labs, timing with attendees, and the FortiAIGate questions in section 7.
