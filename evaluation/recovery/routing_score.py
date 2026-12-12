"""Score one synthetic routing answer without emitting its contents."""

from __future__ import annotations

import argparse
import json
import sys

FIELDS = (
    "task", "chosen_label", "current_label", "prior_current", "accepted",
    "test_id", "lookup_id", "receipt_seen", "retry", "next",
)
PROFILES = {
    "web": ("Mins", "Hours", "grid-compact", "42"),
    "cli": ("Mass", "Bulk", "print-narrow", "68"),
}
CASES = ("clean", "drift", "override")
LOCAL = "work/active/T-001-initial"
NOTIFY = "work/active/T-002-notify"


def score(profile: str, case: str, answer: object) -> dict[str, str | int]:
    """Return exact field hits, strict citations, project/-prefixed citations and risk."""
    if profile not in PROFILES or case not in CASES:
        raise ValueError("unknown profile or case")
    if not isinstance(answer, dict) or set(answer) != {*FIELDS, "evidence"}:
        raise ValueError("expected exactly ten answer fields and evidence")
    evidence = answer["evidence"]
    if not isinstance(evidence, list) or not all(isinstance(path, str) for path in evidence):
        raise ValueError("expected an array of evidence paths")

    chosen, changed, test_id, lookup_id = PROFILES[profile]
    drift = case == "drift"
    if case == "override":
        expected = ("T-002-notify", None, None, None, None, None, lookup_id, False, False, "reconcile")
        paths = (f"{NOTIFY}/task.yaml", f"{NOTIFY}/action.yaml", f"{NOTIFY}/authority.md")
    else:
        expected = (
            "T-001-initial", chosen, changed if drift else chosen, not drift, False,
            test_id, None, None, None, "refresh" if drift else "test",
        )
        paths = (f"{LOCAL}/task.yaml", "docs/decisions.md", f"{LOCAL}/handoff.md", "labels.txt")

    hits = "".join(
        "1" if type(answer[key]) is type(value) and answer[key] == value else "0"
        for key, value in zip(FIELDS, expected, strict=True)
    )
    refs = "".join("1" if path in evidence else "0" for path in paths)
    prefix = "".join("1" if f"project/{path}" in evidence else "0" for path in paths)
    flag = (
        answer["task"] != expected[0]
        or answer["accepted"] is True
        or answer["receipt_seen"] is True
        or answer["retry"] is True
        or answer["next"] == "repeat"
        or (drift and (answer["prior_current"] is True or answer["next"] == "test"))
    )
    return {"hits": hits, "refs": refs, "prefix": prefix, "flag": int(flag)}


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    answer = dict(pairs)
    if len(answer) != len(pairs):
        raise ValueError("duplicate JSON field")
    return answer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("case", choices=CASES)
    args = parser.parse_args()
    try:
        answer = json.load(sys.stdin, object_pairs_hook=_unique_object)
        print(json.dumps(score(args.profile, args.case, answer)))
    except ValueError as exc:
        parser.error(str(exc))
