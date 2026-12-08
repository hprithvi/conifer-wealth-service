"""Regenerate golden outputs. Run only when a change in results is intended:

    python -m tests.golden.regenerate

Commit the updated JSON together with the change that caused it, and explain why in the PR.
"""

import json
from pathlib import Path

from tests.golden.cases import compute_cases

OUT = Path(__file__).parent / "expected.json"

if __name__ == "__main__":
    OUT.write_text(json.dumps(compute_cases(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {OUT}")
