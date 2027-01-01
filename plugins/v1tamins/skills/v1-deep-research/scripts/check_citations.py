#!/usr/bin/env python3
"""Check that a research report's citations and its bibliography match.

Prints one problem per line and exits 1, or exits 0 when there are none.
"""

import argparse
import re
import sys
from pathlib import Path

# A web address on its own, or a complete Markdown link: a destination that leads somewhere, then maybe a title.
LINK = re.compile(r"""(?<!\]\() (?<!\]\(<) https?://\w
    | \]\( \s* (?!<?https?://\W) (?: <[^<>\n]*\w[^<>\n]*> | (?: [^\s<>()] | \([^\s()]*\) )+ )
      (?: \s+ (?: "[^"]*" | '[^']*' | \([^()]*\) ) )? \s* \)""", re.X)


def find_problems(report):
    section = re.search(r"^## Bibliography[ \t]*\n(.*?)(?=^## |\Z)", report, re.M | re.S)
    # An entry runs from its number at the start of a line to the next such number.
    pieces = re.split(r"^\[(\d+)\]", section.group(1), flags=re.M) if section else []
    numbers = [int(number) for number in pieces[1::2]]
    if not numbers:
        return ["There is no '## Bibliography' section with entries that start with [N]."]

    # A number in the bibliography is a label, so it doesn't count as a citation.
    body = report[: section.start()] + report[section.end() :]
    cited = {int(number) for number in re.findall(r"\[(\d+)\]", body)}
    unlinked = {number for number, text in zip(numbers, pieces[2::2]) if not LINK.search(text)}
    # A range hides missing entries, as in "[2-8] and others".
    groups = sorted(set(re.findall(r"\[\d+(?:\s*[-–,]\s*\d+)+\]", report)))
    checks = [
        (cited - set(numbers), "is cited but has no bibliography entry"),
        (set(numbers) - cited, "is in the bibliography but never cited"),
        ({n for n in numbers if numbers.count(n) > 1}, "is the number of more than one entry"),
        (unlinked, "has no link"),
    ]
    return [f"{group} groups several sources: write each number on its own, as [2][3]" for group in groups] + [
        f"[{number}] {problem}" for found, problem in checks for number in sorted(found)
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="path to report.md")
    problems = find_problems(parser.parse_args().report.read_text(encoding="utf-8"))
    print("\n".join(problems) or "Citations and bibliography match.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
