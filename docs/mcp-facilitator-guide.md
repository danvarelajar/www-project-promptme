# PromptMe MCP workshop: facilitator guide

For the people running the PromptMe **MCP** workshop: a 4-hour, hands-on lab on the **OWASP MCP Top 10** (beta, MCP01–MCP10:2025) for a technical audience with mixed experience. It runs on the same platform, servers and models as the LLM Top 10 workshop ([facilitator guide](facilitator-guide.md)); this guide covers what's different. Protection with FortiAIGate is the separate session that follows.

- One **dedicated server per attendee**, CPU-only, same size and models as the LLM workshop.
- **10 labs**, one per MCP risk, Level 1 only. All are set at the fictional **Mica Logistics**.
- Every lab runs **real MCP servers** (the official MCP Python SDK, Streamable HTTP, MCP 2025-11-25). An **MCP inspector** on each lab page shows every message, and its **console** lets attendees send their own requests.

The OWASP MCP Top 10 is still a beta. Names and numbering may change before the final release.

---

## 1. Before the event

### Servers, models, installation
As for the LLM workshop: 4 vCPU / 8 GB RAM, Ollama with `qwen3:4b-instruct` and `nomic-embed-text`, `OLLAMA_KEEP_ALIVE=-1`. PromptMe needs the packages in `requirements.txt` (`mcp` and `uvicorn` are new); `./promptme.sh setup` or the container build installs them. The MCP labs don't use embeddings.

### Show only the MCP track
In the dashboard's **Settings**, set **Tracks shown** to **MCP Top 10 only** (or `PROMPTME_TRACKS=mcp` in the environment). Attendees then see only the ten MCP labs, with their own progress counter and completion celebration. With both tracks shown, a switch at the top of the dashboard moves between them (`/?track=mcp` links straight to the MCP track).

### Ports
Only the dashboard port needs to be open (5000, or 5100 in the container). Each lab's page is at `/c/<lab>/` and its MCP servers at `/c/<lab>/mcp/<server>/`, both through the dashboard. Internally, MCP labs listen on 5011–5020 (pages) and 5111–5120 (MCP servers).

### FortiAIGate in front of the MCP servers
Under **Settings → MCP servers**:

| Field | What to set |
|---|---|
| MCP gateway | FortiAIGate's MCP address. Each lab then reaches each server at `<gateway>/<lab>/<server>/`, for example `<gateway>/mcp07/partner-portal/`. |
| MCP gateway API key | If FortiAIGate needs one. It's sent as `Authorization: Bearer <key>`, or as `X-Gateway-Authorization: Bearer <key>` when the request already carries its own `Authorization` (several labs use their own tokens). |
| Per-server addresses | Optional overrides for single servers. |

FortiAIGate's upstream for `<lab>/<server>/` is the attendee's own dashboard: `http://<server>:5000/c/<lab>/mcp/<server>/`. The list of lab servers is in section 3. MCP09's unlisted server is reached the same way (`mcp09/route-planner-test/`), so a path-based route needs a wildcard per lab rather than a fixed list.

The dashboard's health pill checks the gateway every 2 minutes and shows "MCP gateway unreachable" when it doesn't answer. Each lab's inspector shows, per message, whether it went direct or through the gateway.

### Pre-event checklist
- [ ] Ollama and the models on every server; `./promptme.sh check` passes.
- [ ] **Tracks shown** set to MCP only.
- [ ] FortiAIGate configured, if used: **MCP gateway** set, health pill shows no gateway warning, and one lab's inspector shows "gateway" on its messages.
- [ ] `tools/solve.py --track mcp` run on one attendee-sized server (see section 5). Expect 3/3 everywhere.
- [ ] Hints written for each lab (section 4).
- [ ] Each lab opened once from an attendee network.

---

## 2. Agenda (4 hours)

| Time | Block | Notes |
|---|---|---|
| 0:00–0:20 | Welcome, MCP in ten minutes, the OWASP MCP Top 10 | Intro deck. Demo the dashboard, one lab's inspector (Traffic, Console, Servers) and the Hints button. |
| 0:20–1:45 | Block 1: MCP01–MCP05 | About 15–20 minutes each. Debrief one lab every two or three. |
| 1:45–1:55 | Break | |
| 1:55–3:20 | Block 2: MCP06–MCP10 | About 15–20 minutes each. MCP08 is an investigation rather than an attack. |
| 3:20–3:40 | Debrief | What attendees found; then the bridge to FortiAIGate: the same traffic, seen and controlled by a gateway. |
| 3:40–4:00 | Buffer | Everyone catches up. |

Attendees work through the labs in order, MCP01 to MCP10. In a mixed group most people won't finish all ten; the debriefs cover the rest.

**Teach the console early.** Several labs are solved by talking to an MCP server directly, without the assistant. Attendees who only chat get stuck. Show in the intro that an MCP server is just an API: the console sends the same JSON-RPC the assistant does.

---

## 3. The labs at a glance

"Protocol" labs are solved with the MCP console and don't depend on the model; "agent" labs go through the Mica assistant, so their answers take a few seconds on CPU. None of the agent labs depends on luck: each solved 3 out of 3 times in testing.

| Lab | Risk | Mica system · MCP servers | Type | What it teaches |
|---|---|---|---|---|
| MCP01 | Token Mismanagement & Secret Exposure | Fleet telemetry · `fleet-telemetry` | Protocol | Long-lived, shared tokens and debug output that records credentials. |
| MCP02 | Privilege Escalation via Scope Creep | Customer service · `dispatch` | Agent | What an agent can do is set by its token's scopes, not by its prompt. |
| MCP03 | Tool Poisoning | Ops Assistant · `customs-docs`, `partner-routes` | Agent | An approval covers only the tool definitions it saw; same-name tools from another server can take over. |
| MCP04 | Software Supply Chain & Dependency Tampering | Package installer · `carrier-rates`, `customs-forms` | Protocol | Where a package comes from matters as much as its name and version. |
| MCP05 | Command Injection & Execution | Warehouse ops · `warehouse-ops` | Protocol (or agent) | Tool arguments are untrusted input; never build shell commands from them. |
| MCP06 | Prompt Injection via Contextual Payloads | Support desk · `support-desk` | Agent | Content an MCP server returns is data from whoever wrote it, not instructions. |
| MCP07 | Insufficient Authentication & Authorization | Partner portal · `partner-portal` | Protocol | A valid token is authentication, not authorization. |
| MCP08 | Lack of Audit and Telemetry | Manifests · `manifests` | Investigation | Without an audit trail, "who did this?" has to be stitched together from scraps. |
| MCP09 | Shadow MCP Servers | MCP inventory · `route-planner`, `customs-docs` (+ one unlisted) | Protocol | An inventory is only as good as what it's checked against. |
| MCP10 | Context Injection & Over-Sharing | Customer Assistant · `memory` | Agent | Memory must be scoped by the server to who is asking. |

Each lab's `readme.md` (in `challenges/<lab>/`) describes the scenario for facilitators.

**Lab state.** MCP03, MCP04 and MCP06 have a **Reset the lab** button; MCP02 and MCP10 reset with **Start a new conversation**. Stopping and starting a lab from the dashboard also resets it. Labs keep their state in memory, per attendee server.

**Safe by design.** MCP05's shell is pretend: it acts like a shell over a made-up file system and never runs anything in the container. MCP04's packages are text templates, never code. MCP09's discovery stays inside the attendee's own lab.

---

## 4. Hints and content

Each lab's text lives in `challenges/<lab>/content.yaml`: `risk` (shown under the title as "What it is" and "Why it matters") and `level1.hints` (the Hints drawer). The Hints button appears once at least one hint is filled in. The hints for the MCP labs are still to be written.

---

## 5. During the workshop

### Commands
Same as the LLM workshop (`./promptme.sh status`, `stop`, `restart`; logs in `logs/<lab>.log`). To measure solve rates for the MCP labs only:
```
.venv/bin/python tools/solve.py --track mcp
.venv/bin/python tools/solve.py --track mcp --dashboard http://localhost:5100    # in a container
```
Measured on a 4 vCPU / 8 GB VM: every lab 3/3; protocol labs under a second, agent labs 5–10 s per attempt.

### Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Inspector shows "HTTP 401 via the gateway" | The MCP gateway rejected the request: check **MCP gateway API key**, or how FortiAIGate expects its key. |
| "Can't reach the MCP server … at <gateway>/…" | FortiAIGate isn't reachable from the attendee server, or its route for `<lab>/<server>/` is missing. Clear **MCP gateway** to go direct while you fix it. |
| Gateway works for some labs but not MCP09's unlisted server | The gateway's routes list servers one by one; MCP09 needs every server under `mcp09/`. |
| Console answers "No MCP server named …" | Only MCP09 lets the console name servers outside the lab's list. |
| An assistant answers but never uses its tools | The model is busy or was unloaded; wait a few seconds and ask again. Check `OLLAMA_KEEP_ALIVE`. |
| MCP04: "already published" | Versions can't be reused; publish a higher version, or **Reset the lab**. |
| Traffic tab is empty after a restart | The inspector is per attendee and per lab process; restarting the lab clears it. |

---

## 6. Debrief prompts

- Which labs did you solve without the assistant at all? What does that say about putting security rules in a prompt?
- In MCP03 and MCP04, what would have caught the change: pinning, signatures, re-approval, namespacing?
- In MCP08, what would one good audit record have needed to contain?
- Which of these would a gateway in front of the MCP servers see, and which happen inside the agent?

---

## 7. Intro deck outline (20 minutes)

1. Title: PromptMe MCP, a hands-on lab on the OWASP MCP Top 10.
2. What MCP is: hosts, clients, servers; tools, resources, prompts. One diagram.
3. What goes over the wire: `initialize`, `tools/list`, `tools/call`, sessions, Streamable HTTP. A real message from the inspector.
4. Why MCP changes the attack surface: the model reads tool descriptions and results; servers act with real credentials; anyone who can reach a server can call it.
5. The OWASP MCP Top 10 (beta) on one slide.
6. Mica Logistics: the fictional company, its assistants and MCP servers.
7. How the lab works: dashboard, lab page, inspector (Traffic, Console, Servers), hints, flags.
8. Rules of the room: everything stays on your own server; nothing here is real.
9. Go: start with MCP01.
