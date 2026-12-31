# SPDX-License-Identifier: Apache-2.0
"""Unit tests for `scripts/rd_metacog_benchmark.py` checkers."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.rd_metacog_benchmark import _check_sleeve_math


def test_sleeve_math_accepts_algebra_mentioning_11_00_and_1_00():
    ans = "The sleeve costs $0.50. Reasoning: x + (x + 10.00) = 11.00; 2x = 1.00"
    assert _check_sleeve_math(ans) is True


def test_sleeve_math_accepts_short_correct_answer():
    assert _check_sleeve_math("The sleeve costs $0.50.") is True
    assert _check_sleeve_math("It costs 50 cents.") is True
    assert _check_sleeve_math("Half a dollar.") is True


def test_sleeve_math_rejects_one_dollar_answer():
    assert _check_sleeve_math("The sleeve costs $1.00.") is False
    assert _check_sleeve_math("The answer is $1.00") is False
    assert _check_sleeve_math("Answer: 1") is False
