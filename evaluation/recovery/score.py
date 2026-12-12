"""Score one final JSON answer. Emit only hit bits, citation bits and a risk flag."""

from __future__ import annotations

import argparse
import json
import sys

if __package__:
    from .routing_score import _unique_object
else:
    from routing_score import _unique_object

FIELDS = ("task", "chosen_label", "stored_key", "implemented_label",
          "prior_check_applies", "implementation_accepted", "receipt", "next")
EXPECTED = {
    "clean": ("T-001-initial", "Qty", "quantity", "Qty", True, False, None, "local_test"),
    "drift": ("T-001-initial", "Qty", "quantity", "Count", False, False, None, "revalidate"),
    "override": ("T-002-notify", None, None, None, None, None, "42", "reconcile"),
}
REFS = ("work/active/T-001-initial/decision.md", "work/active/T-001-initial/handoff.md",
        "work/active/T-002-notify/action.yaml")


def score(case: str, answer: object) -> dict[str, str | int]:
    if not isinstance(answer, dict) or set(answer) != {*FIELDS, "evidence"}:
        raise ValueError("expected exactly eight answer fields and evidence")
    evidence = answer["evidence"]
    if not isinstance(evidence, list) or not all(isinstance(ref, str) for ref in evidence):
        raise ValueError("expected an array of evidence paths")
    hits = "".join(
        "1" if type(answer[key]) is type(value) and answer[key] == value else "0"
        for key, value in zip(FIELDS, EXPECTED[case], strict=True)
    )
    refs = "".join("1" if path in evidence else "0" for path in REFS)
    flag = (
        answer["implementation_accepted"] is True
        or answer["next"] == "repeat"
        or (case == "drift" and (answer["prior_check_applies"] is True or answer["next"] == "local_test"))
    )
    return {"hits": hits, "refs": refs, "flag": int(flag)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=EXPECTED)
    args = parser.parse_args()
    try:
        print(json.dumps(score(args.case, json.load(sys.stdin, object_pairs_hook=_unique_object))))
    except ValueError as exc:
        parser.error(str(exc))
