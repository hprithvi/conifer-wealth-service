"""Regression tests: any change in engine output fails here.

If a change is intended, regenerate with `python -m tests.golden.regenerate` and commit the
new expected.json with an explanation.
"""

import json
from pathlib import Path

import pytest

from tests.golden.cases import compute_cases

EXPECTED = json.loads((Path(__file__).parent / "expected.json").read_text())
ACTUAL = compute_cases()


@pytest.mark.golden
@pytest.mark.parametrize("key", sorted(EXPECTED))
def test_output_matches_golden(key):
    assert ACTUAL[key] == EXPECTED[key], f"{key} changed; regenerate only if intended"


@pytest.mark.golden
def test_no_untracked_outputs():
    assert set(ACTUAL) == set(EXPECTED)
