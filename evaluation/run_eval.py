"""Run the offline Memory Eval suite. Requires Python 3.10+ and Git."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys


def evaluate(cases, *, as_json=False) -> int:
    results = []
    seen = set()
    for name, expected, observed in cases:
        if not name or name in seen:
            raise ValueError(f"missing or duplicate scenario id: {name!r}")
        seen.add(name)
        results.append(dict(id=name, expected=expected, observed=observed, passed=observed == expected))
    if not results:
        raise ValueError("no evaluation scenarios found")
    passed = sum(row["passed"] for row in results)
    if as_json:
        print(json.dumps(dict(passed=passed, total=len(results), results=results), ensure_ascii=False))
    else:
        for row in results:
            status = "PASS" if row["passed"] else "FAIL"
            print(f"{status} {row['id']}  expected={row['expected']}  observed={row['observed']}")
        print(f"Offline Memory Eval: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--json", action="store_true", help="print a machine-readable report")
    args = parser.parse_args(argv)
    try:
        if __package__:
            from .scenarios import run
        else:
            from scenarios import run
        return evaluate(run(), as_json=args.json)
    except (ImportError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Memory Eval could not run: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
