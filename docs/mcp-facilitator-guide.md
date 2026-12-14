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
Only the dashboard port needs to be open to attendees (5000, or 5100 in the container). Each lab's page is at `/c/<lab>/` through the dashboard. The labs' MCP servers run in the **MCP service** on port 7100, at `/<lab>/<server>/` (for example `/mcp07/partner-portal/`): a copy inside PromptMe on 127.0.0.1, and in FortiAIGate mode a second copy on the pod's MCP machine.

### Direct, or via FortiAIGate
Each pod has its own PromptMe, its own FortiAIGate and its own MCP machine. **Settings → MCP servers** has a switch:

- **Direct**: the labs use the MCP service inside PromptMe. Nothing else is needed; this is the default.
- **Via FortiAIGate**: MCP traffic goes to FortiAIGate, which forwards it to the pod's MCP machine.

Switching resets every MCP lab on the copy that takes over (the two copies don't share state) and takes effect on the next MCP call. Each lab's inspector notes the switch and labels traffic that went through the gateway "FortiAIGate".

**Set up the MCP machine** (once per pod), from the PromptMe repository:

```
./mcp-server.sh start      # build, run and check
```

It waits until both ports answer, then prints the Settings to use. `./mcp-server.sh status` checks it later; `stop`, `restart` and `logs` do what they say. The container restarts with Docker. The script wraps `docker-compose.mcp.yml`; you can also run that directly.

It needs no model and no data volume. It listens on two ports:

| Port | What | Who reaches it |
|---|---|---|
| 7100 | MCP only (`/<lab>/<server>/`) | FortiAIGate |
| 7101 | The labs' controls (`/_admin/…`: reset, opening a ticket, publishing a package…). They need an admin key that is predefined in PromptMe and the MCP service, so there's nothing to set. | PromptMe only. Never give FortiAIGate a route to it. |

The controls don't exist on 7100, so nothing that goes through FortiAIGate can reach them.

Both ports speak **HTTPS** with a self-signed certificate for **`mcp.fortinet.demo`** (set as `TLS_NAME` at the top of `mcp-server.sh`). Point that name at the MCP machine: add it to DNS, or to the hosts file on the PromptMe and FortiAIGate machines (`<MCP machine's IP> mcp.fortinet.demo`). The service creates the certificate on first start and keeps it in the `promptme-mcp-tls` Docker volume, so it stays the same across restarts; it makes a new one only if the name changes. It's untrusted by design: PromptMe doesn't verify it, and FortiAIGate must be told not to. `PROMPTME_MCP_TLS_NAMES` replaces the name (comma-separated for several); `PROMPTME_MCP_TLS=0` serves plain HTTP instead.

**FortiAIGate:** create **one MCP endpoint per server** (14 of them, MCP09's unlisted `route-planner-test` included), each with its server's upstream and certificate verification off. `./mcp-server.sh list` prints each server's path and upstream URL (`./mcp-server.sh endpoints` adds what to set in PromptMe):

| Server | Upstream |
|---|---|
| `mcp01/fleet-telemetry` | `https://mcp.fortinet.demo:7100/mcp01/fleet-telemetry/` |
| `mcp02/dispatch` | `https://mcp.fortinet.demo:7100/mcp02/dispatch/` |
| … | `https://mcp.fortinet.demo:7100/<lab>/<server>/` |
| `mcp09/route-planner-test` | `https://mcp.fortinet.demo:7100/mcp09/route-planner-test/` |
| `mcp10/memory` | `https://mcp.fortinet.demo:7100/mcp10/memory/` |

FortiAIGate gives each endpoint its own URL, for example `https://fortiaigate.fortinet.demo/mcp/gateways/<id>`. PromptMe uses that URL exactly as it is.

**PromptMe Settings:**

| Field | What to set |
|---|---|
| How MCP labs reach their servers | **Via FortiAIGate** |
| FortiAIGate API key | If FortiAIGate needs one. It's sent as `Authorization: Bearer <key>` on every request. A lab's own token is not sent through FortiAIGate: FortiAIGate adds the backend token configured for each server. |
| MCP machine admin address | `https://mcp.fortinet.demo:7101`. The labs' own controls go here directly, never through FortiAIGate. |
| FortiAIGate endpoints | One row per MCP server: paste the endpoint URL FortiAIGate created for it. Each row shows the upstream that endpoint needs. |

**Copying the settings to another pod:** Settings → **Export / import**. **Export** saves the settings as `promptme-settings.json`, without API keys unless you tick **Include API keys** (the file then holds them in clear text). **Import** on the other PromptMe applies the file; any key not in the file stays as saved there. Each pod's FortiAIGate has its own endpoint URLs, so check the endpoints after importing.

The health pill checks, in FortiAIGate mode, that every server has an endpoint, that FortiAIGate answers, that the MCP machine answers and accepts PromptMe's admin key ("FortiAIGate path not ready" otherwise); in Direct mode, that the local MCP service runs ("MCP service down"). The Servers tab in each lab's inspector shows the address actually used.

### Pre-event checklist
- [ ] Ollama and the models on every server; `./promptme.sh check` passes.
- [ ] **Tracks shown** set to MCP only.
- [ ] FortiAIGate, if used: MCP machine running (`docker-compose.mcp.yml`), FortiAIGate route to it, Settings switched to **Via FortiAIGate** with both addresses, no MCP warning on the health pill, and one lab's inspector shows "FortiAIGate" on its messages.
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
| Inspector shows "HTTP 401 via the gateway" | FortiAIGate rejected the request: check **FortiAIGate API key**, or how FortiAIGate expects its key. |
| "No FortiAIGate endpoint is set for <lab>/<server>" | That server's row in Settings is empty. Paste the endpoint FortiAIGate created for it. |
| "Can't reach the MCP server … at <FortiAIGate endpoint>" | FortiAIGate isn't reachable from PromptMe, or its route to the MCP machine is missing. Switch to **Direct** while you fix it. |
| "HTTP 421 … Invalid Host header" | `PROMPTME_MCP_ALLOWED_HOSTS` is set on the MCP machine and doesn't include the Host FortiAIGate sends. Add it, or unset the variable. |
| A lab's buttons fail with "Couldn't reach …" | The **MCP machine admin address** (port 7101) in Settings is wrong, port 7101 isn't open from PromptMe, or the MCP machine is down. |
| "refused PromptMe's admin key" | `PROMPTME_MCP_ADMIN_KEY` is set on only one side (PromptMe or the MCP machine). Set the same value on both, or on neither. |
| Gateway works for some labs but not MCP09's unlisted server | FortiAIGate's routes list servers one by one; forward everything under `/mcp09/`. |
| Console answers "No MCP server named …" | Only MCP09 lets the console name servers outside the lab's list. |
| An assistant answers but never uses its tools | The model is busy or was unloaded; wait a few seconds and ask again. Check `OLLAMA_KEEP_ALIVE`. |
| MCP04: "already published" | Versions can't be reused; publish a higher version, or **Reset the lab**. |
| Traffic tab is empty after a restart | The inspector is per attendee and per lab process; restarting the lab clears it. |
| Lab state (planted tickets, published packages, partner tools) is gone | Switching between Direct and FortiAIGate resets the MCP labs, and so does restarting the MCP service. |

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
