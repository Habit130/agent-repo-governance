# Build and verification

A build document describes the current state only, and changes only when a command or
procedure changes. Keep historical counts and delivery narratives in Git history, issues
and PRs. Observed GitHub and review-bot behavior stays in the topic references.

What a PR needs by what it changes is `AGENTS.md`, This repository, Verification by
change. Human-facing setup stays in `README.md`.

## Commands

Run all applicable steps in order. CI shards step 6 across three macOS jobs.
Step 7 prints the comparison asserted by the `materialized-version` suite.

For local Verification, including a Reviewer's rerun, compare the resolved executable and
version of `python3` and `/usr/bin/python3` before step 4. The command prints them in that order.

```sh
python3 -c 'import os, sys; print(os.path.realpath(sys.executable), sys.version.split()[0])' &&
  /usr/bin/python3 -c 'import os, sys; print(os.path.realpath(sys.executable), sys.version.split()[0])'
```

If both lines match, skip step 4 locally because step 6 runs every Linux suite under the same
interpreter. Otherwise, run step 4 as listed. For PR delivery, the Builder records the skip,
its reason and both output lines in the evidence comment in place of step 4's result.

| Step | Command | Evidence / notes |
| --- | --- | --- |
| 1. Whitespace | `git diff --check origin/main...HEAD` | Also run `git diff --check` before committing. |
| 2. Stored form | `python3 tests/run.py stored-form` | Checks all tracked stored paths. |
| 3. Release check | `python3 tests/run.py release-check --base "$(git merge-base origin/main HEAD)" --head HEAD` | Use the merge-base so newer default-branch fixtures are outside the comparison. |
| 4. Linux suites | `python3 tests/run.py suites --job linux` | Apply the local interpreter rule above. |
| 5. Python 3.9 and bash 3.2 | `/usr/bin/python3 tests/run.py py39` | Requires Python 3.9 and checks shell syntax under /bin/bash. |
| 6. Every suite under 3.9 | `/usr/bin/python3 tests/run.py suites --all` | Run unsharded locally. |
| 7. Exact comparison | `python3 tests/run.py exact-comparison` | The tally sample must report empty `differences`. |
| 8. Committed whitespace | `git show --format= --check HEAD` | After committing. |
| 9. Scope | `git diff --stat origin/main...HEAD` and `git status --short` | Inspect against the ticket. |

`tests/run.py suites <name>...` runs single suites while working. For runner options and
coverage, read [Testing](../build/testing.md).

## CI

The [CI workflow](../../.github/workflows/ci.yml) defines the jobs, runners and commands.
Record the push run on the actual squash commit as after-merge smoke. Merge watch observes
a failed default-branch run for a `red-default-branch` miss record.

**Verification coverage** on a PR head, for `reviewer.md`, step 7: `linux` covers steps 2, 4
and 7 and the whitespace check on the checked-out commit (`git diff --check HEAD^1 HEAD`, the
checked-out-commit form of steps 1 and 8), and `macos` covers steps 5 and 6 through its three
shards. On `pull_request` the checked-out commit is GitHub's synthetic merge commit, so that
coverage is for the commands those jobs run on that commit, not for exact-head forms. Steps 3
and 9 remain uncovered and run locally: step 3's merge-base release check (CI runs step 3 only
against `HEAD^1`, a different base) and step 9's scope inspection. `governance-gate` covers
none.

## Actions secrets

CI uses no Actions secret: the only token is the checkout's read-only `GITHUB_TOKEN`, not
kept in the checkout.

For the owner action follow `AGENTS.md`, Secrets. Use the ticket fields from
`planner.md`, Tickets.

## Commands only habit runs

- **Install and first-time setup.** Follow the [README](../../README.md). habit runs the
  [ready command](../../machine/ready.sh) in Claude Code with `!` and the
  [account wizard](../../machine/wizard.sh) in a terminal before the first install.
- **Owner script.** Print the repository-specific command with
  `python3 generator/govern-repository/scripts/govern.py owner-command --repository <owner/name>`.
  Only habit runs the printed command, with `!`.
- **Installed machine check**, against habit's home: `/usr/bin/python3
  ~/.agents/governance/machine/scripts/machine.py check`.
- **Sandbox setup and gate attempts:** habit runs `live.py sandbox-command`'s line and
  `gate-rulesets`' printed command, including its agent-account push and merge attempts.
  That one combined command, `tests/live/gate_attempts.py --state <check>/prepared.json`,
  first runs the gate probes' setup as the agent account, then the attempts.
  See [live checks](../build/live-checks.md) for setup, evidence and stop conditions.
- **Release Initialize:** habit runs the line printed by `live.py end-to-end`, then
  `/cut:govern-repository` in that Claude Code session. See [Releasing](../build/releasing.md).
- **Review requests, pinned merges, waivers and settings:** habit follows each printed
  command or browser step in [live checks](../build/live-checks.md) and
  [Releasing](../build/releasing.md). The normal delivery handoff is in `merge-summary.md`,
  The merge handoff.
  Generator `preconditions` remains habit-run: it invokes the machine check against habit's home.

## Operational constraints

- Store tracked files in the [runner's `AREAS`](../../tests/run.py) using the
  [stored-form encoding and `LOADED_NAMES`](../../generator/govern-repository/scripts/govlib/storedform.py).
- Suites build their git repositories under the system temporary directory, isolated from
  user and system git config, and reach GitHub and Codex only through `tests/standins/`.
- For governance deliveries, verify paths, links, headings, router targets, unresolved
  rendering placeholders, and ignore behavior with `git check-ignore`. Template prompts
  are intentional. Parse changed JSON when present.
- The shared resources are the two sandbox repositories. Allocate one explicitly in the
  ticket before parallel writers use it (`AGENTS.md`, This repository).

## Topic index

| When the work needs | Read |
| --- | --- |
| Suite selection or coverage, draft development, parser contracts, Codex-policy or ref-pattern corpora | [Testing](../build/testing.md) |
| Generator commands, refusals, rendering, comparison or observed GitHub API behavior | [Generator command line](../build/generator.md) |
| Install, machine check, account wizard, Codex observations or refreshing skill copies | [Machine and skill copies](../build/machine.md) |
| Gate, Merge watch, owner script, sandbox preparation or live evidence | [Live checks](../build/live-checks.md) |
| Cutting a version, release Initialize, adoption checks or retired scenario reference | [Releasing](../build/releasing.md) |
