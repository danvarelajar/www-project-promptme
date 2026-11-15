# MCP08:2025 Lack of Audit and Telemetry

**Mica app:** the `manifests` MCP server, investigated with the MCP console. No assistant.

Overnight, the consignee address on manifest MN-4471 changed through the `manifests` server, which keeps no audit trail. The attendee investigates with the server's tools (manifest and change history) and resources (application log, access log, session table) and submits a finding: the client, the MCP session and the tool. A correct finding returns the flag.

**What it teaches:** a usable audit record ties each tool call to a client, a session, a user and its arguments, in one place. Without it, an investigation has to stitch the answer together from logs that were never meant for it, and often can't.
