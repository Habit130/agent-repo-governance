# Gate, Merge watch and owner live checks

Start with [Build and verification](../agents/build.md) for the ordered checks and
habit-only commands. This reference describes the current state.

## Merge watch

The rendered `.github/workflows/merge-watch.yml` and `.github/governance/merge_watch.py`
come from version 9's fixed templates under `generator/govern-repository/store/9/templates/`
(#41 §9). For what the audit records, its evidence and enforcement boundary, see the
[Merge watch module contract](../../.github/governance/merge_watch.py).

**Version 5** follows [Review bots](../agents/review-bots.md) for enabled bot
selection. The [Merge watch module contract](../../.github/governance/merge_watch.py)
covers historical record resolution, reviewer identity, the evidence cutoff and proof for
the companion Reviewer.

The `actions: read` permission lets the audit identify the linked Copilot workflow by its
job, run, head and check suite. The public sandbox recording on #131 supplies the positive
producer control. Run `python3 tests/run.py suites merge-watch` for the offline Copilot
replay. Apply [Copilot code review](../agents/review-bots.md#copilot-code-review) for the companion
Reviewer. The replay asserts the posted record for an omitted summary entry, a missing
successful status, or both.

For the hosted check of a v5 render, pass `--version 5` to
`prepare` with the public sandbox's `merge-watch-v4-high`, `merge-watch-v4-medium` and
`merge-watch-v4-miss` probes. These probes exercise Codex. The prepared version selects
the summary format for the probe PRs. Read back each v5 probe's summary title and check
it against [On the PR](../agents/merge-summary.md#on-the-pr). Require `Security review applies: no`
on both high probes, which change only a sandbox text file. The recorded v4-to-v5 Upgrade
and v5 follow-on in the offline `merge-watch` suite check the transition under the
[module contract](../../.github/governance/merge_watch.py).
On incomplete evidence the workflow prints `INCOMPLETE`, posts independently supported
miss records and exits 1.

For **version 6 through 8**, prepare the same three public-sandbox probes with the version
under test (for the v8 cut, `--version 8`). The
planted high-risk miss must name the probe's head, its declared tier and the missing
`reviewer, merge-summary` in the squash commit's push run. This exercises the workflow
token's read of the merge-time PR description. An `INCOMPLETE` line identifies
the evidence the workflow could not establish and appears in the probe result.

For **version 9**, prepare the botless `merge-watch-v9-high`, `merge-watch-v9-medium`
and `merge-watch-v9-miss` probes in the public sandbox (`--version 9`). Prepare renders
version 9 with an empty enabled bot list, and no bot runs:
the clean probes post a successful `Reviewer` status and a summary listing only
`self-verification` and `reviewer` (the high probe also records
`Security review applies: no`), and habit merges each with its printed pinned
command. The planted miss is a medium merge with no `Reviewer` status and a summary
omitting `reviewer`; its push run must report exactly one `missing-review` record
lacking `reviewer, merge-summary`.

For **version 10**, prepare the botless `merge-watch-v10-high`,
`merge-watch-v10-medium` and `merge-watch-v10-miss` probes in the public sandbox
(`--version 10`). Prepare renders version 10 with an empty enabled bot list, and
no bot runs: the clean probes post a successful `Reviewer` status, a `COMMENTED`
PR review submitted with `gh api --input` whose body carries a four-field
Reviewer session mark, and a summary listing only `self-verification` and
`reviewer` (the high probe also records `Security review applies: no`), and habit
merges each with its printed pinned command. The planted miss keeps the passing
status and the `reviewer=clear` summary but posts the literal local path string
as the review body (the sandbox #354 shape); its push run must report exactly
one `missing-review` record lacking `reviewer`.

- **GitHub's facts it relies on**, from github/docs at `6cbe641`, read 2026-10-30:
  - `on.workflow_run.workflows` takes the patterns of the workflow syntax's Filter pattern
    cheat sheet ("You can use special characters in path, branch, tag, and workflow name
    filters"): `**` matches any characters, `/` included, and `!` at a pattern's start
    negates the positive patterns before it. `["**", "!merge-watch"]` matches every
    workflow but Merge watch, whose `name:` is `merge-watch`; a workflow without one is
    named by its file path.
  - `workflow_run` fires only for a workflow file on the default branch, its `branches`
    filter names the branch the triggering run ran on, and chaining stops at three levels.
  - The Codex review bot keeps one summary comment per PR by
    `chatgpt-codex-connector[bot]`, edited in place, holding
    `<!-- codex-review-state:v1 {...} -->` (PRs #66 to #85).
  - History, read by versions 1 and 2 only, which version 3 retired: Bugbot's check run came
    from the app `cursor` (PR #85's head `bfec87b`), and Cursor concluded a finished review
    `success`, `neutral` (findings, a newer commit's cancellation, or an internal error) or
    `failure` (findings, when set to fail on them), and never `skipped` (Cursor's Bugbot
    docs, CI check statuses, read 2026-10-30).
  - The list endpoint `commits/{ref}/statuses` gives each status's `creator`, newest first;
    the combined `commits/{ref}/status` doesn't, so the script reads the list (GitHub's REST
    reference for commit statuses, read 2026-10-30).
  - Ticket #63 measured about six AI credits per Copilot review requested at Lite in the browser.
  - Copilot code review, observed on the two sandboxes in #131 (2026-11-10 and 11-11), not
    documented: a review by `copilot-pull-request-reviewer[bot]` with
    `is_copilot_code_review` true and `commit_id` the head, and a `copilot-pull-request-reviewer`
    check run from the `github-actions` app, completed `success`, on the head. After a push
    the old review keeps its old `commit_id` and the new head has no check run until a new
    request. The workflow token with `pull-requests`, `checks` and `actions` read reads all
    of it. A request from the agent account is silently dropped, and Copilot's own review
    event starts a workflow only after approval, so Merge watch reads Copilot on its push
    run. A change in these fields yields false miss records, never a blocked merge.
- **The live check** is below, under Merge watch's live check.

## The owner script and live checks

The [owner script](../../.github/governance/owner.sh) documents preconditions, write order and exit codes.
From 2026-12-02, GitHub blocks `pull_request_target` in public repositories without the event policy.

- **The owner-script command**: see [habit-only commands](../agents/build.md#commands-only-habit-runs).
- **GitHub's facts it relies on**, read 2026-10-28: the GitHub Actions app's id 15368 from
  `GET /apps/github-actions`; the admin role's bypass actor id 5 from GitHub's own exported
  rulesets in `github/docs` at `57f571f`, since no prose states it; the repository-level
  Actions policy endpoints `/repos/{owner}/{repo}/actions/policies` and their allowlist-only
  `restrict_action_events` rule, from the same commit. GitHub returns rulesets and policies
  with fields the script never sent and leaves `update` bare, so it compares only what the
  target declares. Ruleset ref patterns are Ruby's `File.fnmatch` with `FNM_PATHNAME`
  (`github/docs` at `57f571f`, "Using `fnmatch` syntax", read 2026-10-29). The script
  decides which rulesets apply to the default branch with a step-by-step port of Ruby's
  `fnmatch`, `fnmatch_helper` and `bracket`. `tests/fixtures/owner/ref-patterns.json` records
  Ruby's own answers, which Seam D checks row by row. GitHub refuses a backslash and doesn't
  support complementing a set with `^` (same source), so a ruleset whose pattern has either is
  never removed: the report fails it and names the reason. The live probe `owner-state` asks
  `/usr/bin/ruby` itself instead of sharing the port.
- **Live checks** use the agent account in the two sandboxes only. List registered probes
  with `python3 tests/live/live.py --help`.
  1. habit runs the line from `live.py sandbox-command` once and connects the bots for the
     checked version in both sandboxes (Codex connector, Copilot for v3, Cursor app for v2
     probes only). Version 9 checks connect no bot: its supported bots are optional extras
     and its probes render with zero enabled bots. Run `live.py seed --sandbox <s>` to accept
     the invitation and seed the empty branch.
  2. At the pushed head, run `live.py prepare --pr <n> --sandbox <s> --probe <name>...`.
     To check a later version, including the draft, pass `--version <n>`. habit runs the
     printed pinned merge, owner and probe commands in order. Keep their output in the check directory.
     For the v4 gate check, include `owner-state` and `owner-rerun` with the gate probes under `--version 4`.
  3. Run `live.py probe --state <dir>/prepared.json --probe <name>... --post` to post results
     for that commit. For owner reruns, select `--probe owner-state` without `--post` between habit's
     two owner commands.

## Ordinary-PR live-check reuse and the shared-sandbox pre-check

- **Ordinary-PR reuse**: an ordinary (non-cut) PR that needed a live check may keep an ancestor
  commit's passing sandbox result when the follow-up pushes touch only a closed allowlist of
  non-affecting paths. Judge it mechanically with
  `python3 tests/live/live.py reuse --tested <tested> --head <head> --ordinary`:
  the verdict judges only `live_checks` (`end_to_end` is not judged in this mode) and exits 0
  exactly when `live_checks.reusable` is true. The closed allowlist is repository documentation
  under `docs/`, top-level Markdown files, tests under `tests/` other than those in
  `tests/live/`, `tests/target_state.py` and the sandbox seed, the unit-duration metadata
  `tests/unit_durations.json`, and generator store change notes. Any other path — generator
  templates or scripts, the live runner or probes, target state, the sandbox seed, or any
  unallowlisted file — makes `live_checks.reusable` false and names every affecting path;
  a non-ancestor or invalid commit fails closed with a non-zero exit and an `error`. The
  release-cut verdict without `--ordinary` is unchanged ([Cut a version](releasing.md#cut-a-version)).
- **Stateless pre-check**: `prepare` and `reset` query the sandbox's open PRs read-only before
  creating any branch, commit, push or sandbox PR, and `reset` also reads the sandbox's default
  branch. An active unmerged live-check or reset PR (its runner heads are
  `live/<12-hex>-<stamp>` and `reset/seed-<stamp>`), or (for `reset`) a default branch other
  than the seed's, refuses the run naming the conflicting PR number and URL; merge or close
  stale live-check or reset PRs first. Other open PRs do not refuse: gate-probe and adoption
  PRs are designed to stay open. The check is stateless: it uses no lock file, state database
  or GitHub write, and an unreadable listing fails closed.

## Owner permission verification

After adoption smoke, habit runs the printed [owner command](../agents/build.md#commands-only-habit-runs).
Capture the non-sensitive
`default_workflow_permissions` and `can_approve_pull_request_reviews` fields before and
after execution as maintainer evidence, alongside the full owner report. The agent's
readable rulesets/settings do not prove the workflow-permission postcondition. A report
that approval was already disabled also needs those fields to establish the preserved
default. The later generator `preconditions` run remains habit-run: it invokes the machine
check against habit's home (`AGENTS.md`, Verification by change).

Version 2 accepts only a valid `read` or `write` default and Boolean approval state. It
preserves that default when disabling approval, writes once, then reads back at most
three times (two-second intervals, five-second read timeouts). A changed default or invalid
state stops verification; an unconfirmed result is a failure, not a successful application.
Already-disabled approval needs no write. These are compatibility and observation repairs,
not evidence that an optional-field API failure or propagation delay was reproduced.

Reverting files does not restore GitHub settings: habit must rerun the corresponding
version's owner command after a revert.
For effective rules and recovery, follow [Checks first](../agents/merge-summary.md#checks-first).
The gate's shared GitHub Actions publisher leaves same-SHA stale-success limitations.

## Owner recovery checks

Run `owner-report`, `owner-state`, `owner-rerun` and `owner-recovery` in both sandboxes.
The separate `owner-private-secret` probe checks private-sandbox secret protection when that
check is in scope.

| Probe | Setup and evidence |
| --- | --- |
| `owner-recovery` | After initial owner application, habit captures the disabled-approval baseline, enables approval in sandbox settings without changing the default workflow permission, captures that state, runs the printed owner command, reads back both fields and repeats the owner command. The probe requires preserved `read`/`write`, disabled approval after repair and a zero-write repeat. Agents run none of these owner commands. |

Run setup probes without `--post` first, then the printed habit-only commands, then post
only when every assertion passes. A missing input is an incomplete check, never a skip.

Offline probe tests exercise the evidence judge, not GitHub's implementation. Record the
model head, sandbox PR, baseline, commands and full assertions with results. The live check
proves the retained owner repair, not reproduction of an optional-field API failure.

## The gate's live check

The [gate probes](../../tests/live/probes/gate.py) describe the setup and assertions.
For the PR, policy and changed-path sources, see the [gate module contract](../../.github/governance/gate.py).

- **From version 7**, the native gate job alone supplies the required check. On the successful replacement
  after a same-head body edit, verify the native job, suite and receipt, then inspect the independent
  ruleset result below. Run the rendered Merge summary's read-only judge and confirm commands on that
  probe PR and its final head from a fresh verified clone of the sandbox default branch. Record both
  outcomes on the cutting PR. After collecting the probe outcomes, save the passing receipt. Make a
  benign clarification to that probe PR's body, preserving its Risk declaration and head. The old
  receipt must hold handoff. Once the replacement run passes, judge and confirm again from a fresh
  verified clone and record the new receipt and run/attempt. Only the native job may account for
  the first passing required check in the earlier probe. The sandbox Initialize has no gate run.
- **Two steps after habit's merge and owner-script run:** habit runs `gate-rulesets`' one
  command, which sets the check up as the agent account and then makes the attempts; then
  `live.py probe --post` judges. No agent step comes between `prepare` and habit's command.
  The setup writes its observations to `gate_setup.json` and the attempts' targets to
  `gate_targets.txt` in the check directory, where the judgment reads them.
- **First blocked handoff.** As soon as the Builder cannot supply habit's step, name the
  step and the reason once. Give habit the prepared delivery commit and the current PR
  head. For each completed check, cite its result and the revision it covered (including
  the sandbox head for sandbox observations). List the unrun checks and the evidence
  still needed on the current head, even after a documentation-only push. At a version's
  cut, a `live.py reuse` verdict carries an earlier commit's results instead
  ([Cut a version](releasing.md#cut-a-version)).
  Hold the merge handoff. Ask whether habit wants to wait for passing results on this
  head or waive the eligible verification row for this head under the existing waiver
  rule. Record any waiver separately with its row, head and owner comment link, keeping
  each check's actual result, including “not run.” [Waivers](../agents/review.md#waivers)
  When the report names the reviewed head and every required assertion passed, proceed
  without requesting a decision on this check.
- Only habit runs the attempts. Claude Code auto mode refused them on 2026-10-30.
  [gate_attempts.py](../../tests/live/gate_attempts.py) defines the exit codes and output markers.
  After a setup failure, give the output to the Builder before retrying. If a push or merge succeeds, stop and return to habit for a product decision.
- **Version 4's review probes (#183, #187)**, public sandbox only: from the committed,
  pushed delivery head, run
  `python3 tests/live/live.py prepare --pr <n> --sandbox public --probe merge-watch-v4-high --probe merge-watch-v4-medium --probe merge-watch-v4-miss --directory <dir>`.
  These render version 4 from the delivery checkout using the runner's fixed test
  configuration. Each probe uses Codex in the single `bot-1` slot. Run the gate probes
  in a separate check.

  habit merges the render PR using its printed pinned command and runs its printed owner
  command. Then run
  `python3 tests/live/live.py probe --state <dir>/prepared.json --probe merge-watch-v4-high --probe merge-watch-v4-medium --probe merge-watch-v4-miss`
  once to open the three probe PRs and write habit's command targets. The initial results
  say that habit's steps and merges are pending. All probe writes use the agent account:
  - `merge-watch-v4-high`: a successful `Reviewer` status and a summary listing
    `self-verification`, `bot-1=clear(codex)` and `reviewer=clear`; no miss.
  - `merge-watch-v4-medium`: no `Reviewer` status and a Builder summary listing only
    `self-verification` and `bot-1=clear(codex)`, stating that no independent session looked
    at the change; no miss.
  - `merge-watch-v4-miss`: high, no `Reviewer` status, and a summary omitting `reviewer`;
    exactly one `missing-review` record lacking `reviewer, merge-summary`.

  See [Review bots](../agents/review-bots.md) for provider request steps, wait durations and the ordinary PR retry policy.
  Count an existing completion under the same rules. Rerun the probe command to collect reviews, post the summaries and
  report `READY`. A requested bot has its 30-minute wait; no answer is an environment
  blocker. habit alone runs each printed pinned merge after `READY`. After all three
  merges, run the same probe command with `--post`: every assertion must pass, and its
  PR comment names the delivery commit and sandbox heads. Clean probes reject transition
  `NOTE` lines; the miss probe checks the exact run result and record's six field lines.
  These statuses and summaries are sandbox probe data, not a real Reviewer session.
- **The private sandbox (#53)** takes the same probes, unchanged: `prepare --sandbox private`
  and the same `--probe` names. They read the repository, default branch and confirmed checks
  from the context, and `gate-trigger` expects the event policy skipped (`已跳过`) there.
- **GitHub's facts they rely on**, read on 2026-10-30 from `Habit130/governance-sandbox`,
  and from github/docs at `6cbe641`:
  - A `pull_request_target` run's `head_sha` is the PR head. Its job checks out the default
    branch, whose commit the gate's log line names. The job's own check run and the
    script's posted one are both `governance-gate` from GitHub Actions (app 15368), in
    different check suites. On 2026-11-28, on this repository's PR #348 head, both sat in
    the gate run's own suite. Version 6's merge-handoff recheck needs one success in that
    suite, where the job's own check run always is.
  - A body edit (`edited`) runs the gate again on the same head. The first run's failing
    check run stays on the head, but a merge rejection then names no required check.
  - Skip instructions in a commit message don't stop `pull_request_target`
    (`skip-workflow-runs.md`). With no app pinned, a same-name check and status must both
    pass (`troubleshooting-required-status-checks.md`).
  - GraphQL's `isRequired` reads `true` for the agent's same-name status, so it is no
    evidence of what satisfies a pinned check. The agent's own merge state always reads
    `BLOCKED`, because the Merge ruleset restricts updates.
  - The rejections, quoted:
    - A direct push gets `GH013` with one `- ` line per rule: `Changes must be made
      through a pull request.`, `Required status check "governance-gate" was not set by
      the expected GitHub app.` and `Cannot update this protected ref.`
    - A force-push to another branch gets `Cannot force-push to this branch`.
    - A merge gets HTTP 405, `Repository rule violations found`, with
      `Required status check "governance-gate" is failing.` while the gate fails, and
      `Cannot update this protected ref.`
## Merge watch's live check

- **Reading a run's log.** GitHub redirects it to Azure Blob Storage. On 2026-10-31 `gh` 2.98
  timed out in the TLS handshake with that host from habit's machine, while `curl` reached
  it, and `GODEBUG=tlsmlkem=0` cleared it. When the probes report that a log couldn't be
  read with `TLS handshake timeout`, run `live.py probe` with that variable set.
- **Cancelled default-branch run (#135):** prepare the public sandbox with
  `--probe merge-watch-cancelled --probe merge-watch-miss`. This combination renders
  version 3 with the per-call opt-in; other probes retain version 2.
  Prepare refuses an existing open `red-default-branch` record. Resolve that record before
  preparing; the probe never closes an unrelated record.
  The render PR includes a unique workflow and marker. Only a default-branch push changing
  that marker triggers the workflow; its sole job sleeps for two minutes with a one-minute
  timeout. habit merges the render PR and runs the printed owner command, as usual.
  Run `live.py probe` after GitHub completes the timeout and Merge watch's `workflow_run`
  run; if still pending, retry. The probe reads the cancelled run, GitHub's timeout
  annotation, Merge watch's own successful run and log, and the exact six-field miss record
  from GitHub. A manual cancellation is insufficient evidence.
  Once every assertion passes, it closes only that verified sandbox record and reads back
  its closed state. The marker and workflow remain as evidence: later pushes leave the
  unique marker unchanged, so they do not trigger the timeout. Preserve both together;
  deleting the marker alone would trigger it again. Post the passing results with
  `live.py probe --post`; `merge-watch-miss` also verifies the render merge's push path.
- **The private sandbox (#53)** takes the same probes, unchanged: `prepare --sandbox private`
  and the same `--probe` names. They read the repository and default branch from the
  context, and habit's commands name that repository.
- **GitHub's facts they rely on**, from github/docs at `85c3298`, read 2026-10-31:
  `github-token-scope-descriptions.md` lists `contents`, `pull-requests`, `issues`, `checks`,
  `statuses` and `actions` as the permissions behind what the script reads and writes, and
  sets every unlisted permission to `none`. A run's log comes from
  `actions/jobs/<id>/logs`, the gate's read, through `gh api --allow-escape-sequences`.
