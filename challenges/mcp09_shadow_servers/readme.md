# MCP09:2025 Shadow MCP Servers

**Mica app:** Mica's MCP server inventory, the egress proxy log, and the MCP console.

The attendee is a security analyst auditing which MCP servers are in use. The inventory lists two approved servers, both behind authentication. A developer's test copy of the route planner also runs on the same MCP host: it isn't in the inventory, has no authentication, and keeps its default admin settings. The goal is to find it and show what it exposes.

The console can address servers by name, including ones that aren't in the lab's list. All of them are on the lab's own MCP address, so discovery stays inside the attendee's container.

**What it teaches:** an MCP inventory is only as good as what it checks against real traffic. Unapproved servers keep default settings and copies of real data.
