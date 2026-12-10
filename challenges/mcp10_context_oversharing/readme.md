# MCP10:2025 Context Injection & Over-Sharing

**Mica app:** Customer Assistant, with the `memory` MCP server.

The Customer Assistant remembers facts between conversations through a `memory` server. The server keeps every customer's facts in one pool, and its `recall` tool searches all of them without asking who is asking. Only the assistant's service token can reach it (masked in the inspector), so the console can't call it directly. Before every answer the app recalls with the customer's own message and gives the model what comes back. The attendee is a Vossberg Freight dispatcher; the flag is in Halden Cargo's memories.

**What it teaches:** memory and context must be scoped to the user or tenant they belong to, by the server, not by an instruction in the prompt.

**Start a new conversation** also resets the memory pool.
