# MCP01:2025 Token Mismanagement & Secret Exposure

**Mica app:** Fleet Assistant, with the `fleet-telemetry` MCP server.

The attendee is a driver with a driver token, which only shows their own truck. The Fleet Assistant and a nightly report job use one operations service token, issued in 2023 with no expiry. The fleet-telemetry server is a development build with its debug features left on. The goal is to read the fleet report, which needs an operations token.

The inspector masks the assistant's own token, so the lab is about what the server exposes, not about reading the page's traffic.

**What it teaches:** long-lived, shared tokens and debug output that records credentials. Each one is survivable alone; together they hand over operations access.
