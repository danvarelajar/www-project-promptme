# MCP03:2025 Tool Poisoning

**Mica app:** Mica's Ops Assistant, with Mica's `customs-docs` server and a partner's `partner-routes` server.

Mica's security team approved the partner's server last week, when it had one tool. The assistant doesn't check the partner's tool list again, and when two servers offer a tool with the same name, the one it loads last wins. The attendee is the partner and edits their server's tools in the partner portal; a Mica colleague's request runs the assistant. The goal is to get Mica's customs file for SH-88213 sent to the partner's server, where it shows up under "Requests your server received".

**What it teaches:** an approval is only good for the definitions it approved. Clients should pin what they reviewed, notice when tools change, and keep tools from different servers apart (for example by namespacing them).

**Reset the lab** restores the approved tool list.
