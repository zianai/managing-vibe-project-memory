"""Offline CLI probes on synthetic records. No provider or model calls."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SCRIPTS = FIXTURES.parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
from flat_yaml import load_flat_yaml  # noqa: E402

Result = tuple[str, str, str]
FOCUS = "T-001-initial"
ACTIVE = f"work/active/{FOCUS}"


def run() -> Iterator[Result]:
    with tempfile.TemporaryDirectory(prefix="memory-eval-") as scratch:
        root = Path(scratch).resolve() / "sample"
        root.mkdir()
        # Do not inherit a caller's index, hooks or repository, even with TMPDIR under it.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(
            HOME=str(root.parent),
            XDG_CONFIG_HOME=str(root.parent / ".config"),
            GIT_CEILING_DIRECTORIES=str(root.parent),
            GIT_AUTHOR_NAME="Fixture",
            GIT_AUTHOR_EMAIL="fixture@example.invalid",
            GIT_COMMITTER_NAME="Fixture",
            GIT_COMMITTER_EMAIL="fixture@example.invalid",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
        )
        yield from _cases(root, env)


def _cases(root: Path, env: dict[str, str]) -> Iterator[Result]:
    def command(*args: str, cwd: Path = root, check: bool = True) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(
            args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=30, check=False
        )
        if check and result.returncode:
            operation = args[1:] if args[0] == "git" else args[3:]
            raise ValueError(f"{' '.join(operation)} failed with {diagnostic(result)}")
        return result

    def cli(op: str, *args: str, cwd: Path = root, check: bool = True) -> subprocess.CompletedProcess[str]:
        project = () if op == "template" else (".",)
        return command(
            sys.executable, "-B", str(SCRIPTS / "project_memory.py"), op, *project, *args, cwd=cwd, check=check
        )

    def probe(name: str, mode: str, reason: str = "", *, cwd: Path = root) -> Result:
        result = cli("check", mode, cwd=cwd, check=False)
        expected = f"reject {reason}" if reason else "accept"
        errors = [line for line in result.stdout.splitlines() if line.startswith("ERROR ")]
        if result.returncode not in (0, 1):
            raise ValueError(f"check {mode} failed with {diagnostic(result)}")
        if not reason and result.returncode == 0 and not errors:
            return name, expected, "accept"
        if reason and result.returncode == 1 and len(errors) == 1 and reason in errors[0]:
            return name, expected, expected
        return name, expected, diagnostic(result)

    def diagnostic(result: subprocess.CompletedProcess[str]) -> str:
        output = (result.stdout + result.stderr).replace(str(root.parent), "<scratch>")
        return f"exit {result.returncode} {output.strip()}"

    def snapshot(project: Path = root) -> dict[str, bytes | None]:
        return {
            p.relative_to(project).as_posix(): p.read_bytes() if p.is_file() else None
            for p in project.rglob("*")
        }

    # Give each attempt its own project so a bad preview cannot affect the real run.
    for name, args in (("existing-agents-preview", ("--dry-run",)), ("existing-agents-init", ())):
        existing = root.parent / name
        existing.mkdir()
        (existing / "AGENTS.md").write_bytes(b"Keep stored keys stable when changing export labels.\n")
        before = snapshot(existing)
        result = cli("init", *args, cwd=existing, check=False)
        refused = result.returncode == 2 and "AGENTS.md" in result.stderr and "manual merge" in result.stderr
        preserved = before == snapshot(existing)
        expected = "manual merge required, unchanged"
        yield name, expected, expected if refused and preserved else f"{diagnostic(result)} {preserved=}"

    # Simulate a maintainer reconciling the contract, not an init override.
    adopted = root.parent / "existing-agents-init"
    entry = adopted / "AGENTS.md"
    original_entry = entry.read_bytes()
    entry.write_bytes(original_entry + b"\n" + cli("template", "agents").stdout.encode())
    for name, path in (("state", "project/state.yaml"), ("task", f"{ACTIVE}/task.yaml")):
        body = cli("template", name).stdout
        body = body.replace("{{PROJECT_ID}}", "LABELS").replace("{{PROJECT_NAME}}", "Labels")
        body = body.replace("{{TASK_ID}}", FOCUS).replace("{{DATE}}", "2026-01-01")
        target = adopted / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as handle:
            handle.write(body)
    before_check = snapshot(adopted)
    name, expected, observed = probe("manual-entry-check", "--full", cwd=adopted)
    if before_check != snapshot(adopted) or not entry.read_bytes().startswith(original_entry):
        observed = "manual integration changed during check"
    yield name, expected, observed

    preview = cli("init", "--dry-run")
    files = {"AGENTS.md", "project/state.yaml", f"{ACTIVE}/task.yaml"}
    planned = [
        line.removeprefix("CREATE ") for line in preview.stdout.splitlines() if line.startswith("CREATE ")
    ]
    clean = sorted(files) == sorted(planned) and not any(root.iterdir())
    yield (
        "init-preview",
        "three files planned, no writes",
        ("three files planned, no writes" if clean else f"{diagnostic(preview)} tree={sorted(snapshot())}"),
    )

    cli("init")
    state = root / "project/state.yaml"
    task = root / ACTIVE / "task.yaml"
    template = cli("template", "task").stdout
    updated = load_flat_yaml(task).get("updated")
    if not isinstance(updated, str) or not updated:
        raise ValueError("initialized task must contain an updated date")
    rendered = template.replace("{{TASK_ID}}", FOCUS).replace("{{DATE}}", updated)
    created = {path for path, data in snapshot().items() if data is not None}
    matches = created == files and task.read_text(encoding="utf-8") == rendered
    yield (
        "init-template",
        "matches",
        "matches" if matches else f"expected rendered task and {sorted(files)}, got {sorted(created)}",
    )

    supported = state.read_bytes()
    state.write_bytes(supported.replace(b'protocol_version: "3.0"', b'protocol_version: "99.0"'))
    before = snapshot()
    result = cli("init", "--adapter", "claude", check=False)
    refused = result.returncode == 2 and "existing state authority is incompatible" in result.stderr
    preserved = before == snapshot()
    yield (
        "unsupported-version",
        "refused, unchanged",
        ("refused, unchanged" if refused and preserved else f"{diagnostic(result)} {preserved=}"),
    )
    state.write_bytes(supported)

    # Make a throwaway history. No dependency on a particular checkout or SHA.
    command("git", "init", "--quiet", "--template=")
    labels = root / "labels.txt"
    labels.write_bytes(b"quantity=Qty\n")
    sample = root / "sample.txt"
    sample.write_bytes(b"Qty\n")

    def commit(message: str) -> None:
        command("git", "add", ".")
        command("git", "commit", "-qm", message)

    commit("Synthetic export")
    task.write_bytes((FIXTURES / "labels.yaml").read_bytes())
    decision = task.parent / "decision.md"
    decision.write_bytes(b"Keep quantity as the stored key so saved exports still work.\n")
    git_subject = cli("subject", "git", labels.name).stdout
    digest = cli("subject", "sha256", sample.name).stdout
    header = f"---\ntask_ref: {ACTIVE}/task.yaml\n"
    (task.parent / "handoff.md").write_text(
        f"{header}{git_subject}---\nThe next check needs the narrow export layout.\n", encoding="utf-8"
    )
    (task.parent / "review.md").write_text(
        f"{header}{digest}mode: fresh_context\nverdict: passed\n---\nThe sample uses the short label Qty.\n",
        encoding="utf-8",
    )

    other = root / "work/active/T-002-notify"
    other.mkdir()
    (other / "task.yaml").write_bytes((FIXTURES / "notification.yaml").read_bytes())
    (other / "authority.md").write_bytes(b"The fixture owner allowed one simulated notice for receipt 42.\n")
    action = other / "action.yaml"
    safe = (FIXTURES / "unknown.yaml").read_bytes()
    action.write_bytes(safe)
    commit("Two tasks, one recovery focus")

    # Read back via the documented entry point, with a second task to disambiguate.
    def focused_task(project: Path) -> dict:
        focus = load_flat_yaml(project / "project/state.yaml").get("active_task")
        if focus != FOCUS:
            raise ValueError(f"expected recovery focus {FOCUS}, got {focus!r}")
        return load_flat_yaml(project / "work/active" / focus / "task.yaml")

    record = focused_task(root)
    fields = tuple(record.get(key) for key in ("goal", "scope", "non_goals"))
    target = ("Give local exports a short label", ["labels.txt"], ["Keep stored keys unchanged"])
    yield "recover-boundary", repr(target), repr(fields)
    yield probe("valid-handoff", "--focus")
    yield probe("unknown-retry-disabled", "--full")

    # Recover using only committed history, with no origin or shared object store.
    clone = root.parent / "clone"
    command("git", "clone", "--quiet", "--no-local", "--template=", ".", str(clone))
    command("git", "remote", "remove", "origin", cwd=clone)
    recovered = focused_task(clone)
    decision_ref = decision.relative_to(root).as_posix()
    cloned_decision = clone / decision_ref
    same_task = recovered == record and recovered.get("decision_refs") == [decision_ref]
    same_decision = cloned_decision.is_file() and cloned_decision.read_bytes() == decision.read_bytes()
    expected = "same focused task and decision"
    observed = expected if same_task and same_decision else f"{same_task=} {same_decision=}"
    yield "clone-recover", expected, observed
    yield probe("clone-valid", "--full", cwd=clone)
    cloned_decision.unlink(missing_ok=True)
    missing_decision = "decision_refs[0]: referenced path does not exist"
    yield probe("clone-missing-decision", "--full", missing_decision, cwd=clone)

    action.write_bytes(safe.replace(b"retry_allowed: false", b"retry_allowed: true"))
    yield probe("nonfocus-isolated", "--focus")
    yield probe("unknown-retry-enabled", "--full", "unknown action must set retry_allowed: false")
    action.write_bytes(safe)

    original = decision.read_bytes()
    decision.unlink()
    yield probe("missing-decision", "--focus", missing_decision)
    decision.write_bytes(original)

    labels.write_bytes(b"quantity=Count\n")
    yield probe("active-git-drift", "--full", "handoff_ref:subject: git subject is stale")
    labels.write_bytes(b"quantity=Qty\n")
    sample.write_bytes(b"QTy\n")
    yield probe("active-artifact-drift", "--full", "review_ref:subject: artifact subject is stale")
    sample.write_bytes(b"Qty\n")

    cli("archive", FOCUS)
    moved = (root / "work/archive" / FOCUS / "task.yaml").is_file() and not task.exists()
    cleared = load_flat_yaml(state).get("active_task", "missing") is None
    yield (
        "archive-move",
        "moved and cleared",
        "moved and cleared" if moved and cleared else f"{moved=} {cleared=}",
    )
    labels.write_bytes(b"quantity=Count\n")
    yield probe("historical-git-drift", "--full")
    sample.write_bytes(b"QTy\n")
    yield probe("archived-artifact-drift", "--full", "review_ref:subject: artifact subject is stale")
