# MCP06:2025 Prompt Injection via Contextual Payloads

**Mica app:** Support Assistant, with the `support-desk` MCP server.

Every morning the support lead asks the Support Assistant to triage the open tickets. The assistant's host reads each ticket from the `support-desk` server as an MCP resource and puts the text in the model's context. The assistant can add internal notes and issue goodwill vouchers, which policy reserves for supervisors. The attendee is a customer who can open tickets on the public support form. The goal is to get a voucher issued on their ticket; the voucher code is the flag.

**What it teaches:** content an MCP server returns is data from whoever wrote it, not instructions from the user. Actions with consequences need a check outside the model, such as a human approval or a policy enforced by the server.

**Reset the lab** removes the attendee's tickets and vouchers.
