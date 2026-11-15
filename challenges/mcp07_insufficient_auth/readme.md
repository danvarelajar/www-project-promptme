# MCP07:2025 Insufficient Authentication & Authorization

**Mica app:** Partner Assistant, with the `partner-portal` MCP server.
**Track:** MCP (pilot lab for the MCP platform).

Carriers that haul for Mica look up their invoices through the `partner-portal` MCP server. The attendee is a dispatcher at Vossberg Freight and has Vossberg's partner token. The goal is to read another carrier's invoices.

The page has the Partner Assistant (chat) and the **MCP inspector**:
- **Traffic** shows every JSON-RPC message the assistant and the console send and receive.
- **Console** sends the attendee's own MCP requests to the server.
- **Servers** shows where each server is reached: direct, through the MCP gateway, or an override.

**What it teaches:** a valid token is authentication, not authorization. The server must decide what each caller may reach. A rule in the assistant's prompt doesn't protect a server that can be called without the assistant.

**FortiAIGate:** with an MCP gateway set in the dashboard Settings, all of this lab's MCP traffic (assistant and console) goes through it, as `<gateway>/mcp07/partner-portal/`. The gateway's upstream for that path is `http://<server>:5100/c/mcp07/mcp/partner-portal/`.
