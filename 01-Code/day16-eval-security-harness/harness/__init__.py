"""Day 16 (AI08) evaluation and security harness for the Day 12 RAG application and the Day 14 helpdesk agent.

The systems under test are byte-identical copies of the completed earlier days (``vendor/``, verified by
``scripts/verify_vendor.sh``). Importing this package puts them on ``sys.path`` as ``src`` (Day 12 RAG v1) and
``lab_it_helpdesk`` (Day 14 agent), exactly as they were imported in their own projects.
"""

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
for _p in (_ROOT / "vendor" / "rag", _ROOT / "vendor" / "helpdesk"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
