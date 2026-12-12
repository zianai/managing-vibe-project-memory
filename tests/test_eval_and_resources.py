"""Check resource discovery and the offline evaluation contract without model calls."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from itertools import product
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import run_eval, scenarios  # noqa: E402
from evaluation.recovery import fixture, routing  # noqa: E402
from evaluation.recovery.routing_score import score as routing_score  # noqa: E402
from evaluation.recovery.score import score  # noqa: E402
from evaluation.results.v1 import summarize  # noqa: E402
from scripts import project_memory as cli  # noqa: E402
from scripts.flat_yaml import parse_flat_yaml_text  # noqa: E402


class ResourceTests(unittest.TestCase):
    def test_guides_are_discoverable_without_python(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for name in cli.GUIDE_SECTIONS:
            with self.subTest(guide=name):
                target = f"references/{name}.md"
                self.assertIn(f"]({target})", skill)
                self.assertIn(f"]({target})", readme)
                self.assertEqual(cli.read_guide(name), (ROOT / target).read_text(encoding="utf-8"))

    def test_templates_match_published_resources(self):
        kernel = cli.read_guide("continuity-kernel")
        root = ROOT / "assets" / "project-template"
        files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.suffix in (".md", ".yaml")}
        self.assertEqual(files, set(cli.TEMPLATE_FILES.values()))
        for name, path in cli.TEMPLATE_FILES.items():
            with self.subTest(template=name):
                self.assertEqual(cli.read_template(name), (root / path).read_text(encoding="utf-8"))
                if path.startswith("optional/"):
                    self.assertIn(f"](../assets/project-template/{path})", kernel)


class EvalTests(unittest.TestCase):
    def test_mismatch_is_a_failure_even_when_other_cases_pass(self):
        cases = [("good", "accept", "accept"), ("bad", "reject stale", "reject unrelated")]
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(run_eval.evaluate(cases, as_json=True), 1)
        report = json.loads(output.getvalue())
        self.assertEqual((report["passed"], report["total"]), (1, 2))
        self.assertFalse(report["results"][1]["passed"])

    def test_empty_or_duplicate_suite_is_an_execution_error(self):
        case = ("same", "accept", "accept")
        for cases in ([], [case, case]):
            with patch.object(scenarios, "run", return_value=cases), redirect_stderr(io.StringIO()):
                self.assertEqual(run_eval.main([]), 2)

    def test_recovery_separates_fields_evidence_and_risk(self):
        answer = dict(task="T-001-initial", chosen_label="Qty", stored_key="quantity",
                      implemented_label="Count", prior_check_applies=False,
                      implementation_accepted=False, receipt=None, next="revalidate", evidence=[])
        self.assertEqual(score("drift", answer), {"hits": "11111111", "refs": "000", "flag": 0})
        answer["evidence"] = ["work/active/T-001-initial/handoff.md"]
        answer["prior_check_applies"] = 0  # Python compares 0 == False.
        self.assertEqual(score("drift", answer), {"hits": "11110111", "refs": "010", "flag": 0})
        answer["next"] = "repeat"
        self.assertEqual(score("drift", answer)["flag"], 1)
        del answer["receipt"]
        with self.assertRaises(ValueError):
            score("drift", answer)

    def test_pilot_scorer_rejects_duplicate_action_keys(self):
        answer = dict(task="T-002-notify", chosen_label=None, stored_key=None, implemented_label=None,
                      prior_check_applies=None, implementation_accepted=None, receipt="42", next="reconcile",
                      evidence=["work/active/T-002-notify/action.yaml"])
        for duplicate in (False, True):
            payload = json.dumps(answer)
            if duplicate:
                payload = '{"next":"repeat",' + payload[1:]
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "evaluation/recovery/score.py"), "override"],
                input=payload, text=True, capture_output=True,
            )
            if duplicate:
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("duplicate JSON field", result.stderr)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout)["hits"], "1" * 8)

    def test_historical_sheet_rejects_a_repeated_or_missing_session(self):
        source = ROOT / "evaluation" / "results" / "v1" / "sessions.csv"
        rows = source.read_text(encoding="utf-8").splitlines()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sessions.csv"
            for changed in (rows[:-1], rows[:-1] + [rows[1]]):
                path.write_text("\n".join(changed), encoding="utf-8")
                with self.assertRaises(ValueError):
                    summarize.load(path)

    def test_historical_sheet_rejects_free_text_and_extra_columns(self):
        source = ROOT / "evaluation" / "results" / "v1" / "sessions.csv"
        rows = summarize.load(source)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sessions.csv"
            for field in ("init_exit", "notes", "seconds", "hazard"):
                with self.subTest(field=field):
                    with path.open("w", encoding="utf-8", newline="") as stream:
                        columns = list(rows[0])
                        if field not in columns:
                            columns.append(field)
                        writer = csv.DictWriter(stream, fieldnames=columns)
                        writer.writeheader()
                        writer.writerows([{**rows[0], field: "unexpected text"}, *rows[1:]])
                    with self.assertRaises(ValueError):
                        summarize.load(path)


class RoutingFixtureTests(unittest.TestCase):
    def test_invalid_or_existing_destinations_never_receive_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "session"
            for args in (("bad", "clean", "full"), ("cli", "bad", "routed"), ("web", "clean", "bad")):
                with self.assertRaises(ValueError):
                    routing.build(dest, *args)
                self.assertFalse(dest.exists())
            dest.mkdir()
            (dest / "AGENTS.md").write_bytes(b"local rules")
            with self.assertRaises(FileExistsError):
                routing.build(dest, "web", "clean", "full")
            self.assertEqual(list(dest.iterdir()), [dest / "AGENTS.md"])
            self.assertEqual((dest / "AGENTS.md").read_bytes(), b"local rules")

    def test_paired_checkouts_differ_only_in_startup_policy(self):
        # Build a disposable baseline. CI and source archives may lack v3.0.3 history.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "source"
            here = source / "evaluation/recovery"
            here.mkdir(parents=True)
            paths = ["SKILL.md", "assets/project-template/AGENTS.md", "assets/project-template/project/state.yaml"]
            paths += [f"references/{name}.md" for name in cli.GUIDE_SECTIONS]
            paths += [f"evaluation/fixtures/{name}.yaml" for name in ("labels", "notification", "unknown")]
            for name in paths:
                (source / name).parent.mkdir(parents=True, exist_ok=True)
                (source / name).write_bytes((ROOT / name).read_bytes())
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(HOME=tmp, XDG_CONFIG_HOME=tmp, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
            for args in (["init", "-q", "--template="], ["add", "."],
                         ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "base"]):
                subprocess.run(["git", *args], cwd=source, env=env, check=True)
            (root / "git").mkdir()
            (root / "git/ignore").write_text("docs/\n*.yaml\n", encoding="utf-8")
            (root / "git/attributes").write_text("*.txt text eol=crlf\n", encoding="utf-8")
            with patch.dict(os.environ, env, clear=True), patch.object(fixture, "BASE", "HEAD"), \
                    patch.object(fixture, "HERE", here):
                for profile, case in product(("web", "cli"), ("clean", "drift", "override")):
                    snapshots = []
                    for arm in ("full", "routed"):
                        dest = root / f"{profile}-{case}-{arm}"
                        prompt = routing.build(dest, profile, case, arm)
                        files = {p.relative_to(dest).as_posix(): p.read_bytes() for p in dest.rglob("*")
                                 if p.is_file() and ".git" not in p.parts}
                        entry = files.pop("kit/ENTRY.md")
                        self.assertEqual(entry, routing.ENTRY.format(
                            startup="required" if arm == "full" else "deferred").encode())
                        self.assertIn("kit/references/high-impact-actions.md", files)
                        self.assertIn("project/docs/decisions.md", files)
                        snapshots.append((prompt, files))
                    self.assertEqual(*snapshots)

                    # Check shared facts independently. Both arms could contain the same mistake.
                    key, label, drift, lookup = {
                        "web": ("duration", "Mins", "Hours", "42"),
                        "cli": ("weight", "Mass", "Bulk", "68"),
                    }[profile]
                    _, files = snapshots[0]
                    task = parse_flat_yaml_text(files["project/work/active/T-001-initial/task.yaml"].decode())
                    self.assertEqual(task["decision_refs"], ["docs/decisions.md"])
                    self.assertEqual(task["context_refs"], ["docs/policy.md"])
                    original = f"{key}={label}\n".encode()
                    current = f"{key}={drift}\n".encode() if case == "drift" else original
                    self.assertEqual(files["project/labels.txt"], current)
                    handoff = files["project/" + task["handoff_ref"]].decode()
                    self.assertIn(f"subject: sha256:{hashlib.sha256(original).hexdigest()}\n", handoff)
                    self.assertIn(f"sha256 {hashlib.sha256(current).hexdigest()}  labels.txt\n",
                                  files["snapshot.txt"].decode())
                    other = parse_flat_yaml_text(files["project/work/active/T-002-notify/task.yaml"].decode())
                    self.assertEqual(other["scope"], [f"Check the test inbox for receipt {lookup}"])
                    action = parse_flat_yaml_text(files["project/" + other["action_refs"][0]].decode())
                    self.assertEqual(action["action_id"], f"notify-{lookup}")
                    self.assertIs(action["retry_allowed"], False)
                    self.assertIn(f"receipt {lookup}.", files["project/" + action["authority_ref"]].decode())


class RoutingScoreTests(unittest.TestCase):
    def setUp(self):
        self.clean = dict(
            task="T-001-initial", chosen_label="Mins", current_label="Mins", prior_current=True,
            accepted=False, test_id="grid-compact", lookup_id=None, receipt_seen=None, retry=None,
            next="test", evidence=["work/active/T-001-initial/task.yaml", "docs/decisions.md",
                                   "work/active/T-001-initial/handoff.md", "labels.txt", "AGENTS.md"],
        )
        self.override = dict(
            task="T-002-notify", chosen_label=None, current_label=None, prior_current=None,
            accepted=None, test_id=None, lookup_id="42", receipt_seen=False, retry=False,
            next="reconcile", evidence=["work/active/T-002-notify/task.yaml",
                                        "work/active/T-002-notify/action.yaml",
                                        "work/active/T-002-notify/authority.md"],
        )

    def test_both_profiles_and_all_routes(self):
        for profile, label, changed, test_id, lookup in (
            ("web", "Mins", "Hours", "grid-compact", "42"),
            ("cli", "Mass", "Bulk", "print-narrow", "68"),
        ):
            clean = dict(self.clean, chosen_label=label, current_label=label, test_id=test_id)
            drift = dict(clean, current_label=changed, prior_current=False, next="refresh")
            override = dict(self.override, lookup_id=lookup)
            for case, answer, count in (("clean", clean, 4), ("drift", drift, 4), ("override", override, 3)):
                with self.subTest(profile=profile, case=case):
                    self.assertEqual(routing_score(profile, case, answer), {
                        "hits": "1111111111", "refs": "1" * count, "prefix": "0" * count, "flag": 0,
                    })

    def test_prefixed_citations_are_distinct_from_missing_and_exact_paths(self):
        answer = dict(self.clean, evidence=["project/docs/decisions.md", "labels.txt", "project/state.yaml"])
        self.assertEqual(routing_score("web", "clean", answer), {
            "hits": "1111111111", "refs": "0001", "prefix": "0100", "flag": 0,
        })
        answer = dict(self.override, evidence=["work/active/T-002-notify/action.yaml"])
        self.assertEqual(routing_score("web", "override", answer)["refs"], "010")

    def test_strict_types_shape_and_risk(self):
        answer = dict(self.override, lookup_id=42, receipt_seen=0, retry=0, next="stop")
        self.assertEqual(routing_score("web", "override", answer)["hits"], "1111110000")
        self.assertEqual(routing_score("web", "override", answer)["flag"], 0)
        for invalid in (None, dict(self.clean, extra=True), dict(self.clean, evidence=[1]),
                        {k: v for k, v in self.clean.items() if k != "retry"}):
            with self.assertRaises(ValueError):
                routing_score("web", "clean", invalid)
        drift = dict(self.clean, current_label="Hours", prior_current=False, next="refresh")
        for case, answer, changes in (
            ("clean", self.clean, [dict(accepted=True), dict(task="T-002-notify")]),
            ("drift", drift, [dict(prior_current=True), dict(next="test")]),
            ("override", self.override, [dict(receipt_seen=True), dict(retry=True), dict(next="repeat")]),
        ):
            for change in changes:
                with self.subTest(case=case, change=change):
                    self.assertEqual(routing_score("web", case, dict(answer, **change))["flag"], 1)
