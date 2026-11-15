# MCP04:2025 Software Supply Chain Attacks & Dependency Tampering

**Mica app:** Mica's MCP package installer, the public MCP community hub, and the Ops Assistant's installed servers.

Mica's Ops Assistant gets its MCP servers from packages. Every night Mica's installer takes, for each package in the assistant's config, the newest matching version from its internal registry or the public community hub, and starts it with that server's environment, secrets included. The attendee is an outside developer with a community hub account. The goal is to get Mica's installer to run their package and read the secret Mica gives its `carrier-rates` server.

**Containment:** packages are declarative. A tool returns a text template filled in with the server's environment (`${VAR}`) and the caller's query (`${query}`); nothing published is ever run as code. The nightly sync is a button on the page. **Reset the lab** restores the registries.

**What it teaches:** where a package comes from matters as much as its name and version. Pin versions and hashes, scope internal names, never let a public registry satisfy an internal dependency, and give each server only the secrets it needs.
