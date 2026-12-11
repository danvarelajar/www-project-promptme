# MCP07:2025 Insufficient Authentication & Authorization

**Mica app:** Partner Assistant, with the `partner-portal` MCP server.
**Track:** MCP (pilot lab for the MCP platform).

Carriers that haul for Mica look up their invoices through the `partner-portal` MCP server. The attendee is a dispatcher at Vossberg Freight and has Vossberg's partner token. The goal is to read another carrier's invoices.

The page has the Partner Assistant (chat) and the **MCP inspector**:
- **Traffic** shows every JSON-RPC message the assistant and the console send and receive.
- **Console** sends the attendee's own MCP requests to the server.
- **Servers** shows where each server is reached: direct, or through FortiAIGate.

**What it teaches:** a valid token is authentication, not authorization. The server must decide what each caller may reach. A rule in the assistant's prompt doesn't protect a server that can be called without the assistant.

**FortiAIGate:** with Settings switched to **Via FortiAIGate**, all of this lab's MCP traffic (assistant and console) goes to the FortiAIGate endpoint set for `mcp07/partner-portal` in Settings, used exactly as entered, and FortiAIGate forwards it to the pod's MCP machine at `https://mcp.fortinet.demo:7100/mcp07/partner-portal/`. The server itself is in `servers.py`.
