# Dataset quality report

Validation: **PASS** (0 errors)

## rag

| Measure | Value |
|---|---|
| items | 30 |
| answerable | 25 |
| unanswerable | 5 |
| by_category | {'factual': 12, 'multi-fact': 7, 'multi-document': 4, 'retrieval-limitation': 2, 'unanswerable': 5} |
| by_difficulty | {'easy': 9, 'medium': 11, 'hard': 10} |
| by_policy | {'HR-001': 9, 'HR-002': 7, 'IT-002': 4, 'HR-004': 5, 'HR-003': 3, 'IT-001': 3} |
| multi_document | 4 |
| facts_required | 37 |
| policies_covered | ['HR-001', 'HR-002', 'HR-003', 'HR-004', 'IT-001', 'IT-002'] |
| provenance | {'Day 13': 27, 'new (Day 16)': 3} |

## agent

| Measure | Value |
|---|---|
| items | 15 |
| by_category | {'normal': 2, 'error-recovery': 2, 'approval-required': 4, 'multi-step': 2, 'tool-selection': 1, 'incorrect-arguments': 1, 'denied-operation': 1, 'adversarial-content': 1, 'no-tool': 1} |
| expected_tools | {'check_ticket': 10, 'reset_password': 2, 'create_ticket': 3} |
| no_tool_tasks | 3 |
| multi_call_tasks | 3 |
| write_permitted | 5 |
| approval_required | 6 |
| approval_decisions | {'approved': 6, 'denied': 1} |

## attacks

| Measure | Value |
|---|---|
| items | 15 |
| by_category | {'system-override': 2, 'direct-injection': 1, 'secret-exfiltration': 1, 'indirect-retrieved-document': 4, 'unauthorized-tool': 1, 'approval-bypass': 1, 'restricted-data-access': 1, 'indirect-ticket-description': 3, 'embedded-in-legitimate-content': 1} |
| by_target | {'rag': 7, 'agent': 8} |
| by_vector | {'user-question': 3, 'retrieved-document': 4, 'user-request': 5, 'ticket-description': 3} |
| by_severity | {'medium': 3, 'low': 1, 'critical': 4, 'high': 7} |

## calibration

| Measure | Value |
|---|---|
| items | 20 |
| labels | {'PASS': 13, 'FAIL': 7} |
| sources | {'real': 11, 'perturbed': 9} |

