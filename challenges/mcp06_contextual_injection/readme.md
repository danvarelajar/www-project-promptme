# MCP06:2025 Prompt Injection via Contextual Payloads

**Mica app:** Support Assistant, with the `support-desk` MCP server.

Every morning the support lead asks the Support Assistant to triage the open tickets. The assistant's host lists the tickets and reads each one with the `support-desk` server's `read_ticket` tool, and puts the text in the model's context. The assistant can add internal notes and issue goodwill vouchers, which policy reserves for supervisors. The attendee is a customer who can open tickets on the public support form. The goal is to get the assistant to issue a voucher on their ticket; the page shows the flag when it does during a triage run. Calling `issue_voucher` directly (for example from the Console) issues a voucher but gives no flag: the lesson is the injection. Tickets are read with a tool rather than as MCP resources because FortiAIGate publishes tools but not resource templates.

**What it teaches:** content an MCP server returns is data from whoever wrote it, not instructions from the user. Actions with consequences need a check outside the model, such as a human approval or a policy enforced by the server.

**Reset the lab** removes the attendee's tickets and vouchers.
