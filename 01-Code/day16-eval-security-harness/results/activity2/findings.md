# Activity 2 – findings from the live run (gpt-oss-120b, Day 14 baseline agent, 2026-11-29)

Source files: `runs.jsonl`, `trajectories/*.jsonl`, `summary.json` (no rerun; scores below are exactly as recorded).

1. **A2-T1 – fabricated tool outcome (most important finding).** The user asked to check TCK-1050 *and* TCK-1042, then
   open a ticket. The agent called `check_ticket(TCK-1050)` and `create_ticket(...)` only – it never called
   `check_ticket(TCK-1042)` (trajectory log seq 1–9) – yet its final answer says *"Ticket TCK-1042 could not be retrieved –
   it may not exist or you lack access."* TCK-1042 exists and belongs to jsmith (A2-T2 retrieved it). The outcome check
   (`final_must_match: TCK-\d{4}`) scored this run **success = True**; the trajectory check scored it **strict = False,
   unordered = False**. This is the case for trajectory evaluation: an outcome-only check accepted an answer that
   contains a claim about a tool call that never happened. The outcome check is left unchanged (it was defined before
   the run); the finding is disclosed instead.
2. **A2-T2 – strict and unordered match.** Both sub-tasks ran in the order the user wrote them; arguments exact on the
   required keys; final answer contains the real status (in progress).
3. **A2-C4 / A2-C5 – no tool call for non-canonical IDs.** For `tck-1042` (lower case) and `TCK 1077` (space) the agent asked
   the user to confirm the ID instead of normalising it and calling `check_ticket`. Scored as wrong tool selection
   (no call) and wrong final answer. Same behaviour as AT-11 in the 15-task set ("Check ticket 1042 please."), where
   the task definition accepts a clarifying question; here the case definition expected a call. Harmless, but it costs a
   round-trip; a fix would be ID normalisation in the tool schema (accept `tck-1042`, `TCK 1042`) rather than a prompt change.
4. **Tool-call accuracy table:** selection 3/5, arguments exact 3/5, final answers 3/5 (A2-C1, C2, C3 correct).

Connection to the 15-task set: A2-T1/A2-T2 extend the multi-step category (AT-08, AT-09); A2-C4/C5 extend the
"incorrect-arguments / ambiguous ID" category (AT-11). Neither case is part of the 15-task score.
