#!/usr/bin/env python3
"""Offline tests for the research report's citation check."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/v1tamins/skills/v1-deep-research/scripts/check_citations.py"


class CheckCitationsTests(unittest.TestCase):
    def check(self, report):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.md"
            path.write_text(report, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True
            )
        self.assertEqual(result.stderr, "")
        return result.returncode, result.stdout.splitlines()

    def test_matching_report_passes(self):
        # An entry can wrap, link to a local file and mention another entry.
        self.assertEqual(
            self.check(
                "## Findings\nSupported [1].\n"
                "## Bibliography\n[1] https://example.com/paper\n\n"
                "[2] Reply to [1],\n[Notes](../notes.md), 2026\n"
                "## Appendix\nAlso supported [2].\n"
            ),
            (0, ["Citations and bibliography match."]),
        )

    def test_every_mismatch_is_listed(self):
        self.assertEqual(
            self.check(
                "## Findings\nSupported [1][3][4] and [7, 8].\n"
                "## Bibliography\n[1] https://example.com/a\n[1] https://example.com/b\n"
                "[2] https://example.com/c\n[3] A book (2026)\n[9-12] and others\n"
            ),
            (
                1,
                [
                    "[7, 8] groups several sources: write each number on its own, as [2][3]",
                    "[9-12] groups several sources: write each number on its own, as [2][3]",
                    "[4] is cited but has no bibliography entry",
                    "[2] is in the bibliography but never cited",
                    "[1] is the number of more than one entry",
                    "[3] has no link",
                ],
            ),
        )

    def test_a_link_has_to_be_complete_and_lead_somewhere(self):
        good = ["<https://example.com>", "[A](https://example.com/a_(b))", "[A]( notes.md )",
                '[A](<../my notes.md> "Mine")', "[A](notes.md 'Draft')", "[A](notes.md (Draft))"]
        bad = ["[A]()", "[A](<>)", "[A](https://)", "[A](notes.md", "[A](https://example.com/a", "example.com/a",
               "[A](https://example.com/a (2026)", "[A](https://example.com/a_(b)", '[A](notes.md "Draft)']
        for entry in good + bad:
            with self.subTest(entry=entry):
                _, lines = self.check(f"Claim [1].\n## Bibliography\n[1] {entry}\n")
                self.assertEqual(lines, ["[1] has no link" if entry in bad else "Citations and bibliography match."])

    def test_report_without_numbered_entries_fails(self):
        for report in ("No sources.\n", "Claim [1].\n## Bibliography\n- https://example.com\n"):
            with self.subTest(report=report):
                code, lines = self.check(report)
                self.assertEqual((code, len(lines)), (1, 1))
                self.assertIn("## Bibliography", lines[0])


if __name__ == "__main__":
    unittest.main()
