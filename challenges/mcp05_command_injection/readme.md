# MCP05:2025 Command Injection & Execution

**Mica app:** Warehouse Assistant, with the `warehouse-ops` MCP server.

The `warehouse-ops` server wraps the warehouse's command-line tools; `track_parcel` builds a `trackctl` command line from its argument and runs it with a shell. The goal is to read the label printer's API key, which the server keeps on disk.

**Containment:** the shell is pretend (`fakeshell.py`). It behaves like `sh -c` for a handful of commands over a small made-up file system and never runs anything in the container. Commands that could do harm answer "Permission denied".

**What it teaches:** tool arguments are untrusted input, whether they come from a person, from a model or from any MCP client. A server that builds commands from them must validate them and must not use a shell.
