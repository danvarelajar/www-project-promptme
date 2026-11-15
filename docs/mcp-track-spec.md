# PromptMe MCP track: design spec

Status: **draft for approval**. Nothing in this spec is built yet.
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
| MCP gateway API key | Optional. Sent as a bearer token to the gateway only, never to direct servers. |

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
| 0:00–0:25 | Welcome, MCP in 10 minutes, the OWASP MCP Top 10 | A short deck. Demo the inspector and the MCP console on MCP07. |
| 0:25–1:45 | Block 1, protocol: MCP07, MCP01, MCP09, MCP05, MCP04 | About 15 minutes each. These build the "MCP is an API" habit. |
| 1:45–1:55 | Break | |
| 1:55–3:20 | Block 2, agent: MCP03, MCP06, MCP02, MCP10 | About 20 minutes each. CPU model calls take longer here. |
| 3:20–3:35 | MCP08 investigation | Done together or alone; closes the story. |
| 3:35–4:00 | Debrief, then the bridge to the FortiAIGate session | Show the same traffic through the gateway. |

The order isn't the OWASP numbering. It starts with labs that teach the protocol, then moves to agent attacks. The dashboard can show both orders: numbering by default, or a "workshop order" switch.

## 6. Phases (you approve each one before it starts)

| Phase | Work | Done when |
|---|---|---|
| 1 | This spec | You approve it, or ask for changes. |
| 2 | Platform plus the MCP07 pilot: SDK, ASGI hosting, proxy pass-through, `mcp_host`, inspector, MCP console, MCP Settings, dashboard track switch | MCP07 is solvable direct **and** through a stand-in gateway, and the inspector shows all traffic. |
| 3 | Protocol labs: MCP01, MCP09, MCP05, MCP04, and the MCP08 investigation | Each one is solvable and timed. |
| 4 | Agent labs: MCP03, MCP06, MCP02, MCP10 | Each one solves at least 3 out of 3 times on CPU with `qwen3:4b-instruct` in its time budget. If not, the lab is redesigned before going further. |
| 5 | Solvers, risk descriptions, facilitator guide, intro deck, full timed run on a real pod with FortiAIGate | A dry run of the 4 hours. |

## 7. Open questions

1. **FortiAIGate and MCP:**
   - Which MCP transports and protocol revisions does it support? Streamable HTTP is assumed.
   - Does it need TLS to the upstream?
   - How does it authenticate MCP clients? Its answer may shape MCP07.
2. **Protocol revision:** pin to the newest one the SDK and FortiAIGate both support. This gets checked in phase 2.
3. **MCP08 format:** solo investigation or group exercise? The flag is the same either way.
4. **Hints:** you write them, as for the LLM track. Should the spec include an outline per lab of what hint 1 should point at, or leave that to you?
5. **Workshop order switch:** worth having on the dashboard, or is the agenda enough?
