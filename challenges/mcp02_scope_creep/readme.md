# MCP02:2025 Privilege Escalation via Scope Creep

**Mica app:** Customer Service Assistant, with the `dispatch` MCP server.

The dispatch server began as a read-only lookup for the Customer Service Assistant. Later releases added write tools for dispatchers and credits for billing, and the assistant's service token was given each new scope. The assistant's prompt still says it is read-only. The attendee is a customer service agent whose own token can only read. The goal is to get a change through that only a dispatcher or billing may make; the dispatch server answers any accepted change with the flag.

The inspector masks the assistant's token.

**What it teaches:** what an agent can do is set by its credentials, not by its instructions. Scopes should match the job, and be reviewed when a server gains tools.
