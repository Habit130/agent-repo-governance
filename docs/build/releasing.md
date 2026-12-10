# Releasing

Start with [Build and verification](../agents/build.md) for the ordered checks and
habit-only commands. This reference describes the current state.

A version is released once its `generator/govern-repository/store/<n>/change-note.md` is on
the default branch (#44 §4). From then on the release check freezes the whole version
directory. Develop subsequent fixes in the
[unpublished draft](testing.md#unpublished-model-development).

## Cut a version

Prepare both changes in the cutting PR.

1. Add the final `change-note.md` to draft version N. `govern.py change-note <path>` reads
   the note's two fields.
2. Copy the resulting version directory to N+1, preserving the tracked files and their Git
   modes. Leave the root `change-note.md` out of the copy and change the top-level
   `version` integer in the copied `manifest.json` to N+1. Preserve every other byte.

The cutting PR's end-to-end run (#44 §11) is an Initialize of the public sandbox. Review in
this repository clears first: on the head, CI and the [core Commands](../agents/build.md#commands) pass,
every review this repository's adopted policy requires on that head is complete — under the
adopted version 8 policy that includes the `bot-1` slot's completed review — and the Reviewer
has no open Important finding. Only then run the reset, this run and the version's live
checks, so review fixes land before the sandbox
runs. Every result names the commit it ran on. The version cut is the highest released one
in the store: `reset` reads this checkout's, and `end-to-end` the store in the plugin it
builds from the head's commit. Both read the version's manifest. Below version 9 they refuse a
version whose manifest names no supported review bots. From version 9 the supported bots are
optional extras in the sandbox Initialize: an empty enabled list is valid, neither sandbox
step requires or requests a bot, and the reset names no bot slot. From version 4 to 8, the
reset describes one review bot
slot and habit confirms the enabled list during Initialize.

1. **The reset.** `live.py reset --sandbox public` opens a sandbox PR whose commit holds exactly
   the materialized seed, `tests/fixtures/repositories/sandbox/repo/`, checked against the
   seed's `git write-tree`. It prints habit's two steps, in this order: the pinned merge once the
   PR's checks pass, then disabling the Gate ruleset in the browser, Merge and History staying
   active. The Gate ruleset has no bypass, so the sandbox's still-governed default branch judges
   the reset PR; its `Risk: high` line clears every floor the removed paths carry. Gate is
   disabled afterwards because the Initialize PR can't report `governance-gate` until its gate
   workflow is on the default branch. The reset reads the public sandbox only.
2. **The launch.** `live.py end-to-end --pr <n> --sandbox public` refuses, leaving nothing
   behind, unless this checkout is clean at the PR's head, the sandbox's default branch holds
   the seed's tree, Gate is disabled with Merge and History active, and no directory above its
   new one under the system temporary directory holds an `AGENTS.md`, `CLAUDE.md` or
   `CLAUDE.local.md`, which a session there would load. It clones the sandbox afresh. Beside the
   clone it builds the session-only plugin `cut` from the head's committed generator
   (`git archive`), so an ignored file in this checkout stays out. The seed holds no record, so
   the run is an Initialize at the version cut. It writes `end-to-end.json`: the before state,
   with the rulesets' enforcement, the version, the manifest's supported review bots (from
   version 9, supported but optional; the enabled list may be empty) and the
   plugin's identity hash, which the run's issue must name. Then it prints habit's line.
   It runs from any harness or a plain terminal.
3. **habit's run.** habit starts Claude Code with that line in a terminal of their own, never
   with `!`. The line sets no `GOVERN_SCENARIO_` setting, so the run reads real GitHub as the
   agent account on the real machine. habit types `/cut:govern-repository`: the bare name
   resolves the installed copy. habit answers the confirmation, which lists the three rulesets
   for the owner script to replace and, from version 3, the review bots to enable in preference
   order. From version 9, supported bots are optional extras with an empty list proposed by
   default, so habit confirms none or any subset in preference order; no bot request follows
   unless habit enabled one and the Builder asks. Then habit follows that run's Builder through
   the high path. Version 3 takes two bot slots, each covered by a review or the owner's
   waiver for the head. From version 4,
   choose the provider under [Review bots](../agents/review-bots.md) and follow the
   Builder's request instructions. From version 9 no bot is required on the Initialize PR's head.
   For the provider's position in the summary, see
   [On the PR](../agents/merge-summary.md#on-the-pr). Start the Reviewer with exactly the start
   instruction the Builder gives (#149). At version 3 its model vendor differs from the
   Builder's. From version 4 it differs from every Builder session that pushed to the PR.
   Read the high-risk report and run the pinned merge. Through version 4, say merged in the
   Initialize Builder's terminal. From version 5, a waiting original Builder needs no reply.
   If it stopped because waiting was unsupported or interrupted, or GitHub's evidence was
   inconclusive, habit may say “继续” (continue) in that original Builder chat. After product
   smoke passes, run the owner-script command when the Builder hands it to habit to restore Gate.
4. **The outcomes.** The cutting PR's Builder posts each step's outcome on the cutting PR,
   naming the commit it ran on. The issue's `generator_identity` equals `end-to-end.json`'s
   identity; the evidence includes habit's confirmation, the record at the version cut with the confirmed
   bot order, and the exact comparison. On the Initialize PR's head, verify self-verification,
   the Reviewer's Comment review and successful `Reviewer` status, and the Merge summary and
   high-risk report. For v3, record the completed review or valid owner waiver on that head
   for each bot slot. From v4, record the completed review filling the one slot,
   any fallback, and which Builder and Reviewer session marks establish the vendor check.
   From version 9, record the cross-vendor Reviewer's Comment review and successful status
   and, only if an optional bot ran on the head, its completed review; no bot slot, fallback
   or waiver is recorded for it. Record habit's squash merge and Merge watch's push run on it.
   From version 3 the run must
   report that it read the bots from the record the merge adds, say `No miss in this push event.`
   and have no `UNREADABLE` line. From v5 also require a successful push audit with no
   `INCOMPLETE` line. Record the after-merge report and the rulesets after the owner-script
   run. Run the version's live checks on the cutting PR through `prepare` and `probe`.
   Route every finding in generator-owned fixed content from the release Initialize into one
   `needs-triage` issue (for example, #352), including any fixed in the cutting PR, each
   marked as fixed with its commit. Triage then handles each finding under `planner.md`,
   [Misses](../agents/planner.md#misses).

After a later push, run `live.py reuse --tested <commit> --head <head>` once for each commit
a passing result names, and post its JSON output on the cutting PR. It reads git only, refuses
a commit that isn't an ancestor of the head, and judges each changed file; it proves the files
equivalent, never that the cited result passed. Where the field for that result, `end_to_end`
or `live_checks`, says `"reusable": true`, the result stands for the head with no reset or
waiver. Otherwise, or on an `error`, rerun it, the end-to-end run after a fresh reset.
A verdict speaks only for the `head` it names: after every push, run it again on the new head.
Only changes to the cut's change note, the next draft, test timing, `docs/`, the top-level
Markdown files and `tests/` outside the seed keep both results, except that a change to the
live runner, its probes or the target state keeps only the end-to-end run.

The cutting PR follows this repository's adopted version, version 8: one bot slot and a
Reviewer whose vendor differs from every Builder session that pushed to the PR.
After the merge, verify the squash commit's push CI on Linux and macOS and link its
Merge watch result. Once push CI passes, habit runs the install (README.md) and confirms
the installed version. Each repository adopts it by its own Upgrade. The cut's Merge summary
names the version, its urgency, the install and the remaining verification gaps (#44 §8, Trigger).

## Scenarios

Follow [Verification by change](../../AGENTS.md#verification-by-change) for the
model-scenario prohibition and the required evidence and Merge summary line.

In [#138](https://github.com/Habit130/agent-repo-governance/issues/138), habit approved this
standing arrangement, verbatim:

> 同意， 同意推荐。

At a release, the cutting PR's end-to-end Initialize of the public sandbox remains
required, unchanged, as Initialize's behavioral check (the release procedure above). This repository's Upgrade to the newly released version is Upgrade's
behavioral check; a failure there is a miss, repaired in a later version. Repair and
OpenCode have no behavioral check before release. This gap is accepted; a failure in use
is a miss.

Offline runner tests remain required and use no model.

The [retired scenario runner](../../tests/scenarios/runner.py) documents its historical fixture format.
