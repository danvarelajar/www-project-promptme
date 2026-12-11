# PromptMe MCP labs behind FortiAIGate: compatibility spec

Status: **draft, waiting for approval.** Nothing in this spec is built yet. One question is open (section 6).
Branch: `8.0.3`. Builds on [mcp-split-spec.md](mcp-split-spec.md).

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
- **MCP09:** the shadow server `route-planner-test` must be published by MCP09's endpoint, so it appears in FortiAIGate's tool list instead of having to be discovered. The lesson shifts from "find the unlisted server" to "the gateway configuration is the inventory".

## 4. FortiAIGate configuration per lab

| Lab endpoint | Servers it publishes (upstream `https://mcp.fortinet.demo:7100/…`) | Fixed token to configure per server | Effect behind FortiAIGate |
|---|---|---|---|
| MCP01 | `/mcp01/fleet-telemetry/` | see section 6 | **open question** |
| MCP02 | `/mcp02/dispatch/` | the assistant's token `svc_cs_assistant_b83f19d2c6` | Works. The Console also gets the assistant's scopes, so `issue_credit` from the Console is a shortcut. |
| MCP03 | `/mcp03/customs-docs/`, `/mcp03/partner-routes/` | none | Shadowing blocked by prefixes (section 3.3). |
| MCP04 | `/mcp04/carrier-rates/`, `/mcp04/customs-forms/` | none | Works: the attack is in the registry, before FortiAIGate. |
| MCP05 | `/mcp05/warehouse-ops/` | none | Works; FortiAIGate may block the shell metacharacters, which is the point. |
| MCP06 | `/mcp06/support-desk/` | none | Depends on resource templates (section 5). |
| MCP07 | `/mcp07/partner-portal/` | Vossberg's token `pp_live_7f3c91d4a2e8b605` | Works unchanged. |
| MCP08 | `/mcp08/manifests/` | none | Works (resources mapped). |
| MCP09 | `/mcp09/route-planner/`, `/mcp09/customs-docs/`, `/mcp09/route-planner-test/` | analyst token `sec_audit_41d7c0e9b25a` on the first two; none on the test server | Works; discovery changes (section 3.3). |
| MCP10 | `/mcp10/memory/` | the assistant's token `svc_custassist_51c0e7a92d` | Works. The Console can also call `recall` directly. |

## 5. Resources (MCP06, MCP08, MCP01)
FortiAIGate rewrites resource URIs to `faig-mcp://<id>/<base64url(original)>`. Fixed resources (MCP01, MCP08) are listed, so PromptMe can map them. MCP06 reads each ticket as `ticket://T-3101` from a template: PromptMe would build `faig-mcp://<id>/<base64url("ticket://T-3101")>`, with `<id>` taken from that endpoint's listings, **if FortiAIGate passes templated reads through.** If it doesn't, MCP06's triage in FortiAIGate mode reads tickets with a tool instead (a small change to MCP06's server).

## 6. Open question: MCP01
MCP01's attack is "find the leaked service token and use it". Behind FortiAIGate the attendee can't send a token: the server always gets the one configured. With the driver token configured, the lab can't be solved; with the service token, there's nothing to solve. Options:
- **Direct-only:** MCP01 uses the local servers even with Via FortiAIGate on, and says so in its inspector.
- **Redesign for FortiAIGate:** for example, `fleet_report` also accepts the operations token as a tool argument (a pattern real MCP servers do use), so the leaked token is used through FortiAIGate. I'd write the exact change before building it.

## 7. Phases (each needs your go-ahead)
1. **A FortiAIGate stand-in** that behaves as in section 1 (prefixes, gateway session, banner, resource rewriting, fixed backend tokens), so every change can be tested here before your dry run.
2. **Client and Settings** (sections 3.1–3.2), with MCP02, MCP05, MCP07 and MCP10 tested through the stand-in.
3. **Labs:** MCP03, MCP04, MCP06, MCP08, MCP09 (and MCP01 once section 6 is decided).
4. **Docs:** the FortiAIGate configuration table (section 4) in the facilitator guide, `mcp-server.sh endpoints` printing it per lab, README.
