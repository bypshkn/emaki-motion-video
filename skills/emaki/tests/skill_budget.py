#!/usr/bin/env python3
"""SKILL.md stays short: fails above 2 800 words (target 2 700).

Why: SKILL.md once grew to almost twice this size in seven weeks, every review added a paragraph,
and a run read about 28 000 words of instructions. A new rule goes in only instead of an old one
or as a QA check in code. The public budget is 200 words above the original 2 600 because
SKILL.md also carries the first-contact and setup notes for any machine. Run before packaging:
    python3 tests/skill_budget.py
"""
import os
import sys

LIMIT, TARGET = 2800, 2700
here = os.path.dirname(os.path.abspath(__file__))
words = len(open(os.path.join(here, "..", "SKILL.md"), encoding="utf-8").read().split())
if words > LIMIT:
    sys.exit(f"[skill_budget] FAIL: SKILL.md has {words} words (limit {LIMIT}, target {TARGET}). "
             "Replace an old rule, move detail to a reference file, or turn the rule into a QA check.")
print(f"[skill_budget] OK: SKILL.md has {words} words (limit {LIMIT}, target {TARGET})")
