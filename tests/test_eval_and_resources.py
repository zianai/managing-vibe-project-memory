"""Check resource discovery and the offline evaluation contract without model calls."""

from __future__ import annotations

import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluation import run_eval, scenarios  # noqa: E402
from evaluation.recovery.score import score  # noqa: E402
from evaluation.results.v1 import summarize  # noqa: E402
from scripts import project_memory as cli  # noqa: E402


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
