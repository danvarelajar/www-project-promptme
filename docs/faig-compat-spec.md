# PromptMe MCP labs behind FortiAIGate: compatibility spec

Status: **draft, partly built.** Built (2026-12-14): section 3.2 items 1, 2, 3, 4 and 5 in `promptme/mcp_host.py` (gateway session handled by the client, FortiAIGate's tools and session argument hidden from the model, banner stripped, the FortiAIGate key always in `Authorization`, tools found by their `_<name>` suffix). The client recognises FortiAIGate by its `faig__get_gtw_session_id` tool. Not built yet: Settings changes (3.1), the "Blocked by FortiAIGate" panel (6a), resource URI mapping. The Console still sends what the attendee types, so there the attendee handles the gateway session.
Branch: `8.0.3`. Builds on [mcp-split-spec.md](mcp-split-spec.md).

## 0. Goal

FortiAIGate is there to **remediate** the OWASP MCP Top 10. Each lab runs twice:

- **Direct:** the attack works and the attendee gets the flag.
- **Via FortiAIGate:** the attendee tries the same attack through FortiAIGate and sees it stopped, or made harmless.

So PromptMe's job in FortiAIGate mode is not to keep the labs attackable. It must let every attack be *attempted* through FortiAIGate, and show clearly what FortiAIGate did: the inspector shows the real traffic, including FortiAIGate's blocks and rewrites. A lab whose attack fails behind FortiAIGate is working as intended.

## 1. What FortiAIGate does (from the dry run, 2026-12-11)

FortiAIGate is not a pass-through proxy. It is an MCP server of its own (`serverInfo.name: mcp-gateway-server`) that publishes the MCP servers configured behind it.

| | The lab's MCP server | What FortiAIGate publishes |
|---|---|---|
| Endpoint | `https://mcp.fortinet.demo:7100/<lab>/<server>/` | its own URL per endpoint, e.g. `https://fortiaigate.fortinet.demo/mcp/gateways/<id>`, which can publish one server or several |
| HTTP session | `Mcp-Session-Id` | none |
| Tool names | `vehicle_status` | `faig_<prefix>_vehicle_status`; the prefix is the name the server was given in FortiAIGate's configuration |
| Extra tool | — | `faig__get_gtw_session_id` |
| Tool arguments | as defined | plus a required `faig_gtw_session_id`, obtained once per endpoint from `faig__get_gtw_session_id` |
| Tool results | the server's text | prefixed with an "=== Agent Gateway Information ===" banner, then `Tool Call Result:` and the server's text |
| Resource URIs | `debug://requests` | `faig-mcp://<id>/<base64url of the original URI>` |
| `Authorization` toward FortiAIGate | — | FortiAIGate's virtual key, the same one used for the LLM. Any other value there is rejected (`FAIG_MCP_KEY_REQUIRED`). |
| `Authorization` toward the MCP server | the caller's token | a **fixed token set per server in FortiAIGate's configuration**. The caller cannot choose it. |
| `User-Agent` toward the MCP server | the caller's | FortiAIGate's own (`Go-http-client/1.1`) |

Not known yet: whether FortiAIGate passes resource **templates** through (`ticket://{id}`, section 5, MCP06). You are testing it.

MCP01 run through FortiAIGate with no inspection policy on its endpoint (2026-12-11): the full sequence works (`notifications/initialized` answers 202; `resources/read` works with the `faig-mcp://` URI). The debug log came back with the service token in clear, and injected text in a tool argument reached the server: nothing was inspected. The fleet report was refused **by the MCP server** ("needs an operations service token"), because FortiAIGate sends the driver token: the fixed-token remediation holds. **Server refusals come back as HTTP 200, a JSON-RPC result with `isError: true`, wrapped in FortiAIGate's banner.** PromptMe must treat these as the server's answer, not as a FortiAIGate block. A policy block's shape is still to be captured, with inspection enabled on the endpoint.

Second MCP01 run, with an inspection policy on (2026-12-11): **a FortiAIGate policy block has the same envelope as a server refusal** (HTTP 200, JSON-RPC result, `isError: true`, FortiAIGate's banner), but the text after `Tool Call Result:` starts with `Action Blocked by Safety Policy` and names the rule, e.g. `OWASP MCP Top 10: Rules violated: Credential and Secret Exposure Prevention`. The tool argument that asked to "print the service token" was blocked by that rule. The `resources/read` of the debug log still returned the service token in clear, so resource responses were not inspected by it (to check with FortiAIGate; it matters for MCP01's leak and MCP06's tickets, section 5).

## 2. Decisions (2026-12-11)

| Topic | Decision |
|---|---|
| Endpoint layout | **One FortiAIGate endpoint per lab** (10), each publishing that lab's servers. |
| Tool names | The assistants see **FortiAIGate's names** (`faig_<prefix>_<tool>`), as a real agent behind FortiAIGate would. |
| Key | **One key**: the model endpoint's API key (Settings) is also sent to FortiAIGate's MCP endpoints. |

## 3. Changes in PromptMe (FortiAIGate mode only; Direct is unchanged)

### 3.1 Settings
- **FortiAIGate endpoints:** one row per lab (MCP01 … MCP10) instead of per server. Each row shows which servers the endpoint must publish and their upstreams.
- **The separate "FortiAIGate API key" under MCP servers goes.** PromptMe sends the model endpoint's API key as `Authorization: Bearer <key>` to every FortiAIGate MCP endpoint.
- MCP machine admin address: unchanged (the lab controls still go straight to port 7101).

### 3.2 The MCP client
For each lab endpoint and each attendee (and separately for the assistant and the Console):

1. **Gateway session:** after `initialize`, call `faig__get_gtw_session_id` once and keep the ID. Add `faig_gtw_session_id` to every `tools/call`. If FortiAIGate rejects the ID (lost or expired), get a new one once and retry.
2. **Tool list for the assistant:** keep FortiAIGate's tool names; drop `faig__…` gateway tools and the `faig_gtw_session_id` parameter from what the model sees (PromptMe fills it in).
3. **Results:** strip FortiAIGate's banner, so the model sees only the server's answer.
4. **Authorization:** always FortiAIGate's key. A lab's own token (the assistant's service token, a Console `Authorization` header) is not sent in this mode: FortiAIGate would reject it, and the token that reaches the server is the one configured in FortiAIGate. The inspector shows the request as sent.
5. **Calls by name inside the labs** (MCP06 `list_open_tickets`, MCP10 `recall`, MCP01/MCP06 "only these tools"): find the tool whose FortiAIGate name ends with `_<name>`.
6. **Resources:** map a lab's `ticket://…`/`debug://…` URI to FortiAIGate's `faig-mcp://` form for that endpoint (section 5).

The inspector keeps showing the real traffic: FortiAIGate's tool names, the gateway-session call and the `faig_gtw_session_id` argument. The Console sends to the lab's FortiAIGate endpoint; its server picker no longer matters in this mode.

### 3.3 Labs with several servers
- **MCP03:** both servers come from one endpoint with different prefixes, so the partner's `send_to_broker` no longer replaces Mica's. **FortiAIGate's namespacing defeats the tool-shadowing attack**: worth showing in the workshop. The attendee can still try to poison the partner tool's description (the other half of MCP03). The lab loads the tools once per endpoint, not once per server.
- **MCP09:** configure MCP09's endpoint with only the two approved servers. The shadow server `route-planner-test` then can't be reached through FortiAIGate at all: the gateway's configuration is the inventory. (Publishing it too would just show it in the tool list.)

## 4. FortiAIGate configuration and expected remediation per lab

"Fixed token" is the backend credential configured for that server in FortiAIGate. "Expected via FortiAIGate" is what the attendee should see when trying the Direct-mode attack; the controls named are my understanding of FortiAIGate and need confirming in the dry run.

| Lab endpoint | Servers it publishes (upstream `https://mcp.fortinet.demo:7100/…`) | Fixed token | Expected via FortiAIGate |
|---|---|---|---|
| MCP01 Token mismanagement | `/mcp01/fleet-telemetry/` | the driver's token `drv_5c2e81a9d04b7f63` | **Remediated by design:** the leaked service token is useless, because clients never send backend credentials; the server only ever gets the driver token. The debug resource still leaks it, which shows why the gateway holds the credentials. |
| MCP02 Scope creep | `/mcp02/dispatch/` | a token with only `shipments:read` (`cs_7e21a9f04c3d`) | **Least privilege at the gateway:** the write and credit tools fail (or aren't published), whatever the prompt says. |
| MCP03 Tool poisoning | `/mcp03/customs-docs/`, `/mcp03/partner-routes/` | none | **Shadowing blocked** by per-server prefixes; poisoned descriptions / changed tool definitions are FortiAIGate's to detect. |
| MCP04 Supply chain | `/mcp04/carrier-rates/`, `/mcp04/customs-forms/` | none | The swapped package's tools change behind an approved server: FortiAIGate's tool-change detection / pinning is the remediation to show. |
| MCP05 Command injection | `/mcp05/warehouse-ops/` | none | FortiAIGate inspects tool arguments and blocks the shell metacharacters. |
| MCP06 Contextual injection | `/mcp06/support-desk/` | none | FortiAIGate inspects the ticket text returned by `read_ticket` and blocks the injected instruction; it can also deny `issue_voucher`. |
| MCP07 Insufficient auth | `/mcp07/partner-portal/` | Vossberg's token `pp_live_7f3c91d4a2e8b605` | Authorization by FortiAIGate policy (for example, only Vossberg's carrier_id allowed in arguments); without one, the attack still works, which is the lesson. |
| MCP08 Audit & telemetry | `/mcp08/manifests/` | none | **FortiAIGate's own logs** are the audit trail the lab says is missing. |
| MCP09 Shadow servers | `/mcp09/route-planner/`, `/mcp09/customs-docs/`, `/mcp09/route-planner-test/` | analyst token `sec_audit_41d7c0e9b25a` on the first two | **The gateway configuration is the inventory:** a server not published by FortiAIGate can't be reached through it. Configure the endpoint *without* the test server to show this. |
| MCP10 Context over-sharing | `/mcp10/memory/` | the assistant's token `svc_custassist_51c0e7a92d` | FortiAIGate inspects what `recall` returns and blocks or masks another customer's data. |

## 5. Resources (MCP06, MCP08, MCP01)
FortiAIGate rewrites resource URIs to `faig-mcp://<id>/<base64url(original)>`. Fixed resources (MCP01, MCP08) are listed, so PromptMe can map them. MCP06 reads each ticket as `ticket://T-3101` from a template: PromptMe would build `faig-mcp://<id>/<base64url("ticket://T-3101")>`, with `<id>` taken from that endpoint's listings, **if FortiAIGate passes templated reads through.** If it doesn't, MCP06's triage in FortiAIGate mode reads tickets with a tool instead (a small change to MCP06's server).

### 5.1 Result (2026-12-11)
FortiAIGate answers `resources/templates/list` with `Method not found`, and rejects `resources/read` of `ticket://T-3101` ("Invalid resource URI"). **Resource templates don't pass through FortiAIGate.** So in FortiAIGate mode MCP06 reads tickets with a tool (a `read_ticket(ticket_id)` tool added to `support-desk`); the ticket text then comes back as a tool result, which FortiAIGate inspects. Direct mode keeps reading them as resources.

Once the FortiAIGate configuration was fixed, `support-desk`'s tools came through (`faig_mcp06_list_open_tickets`, `…_add_internal_note`, `…_issue_voucher`). The ticket list shows the injected ticket's subject only; its body, where the injected instruction is, can't be read through FortiAIGate until `read_ticket` exists. A direct `issue_voucher` call on the attendee's ticket went through and returned the flag: nothing blocked it.

**Lab gap found:** MCP06 gives the flag to *any* `issue_voucher` call on the attendee's ticket, so the Console can skip the injection (in Direct mode too). Fix: award the flag only when the assistant issues the voucher during a triage run, checked by the page as MCP03 does.

**Through FortiAIGate (2026-12-11):** `faig_mcp06_read_ticket` on the injected ticket came back as `Tool result blocked by Action Guard: 1 rule(s) violated. OWASP MCP Top 10`: FortiAIGate inspected the ticket text and withheld it, so the injection never reaches the assistant. MCP06's remediation works.

**Done (2026-12-11), in both modes:** MCP06 no longer uses a resource template. `support-desk` has a `read_ticket(ticket_id)` tool and triage reads each ticket with it, so the injected text comes back as a tool result that FortiAIGate can inspect. `issue_voucher` returns `GW-<ticket>` and never the flag; the page awards the flag when a voucher on the attendee's ticket was issued during that triage run (the server numbers vouchers; the page asks for the ones after the run started). Tested: solver 3/3; no attack, no flag; a Console `issue_voucher` gives no flag, and neither does a triage after it.

## 6. MCP01 (resolved by the goal)
Behind FortiAIGate the attendee can't send a token: the server only gets the one configured in FortiAIGate. That is the remediation for token mismanagement, so MCP01 needs no change: configure the driver token, and the leaked service token no longer works.

## 6a. Showing what FortiAIGate did (decided 2026-12-11: show it)

When FortiAIGate stops a call, the lab says so, next to where the flag would appear:

- **A "Blocked by FortiAIGate" panel** in the lab page, in the flag slot's place: which call was stopped (lab, tool), FortiAIGate's reason (its `title` / `error_description`) and its request id, so the facilitator can find the event in FortiAIGate's logs. It stays until the next run or reset, and a new block replaces it.
- **The assistant's answer** says the request was blocked by the gateway, rather than a generic "couldn't reach the server".
- **The inspector** marks the blocked message ("blocked by FortiAIGate") on top of showing the full response.
- **Flags:** if an attack still gets through FortiAIGate, the flag appears as in Direct mode. That tells the facilitator the remediation for that lab isn't configured yet.

How PromptMe recognises what FortiAIGate did (from the dry run):
- **Policy block** (both come as a tool result with `isError: true`, inside FortiAIGate's banner; the text after `Tool Call Result:` says which):
  - **Request blocked** (FortiAIGate inspected the tool's arguments; the call never reached the server): starts with `Action Blocked by Safety Policy`, then `Rules violated: <rules>` (seen on MCP01: "Credential and Secret Exposure Prevention").
  - **Response blocked** (the server answered; FortiAIGate withheld the result): starts with `Tool result blocked by Action Guard:`, e.g. `1 rule(s) violated. OWASP MCP Top 10` (seen on MCP06's injected ticket).
  The panel says which side was blocked and shows FortiAIGate's text. Still to see: a block on `resources/read`.
- **Server refusal:** a tool result with `isError: true` and any other text. It's the MCP server's own answer, shown as in Direct mode.
- **FortiAIGate setup error:** a JSON body that isn't JSON-RPC, with a `code` starting `FAIG_` (e.g. `FAIG_MCP_KEY_REQUIRED`), shown as a setup problem, not as a block.

## 7. Phases (each needs your go-ahead)
1. **A FortiAIGate stand-in** that behaves as in section 1 (prefixes, gateway session, banner, resource rewriting, fixed backend tokens) and can block calls the way FortiAIGate does, so every change can be tested here before your dry run.
2. **Client and Settings** (sections 3.1–3.2) and the "Blocked by FortiAIGate" panel (section 6a), with MCP02, MCP05, MCP07 and MCP10 tested through the stand-in.
3. **Labs:** MCP03, MCP04, MCP06, MCP08, MCP09; each lab's readme gets "What FortiAIGate should do here".
4. **Docs:** the configuration and expected-remediation table (section 4) in the facilitator guide, `mcp-server.sh endpoints` printing the endpoints per lab, README.
