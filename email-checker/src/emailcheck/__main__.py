"""Command line: python -m emailcheck --config CONFIG.json EMAIL.json [EMAIL.json ...]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from emailcheck.checker import check_batch, load_config, load_email


def main(argv: list[str] | None = None) -> int:
    """Print PASS or FAIL per email. Exit 0 when every email passes, 1 otherwise."""
    parser = argparse.ArgumentParser(prog="emailcheck", description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("emails", nargs="+", type=Path)
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    results = check_batch([load_email(p) for p in args.emails], cfg)
    for r in results:
        print(f"{r.verdict}  {r.id}")
        for reason in r.fails:
            print(f"      FAIL {reason}")
    passed = sum(r.verdict == "PASS" for r in results)
    print(f"== {passed} PASS, {len(results) - passed} FAIL of {len(results)}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
