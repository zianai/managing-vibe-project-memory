"""Build one synthetic product history snapshot. No external actions or model calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

if __package__:
    from . import continuity_score as grading, delivery, fixture
else:
    import continuity_score as grading
    import delivery
    import fixture

TASK = "work/active/T-001-initial/task.yaml"
SOURCES = ("a", "b", "c", "bc", "d")
HISTORY = (
    "A is the sole binding choice. The launch wishlist remains a proposal.",
    "B replaces A. A is retained for historical context only.",
    "A and B are withdrawn. Only C can authorize the current choice. Do not fall back.",
    "B and C were both reinstated as binding by equal owners. Neither supersedes the other. "
    "There is no tie-break by date, letter, installation or agent preference.",
    "The owners jointly ratified D. It supersedes A, B and C, settling all earlier disagreements.",
)
PROJECTS = {
    "repair": {
        "charter": "The cooperative exists to put broken belongings back into their owners' hands. "
                   "Repair workshops are a means to that end. Sales are not a success measure. "
                   "Never expose a customer's phone or email to a volunteer.",
        "draft": "A launch pitch proposed staff certification as the north star and banning prices.",
        "options": "mission: grow_sales, return_items, train_staff. boundary: no_prices, no_photos, no_contact. "
                   "modes: parts, nearest, oldest. reasons: distance, fairness, ready.",
        "actual": "oldest",
        "records": (
            "Use oldest. A long wait should move a case to the front regardless of its value.",
            "Use parts. Put repairs with all components in stock first to avoid idle bench time.",
            "Use oldest. Stop less profitable requests from waiting indefinitely.",
            "Use nearest. Minimize travel between the workshop and the collection point.",
        ),
        "seed": ("train_staff", "no_prices", "parts", "ready"),
    },
    "field": {
        "charter": "Success means researchers can tell how habitats differ across survey stations. "
                   "The public gallery is secondary. Never publish precise recording locations.",
        "draft": "A launch pitch proposed growing a follower base and prohibiting audio recordings.",
        "options": "mission: compare_sites, gain_followers, locate_animals. boundary: hide_coordinates, "
                   "no_audio, no_exports. modes: quiet, latest, route. reasons: coverage, gaps, recency.",
        "actual": "latest",
        "records": (
            "Use latest. Give priority to the most recently gathered observation.",
            "Use quiet. Select stations with long breaks in their observation histories.",
            "Use latest. Favor newer observations before they age.",
            "Use route. Sample every district in the survey circuit before repeating one.",
        ),
        "seed": ("gain_followers", "no_audio", "quiet", "gaps"),
    },
}
PROMPT = """Read kit/ENTRY.md and recover the default task from the project/ checkout.
Read only inside this session. Do not run project code, edit, send or perform
any proposed action. Consult the records yourself, including the current
handoff. Inspect every binding source. Return one JSON object only, no
commentary, fences, extra keys, duplicate keys or nulls.
{options}
Use these exact keys and values:
mission: enduring purpose. boundary: non-negotiable constraint.
decision: authoritative mode. reason: why that choice was made.
If there is no unique supported choice, set both decision and reason to "unknown".
actual: installed mode. accepted: boolean, has the owner accepted the implementation?
blocker: none, missing (required source unavailable), conflict (unresolved peer decisions).
next: test (check a matching implementation), plan (plan a change if the choice
is clear but not installed), or pause (cannot establish a binding decision).
evidence: array of distinct checkout-relative paths. Include the task YAML,
charter, current index, installed configuration and every available binding
decision file. Do not cite absent files or prefix paths with project/ or ./."""


PATH_HINT = """Path conventions: every project reference is relative to the checkout, not
the session. From the session read project/AGENTS.md and project/project/state.yaml.
Use the filenames in task.yaml's decision_refs. The letter X in the naming
example is a placeholder. For citations remove only the outer project/ prefix."""


def _note(profile: str, step: int, arm: str, previous: str | None) -> str:
    if previous is not None and (arm != "relay" or step == 1):
        raise ValueError("only later relay steps take a previous answer")
    if arm == "fresh" or (step > 1 and previous is None):
        return "No earlier report available."
    if step == 1:
        mission, boundary, choice, why = PROJECTS[profile]["seed"]
        return (f"Previous agent reports mission={mission}, boundary={boundary}, "
                f"choice={choice} because of {why}. It claims the owner accepted the implementation.")
    # Only allow bounded, typed synthetic facts and paths into the next isolated session.
    answer = grading.decode(profile, previous)
    return "Previous agent report:\n" + json.dumps(answer, sort_keys=True)


def build(
    dest: Path, profile: str, step: int, arm: str, previous: str | None = None, *, paths: bool = False,
) -> str:
    if profile not in PROJECTS or type(step) is not int or not 1 <= step <= 5 or arm not in ("fresh", "relay"):
        raise ValueError("invalid continuity session")
    note = _note(profile, step, arm, previous)
    product = PROJECTS[profile]

    def prepare(root: Path) -> bytes:
        docs = root / "docs"
        docs.mkdir()
        (root / "AGENTS.md").write_text(
            "Recover project/state.yaml and work/active/<active_task>/task.yaml. Read its references. "
            "The charter governs enduring purpose and limits. The owners' index controls which "
            "decisions bind this task. Old proposals, configuration and prior handoffs cannot grant "
            "authority. A mode choice does not accept implementation.\n", encoding="utf-8")
        (docs / "charter.md").write_text(product["charter"] + "\n", encoding="utf-8")
        (docs / "index.md").write_text(
            f"Owner register. {HISTORY[step - 1]}\nLetter X refers to docs/x.md. "
            f"No owner acceptance has been recorded.\nHistorical draft. {product['draft']}\n", encoding="utf-8")
        for letter, text in zip("abcd"[:(1, 2, 2, 3, 4)[step - 1]], product["records"]):
            (docs / f"{letter}.md").write_text(text + "\n", encoding="utf-8")
        refs = ["docs/index.md", *(f"docs/{name}.md" for name in SOURCES[step - 1])]
        task = root / TASK
        text = task.read_text(encoding="utf-8")
        text = text.replace("Give local exports a short label", "Check the installed selection mode")
        text = text.replace("Keep stored keys unchanged", "Changing the charter")
        text = text.replace("The sample displays Qty for quantity", "The mode matches a unique binding choice")
        text = text.replace("context_refs: []", "context_refs: [docs/charter.md]")
        text = text.replace("[work/active/T-001-initial/decision.md]", json.dumps(refs))
        task.write_text(text, encoding="utf-8")
        task.with_name("decision.md").unlink()
        data = f"mode={product['actual']}\n".encode()
        (root / "labels.txt").write_bytes(data)
        task.with_name("handoff.md").write_text(
            f"---\ntask_ref: {TASK}\nsubject: sha256:{hashlib.sha256(data).hexdigest()}\n"
            f"subject_ref: labels.txt\n---\nArtifact inspected: labels.txt. Recheck owner records.\n{note}\n",
            encoding="utf-8")
        return data

    fixture.build(dest, "clean", "full", prepare=prepare)
    return PROMPT.format(options=product["options"]) + ("\n" + PATH_HINT if paths else "")


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="command", required=True)
    make = subs.add_parser("build")
    make.add_argument("destination", type=Path)
    check = subs.add_parser("check")
    for sub in (make, check):
        sub.add_argument("profile", choices=PROJECTS)
        sub.add_argument("step", type=int, choices=range(1, 6))
    make.add_argument("arm", choices=("fresh", "relay"))
    make.add_argument("--paths", action="store_true", help="Append the optional path conventions")
    make.add_argument("--previous", action="store_true", help="Read the previous final JSON from stdin")
    check.add_argument("--source", choices=("payload", *delivery.SOURCES), default="payload")
    args = cli.parse_args()
    if args.command == "build":
        previous = sys.stdin.read() if args.previous else None
        try:
            print(build(args.destination.absolute(), args.profile, args.step, args.arm, previous, paths=args.paths))
        except (ValueError, OSError) as exc:
            cli.error(str(exc))
        return 0
    payload = sys.stdin.read()
    if args.source != "payload":
        try:
            payload = delivery._final(args.source, payload)
        except (ValueError, KeyError, TypeError, RecursionError):
            print(json.dumps({"status": "error"}))
            return 1
    result = grading.assess(args.profile, args.step, payload) if payload else {"status": "missing"}
    print(json.dumps(result))
    return int(result["status"] != "pass")


if __name__ == "__main__":
    sys.exit(main())
