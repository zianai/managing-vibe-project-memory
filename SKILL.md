---
name: managing-vibe-project-memory
description: Maintain minimal repository-backed context for software-project recovery, decisions, handoffs, and reviews across sessions or agents, with risk-adaptive human, visual, and external-action alignment.
---

# Managing Vibe Project Memory

Keep a project recoverable without replaying chat. Persist a fact only when future
work needs it, code/Git/tests cannot reliably and cheaply derive it, and it
remains useful across the intended boundary.

This distribution supports schema 3 / protocol 3.0. Reject other declared
versions without modifying their records.

## Host-Neutral Use

Use this skill with any host that can read its Markdown and project files.
Resolve links below relative to this skill directory, not the target project.
Read references and templates directly; Python is needed only to run the
initialization and validation helpers, not to obtain instructions or templates.
If execution is unavailable, work with the readable records within available
capabilities and report mechanical checks as not run. Never claim equivalent
validation from reading alone.

## Recover Current Work

Identify the target checkout root. Resolve project records and cite paths
relative to that root. From its parent, if the checkout is `project/`, read
`project/project/state.yaml` and cite `project/state.yaml`. Use actual reference
values, never example filenames or placeholders. Keep project references
inside the resolved root without following symlinks below it.

Read the root `AGENTS.md`, `project/state.yaml`, then the explicitly requested
task or, by default, the one named by `active_task`. Multiple tasks can coexist.
If the requested task is missing, report it instead of switching tasks.
Follow its `context_refs` and `decision_refs`. Read `handoff_ref` only when
`handoff_current: true`. Inspect relevant Git state, code and tests before editing.

For decisions that affect the next step, check the original sources, scope
and explicit replacements. If a required source is missing, name the gap.
If applicable authorities disagree, cite both. Pause affected work in either
case until resolved. Recheck after a ruling. Compare the effective choice
with the actual implementation. If it lags, describe the change needed
within scope. If it matches, verify the current subject. Neither a decision
nor a passing check proves user acceptance.

Internal subagents need only their delegated goal, boundary, acceptance,
relevant paths, and hazards. Their coordinator integrates durable memory.
Do not impose agent counts, roles, topology, models, tools, prompts, code
architecture, branch names, or commit counts.

## Initialize And Validate

Preview before initialization:

```bash
python3 <skill-dir>/scripts/init_project_memory.py <project-root> --project-name "Project Name" --dry-run
python3 <skill-dir>/scripts/init_project_memory.py <project-root> --project-name "Project Name"
python3 <skill-dir>/scripts/check_project_memory.py <project-root>
```

Default initialization creates exactly `AGENTS.md`, `project/state.yaml`,
and `work/active/T-001-initial/task.yaml`. Replace the proposed task's
placeholders with the real goal, scope, non-goals, acceptance, and risk.
Optional adapters and milestones require explicit flags.

Initialization never overwrites existing files. Stop for incompatible state,
a root contract requiring manual merge, protected paths, or symlink redirection
at or below the resolved project root (symlinked ancestors are fine).
Preserve pre-existing and source-unknown changes. For a custom `AGENTS.md`,
use the dry-run inventory and [manual integration steps](README.md#existing-entry).
Exit 2 still means stop. Never replace the existing entry to make init pass.

The optional `scripts/project_memory.py init|check` dispatcher invokes these
same implementations. Its `guide` and `template` commands only print existing
resource files; they are not prerequisites for reading them. Its read-only
`subject <project-root> {git|worktree|sha256} <path>...` command prints the
exact `subject` lines a handoff, review, or action record needs.

Archive a finished or abandoned task with `project_memory.py archive
<project-root> <task-id>` (try `--dry-run` first), never a hand move; then run
`--full`, stage only the paths its printed `git add` command names, and commit.
It refuses, without writing, a move or rewrite that would touch
`protected_paths` or invalidate a claim.

Use default/`--focus` checks during work and `--full` for all current-protocol
tasks, including archives, before completion or audit. `ERROR` lines fail the
check; `WARNING` lines are advisory and keep exit code `0`. A warning that the
goal or scope mentions a consequential effect asks you to judge it: if the
effect is real, raise `risk` or add the matching `risk_reasons` entry. A warning
that a `risk_reasons` entry is not listed usually means a typo that dropped its
risk floor: fix the spelling, or write an extension as `custom-<level>:<slug>`.

## Load The Relevant Detail

- Read [continuity-kernel.md](references/continuity-kernel.md) when creating or
  updating records: schemas, field ownership, subjects, and claim freshness.
- Read [field-reference.md](references/field-reference.md) for the exact fields,
  allowed values, and checker rules of every record, and how to produce subjects.
- Read [human-alignment.md](references/human-alignment.md) when a human-owned
  decision, material scope/risk change, or reserved acceptance matters.
- Read [visual-alignment.md](references/visual-alignment.md) when visual
  preference, unresolved IA/interaction, costly implementation, consequential
  UI, or design-conformance claims activate visual alignment.
- Read [high-impact-actions.md](references/high-impact-actions.md) for
  production, publication, sensitive data, payment, messaging, security, legal,
  or irreversible effects.
- Read [parallel-harness.md](references/parallel-harness.md) only when separate
  harnesses actually mutate concurrently and need independent recovery/merging.

## Record Events And Claims

Create decisions only for durable choices; handoffs only when responsibility
crosses a boundary and task/Git/decisions/tests omit needed transient semantics;
reviews only for formal verdicts. At a real handoff with otherwise lost context,
create or refresh the record without waiting for the human to request it.
Skip it when task/Git/decisions/tests already suffice. Create evidence and action records when their
use is triggered. Use the linked [record templates](references/continuity-kernel.md#record-templates)
as starting points, never as empty mandatory packages.

Keep implementation, test success, independent verification, human design
approval, completion acceptance, and target-user validation distinct. Bind
claims to the exact commit, patch, artifact, or provider revision; changing that
subject invalidates the claim.

Treat material authority conflicts as unresolved. Do not turn agent-relayed
permission into direct human authorization. Reconcile uncertain external
results before retrying. Reinspect paths and subjects at the action boundary:
local structural checks cannot eliminate concurrent rename, hardlink aliasing,
or rewritten-history trust risks.
