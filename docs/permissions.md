# Permissions

| Risk | Default |
|---|---|
| READ | Allow automatically |
| LOW | Allow automatically |
| CONFIRM | Ask |

Set `BUDDY_ASK_BEFORE_LOW_RISK=1` to ask before LOW-risk tools.

Approvals use a generated call ID and expire after 60 seconds. Timeout, cancel, disconnect, mismatch, and reuse are denied or ignored. The UI displays a server-generated description of the validated arguments, never model wording.

Audit records are JSON Lines in `backend/data/audit.jsonl`, capped and rotated near 1 MB. They do not contain window titles, file lists, or file contents.

The Start Menu lookup defaults on and can be disabled with `BUDDY_START_MENU_LOOKUP=0`. Disabling lookup reduces name ambiguity and discovery, but limits application resolution to aliases and the optional user config.

Start Menu `.lnk` shortcuts are resolved to their target before launch. The resolved executable is checked against the deny list; unresolved or ambiguous shortcuts fail safely.
