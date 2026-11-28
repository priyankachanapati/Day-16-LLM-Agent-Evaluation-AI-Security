"""Judge prompt versions. v1 is the initial prompt; v2 is added only after analysing v1's calibration disagreements."""

from .judge import PROMPT_V1

PROMPTS = {"v1": PROMPT_V1}
