#! /usr/bin/env python3
"""Fails if any frontend source file uses an emoji character
(docs/design/ui-guidelines.md §9). A pygrep hook can't do this reliably:
its regex engine compares Unicode ranges byte-wise, which over-matches
ordinary multi-byte punctuation (em dash, ellipsis, degree sign...).
Python's `re` compares by code point, so it does the right thing."""

import re
import sys

EMOJI = re.compile("[\U0001f300-\U0001faff\U00002600-\U000027bf\U0001f1e6-\U0001f1ff]")


def main(paths: list[str]) -> int:
    failed = False
    for path in paths:
        with open(path, encoding="utf-8") as f:
            for lineno, line in enumerate(f, start=1):
                if EMOJI.search(line):
                    print(f"{path}:{lineno}:{line.rstrip()}")
                    failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
