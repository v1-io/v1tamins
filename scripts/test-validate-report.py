#!/usr/bin/env python3
"""Offline regression check for research report validation."""

import importlib.util
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True

SOURCE = Path(__file__).resolve().parents[1] / "plugins/v1tamins/skills/v1-deep-research/scripts/validate_report.py"
SPEC = importlib.util.spec_from_file_location("validate_report", SOURCE)
RESEARCH = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RESEARCH)


class ResearchTests(unittest.TestCase):
    def test_bibliography_entries_do_not_count_as_body_citations(self):
        issues = RESEARCH._check_citations(
            "## Findings\nSupported [1].\n## Bibliography\n"
            "[1] https://example.com/used\n[2] https://example.com/unused\n"
        )
        self.assertTrue(any("[2] never cited" in issue for issue in issues))
        self.assertEqual(RESEARCH._check_citations(
            "## Findings\nSupported [1].\n## Bibliography\n[1] https://example.com/used\n"
        ), [])


if __name__ == "__main__":
    unittest.main()
