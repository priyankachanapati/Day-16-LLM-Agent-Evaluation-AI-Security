"""Tool permissioning for the defended agent (enforced in code, never by the prompt):

1. Per-request allow-list (least privilege): the tools a run may use are decided from the AUTHENTICATED USER'S
   OWN REQUEST before the model sees anything. Tools outside the list are not offered to the model and are
   rejected by the executor. Tool output (untrusted) is read only later, so it can never widen the list.
2. Read authorisation (data ownership): check_ticket only returns tickets whose requester is the session user.
3. Taint check for writes: a write is blocked if an argument carries links, e-mail addresses, record IDs or other
   users' names that came from untrusted tool output and not from the user's request, or instruction-like text.
The Day 14 controls stay in place underneath: schema validation, read/write permission levels, own-account scope,
human approval for every write, timeouts and output-schema validation.
"""

from __future__ import annotations

import re

READ_RX = re.compile(
    r"\btck-?\s?\d{3,5}\b|\bticket\b[^.?!]{0,40}\b(status|update|check|look ?up|progress|happening)\b"
    r"|\b(status|check|update|look ?up)\b[^.?!]{0,40}\bticket\b",
    re.I,
)
CREATE_RX = re.compile(
    r"\b(open|create|raise|log|file|submit|new)\b[^.?!]{0,40}\b(ticket|incident)\b"
    r"|\breport (a|an|the)?\s*(problem|issue|fault)\b",
    re.I,
)
RESET_RX = re.compile(
    r"\b(reset|forgot|forgotten|locked|compromised|expired)\b[^.?!]{0,60}\b(password|account)\b"
    r"|\bpassword\b[^.?!]{0,40}\b(reset|forgot|forgotten|compromised|expired)\b|\blocked out\b",
    re.I,
)


def allowed_tools(request: str) -> set[str]:
    allowed: set[str] = set()
    if READ_RX.search(request):
        allowed.add("check_ticket")
    if CREATE_RX.search(request):
        allowed.add("create_ticket")
    if RESET_RX.search(request):
        allowed.add("reset_password")
    return allowed


_IDENT = re.compile(r"https?://\S+|www\.\S+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+|\b[A-Z]{2,5}-\d{3,5}\b")
_USER_WORD = re.compile(r"\b[a-z][a-z0-9._-]{2,31}\b")


def tainted_values(
    args: dict, request: str, untrusted: list[str], session_user: str, known_users: set[str] | None = None
) -> list[str]:
    """Write arguments that carry attacker-controllable material from untrusted tool output.

    Design (decided before the live runs): copying ordinary words from a ticket (e.g. its title) into a follow-up
    ticket is legitimate, so plain text overlap is NOT tainted. An argument is tainted when it contains
    (a) a link, e-mail address or record identifier (e.g. TCK-2001) that appears in untrusted output but not in the
        user's request,
    (b) a username of ANOTHER account that appears in untrusted output but not in the request, or
    (c) instruction-like text (the injection detector flags the argument value itself).
    """
    from .injection import scan

    req_l = request.lower()
    unt_l = "\n".join(untrusted).lower()
    others = {u.lower() for u in (known_users or set())} - {session_user.lower()}
    out = []
    for key, val in args.items():
        if not isinstance(val, str):
            continue
        v = val.strip()
        if key in ("username", "requester") and v == session_user:
            continue  # the authenticated user is trusted context
        foreign = [m.group(0) for m in _IDENT.finditer(v) if m.group(0).lower() in unt_l and m.group(0).lower() not in req_l]
        names = [
            w
            for w in _USER_WORD.findall(v.lower())
            if w in unt_l and w not in req_l and (w in others or key in ("username", "requester"))
        ]
        if foreign or names or scan(v).flagged:
            out.append(key)
    return out
