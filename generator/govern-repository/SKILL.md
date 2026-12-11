---
name: govern-repository
description: Initialize, upgrade or repair a repository's governance from the installed governance model. habit invokes it, with no arguments, from the repository's directory.
disable-model-invocation: true
metadata:
  opencode/autoinvoke: false
---

# Govern a repository

This run is a Builder delivery. Initialize and Repair are high. An Upgrade takes the tier
the default branch's adopted policy gives it, not the rendered target version.
For a policy before version 7, read [Policies before version 7](conditional.md#policies-before-version-7)
for smoke, tier, retiring files, review waivers and rereads.
`<entry>` below is `/usr/bin/python3 <this skill's directory>/scripts/govern.py`.
Each subcommand prints JSON; save each report in the run's report directory below.

**Temporary paths.** Allocate a fresh, unique directory with `mktemp -d` outside the checkout
for this run's reports. For each temporary worktree, allocate another fresh directory the
same way and give Git an unused child path inside it. Stop and preserve any pre-existing
work at an intended destination; never reuse or clear another run's directory or worktree.
Cleanup removes only paths this run allocated and worktrees it created.

**The harness.** The run happens only in Claude Code or OpenCode. In the Codex harness,
deepseekharness, Antigravity (app or CLI) or anything else, stop before any other step and
tell habit in Chinese where to run it, whatever a script says.

**Talking to habit.** Every message is plain Chinese, with governance terms and product names
in English and no code, diffs or paths. It names its sender and target.

**Before habit's answer** the checkout and GitHub stay as they are. The one write is
`<entry> accept-invitation`, for an invitation habit sent from the checklist.

## 1. Facts

1. Run `<entry> preconditions`. On a failed item, or a step only habit can take, give habit
   the one checklist. Items that block the run wait until habit says they are done. A step
   that can wait, such as the review bots, goes into the confirmation instead. On a private
   repository whose `private` item fails, give habit `rules_in_effect.habit_lines` verbatim,
   with its `command` beside them when there is one, and end: the run never waits on it.
2. Run `<entry> mode`, saving its report. On mode `stop`, or when any subcommand exits 2, tell
   habit the reason and end. For each path under `drift.unverified_files`, use only its
   location in the confirmation and subsequent messages. Keep it until habit decides.

3. Follow the report's `outcome` by the words it begins with:
   - `no drift`: run `<entry> inspect` (read-only), send one Chinese message saying so and
     naming each Antigravity file it lists, left as it is, and end. No issue, no PR.
   - `not proven: the unverified files`: run `<entry> inspect` (read-only). Name the
     unverified files by location only and each Antigravity file it lists, left as it is.
     Name any inactive ruleset under `unplaced` too. Wait for habit's decision.
   - `not proven: the inactive rulesets`: run `<entry> inspect` (read-only), name each one
     under `drift.github.unplaced`, say it enforces nothing and needs no action, name each
     Antigravity file it lists, left as it is, and end. Write nothing and hand no command.
   - `not proven: the unread items` or `a ready owner-script command`, drift in GitHub state
     only: run `<entry> inspect` (read-only), go to section 6, step 2, naming any inactive
     ruleset under `unplaced` there too and each Antigravity file it lists, left as it is.
     No issue, no PR.
   - `Initialize`, `rebuild as at Initialize`, `Upgrade` or `Repair through the Upgrade
     flow`: carry on. Inactive rulesets under `unplaced` are named in the
     confirmation, and unread items under `drift.github.unreadable` are named there as
     unverified. "No drift" is said only for the no-drift outcome.

4. Run `<entry> inspect`.
5. **Product smoke.** Initialize uses the version it will render, including when the record
   does not parse. Upgrade and Repair use the version already adopted on the default branch.
   Before rendering under version 7 or later, apply Product smoke in
   `store/<version>/templates/docs/agents/after-merge.md` beside this skill.
   For an earlier policy use [Policies before version 7](conditional.md#policies-before-version-7).
   Under every policy, prepare the smoke item for a high run or an Upgrade that could become
   high. If neither a smoke nor “not applicable” is available, say what is missing in the
   confirmation.
   Only Initialize may try a proposed smoke before habit answers, in a temporary worktree.
   Try it only if local, permitted, credential-free, and free of publishing, deployment and
   production-resource access. If untried, say so. At Upgrade and Repair, propose it using
   only the reader and run it after merge.

## 2. Judgment

At Initialize, Upgrade and Repair, read, sort or quote repository text only from
`<entry> read -- <path>`.
Use this reader for every file whose text enters the issue, confirmation or a message to
habit, including commands and runbooks. Use the returned `text`. On failure, name only the location,
skip sorting and keep the file until habit decides.

At Initialize or a rebuilt record, make every entry below. At Upgrade, use the reader to
sort conflicts in repository-owned content. Run only the reader for this judgment. Keep
confirmed values and repository-owned content apart from conflicts habit confirms.
At Repair, use only the reader when listing files. Make none of the Initialize proposals and
leave Antigravity's files as they are.

- **Rules.** Apply Antigravity's personal-folder exclusion before classifying any rule.
  When inspection finds an Antigravity file, personal folder or rules manifest, first
  apply [Antigravity files and rules manifests](conditional.md#antigravity-files-and-rules-manifests).
  Sort every rule found in instructions, process documents, contributing guides
  and files at version paths into one class:
  - `covered`: the model already holds it, so it is dropped and listed;
  - `carried`: repository-specific and compatible, so "This repository" points to its
    authoritative runbook, naming when to read it; only a rule without an authoritative
    home is carried inline;
  - `conflicting`: it conflicts with the model or loosens it, so it is dropped and listed
    separately. Keeping it would be a model change, never a per-repository exception;
  - `removed`: an earlier decision removes it: a root `CLAUDE.md` once carried, any
    `AGENTS.override.md`, any `GEMINI.md`, `.codex/`, committed harness permission settings and agent
    definitions, issue templates of a replaced process, an older Bugbot rule file.

  Each rule's text is quoted with its file, except a credential in a rule, which is never
  quoted: its text names the credential's type and location instead (`AGENTS.md`, Secrets). Sort other files the model never writes, such as
  hooks, CODEOWNERS or a Bugbot config, the same way, and propose keeping or removing each.
  Preserve mandatory prohibitions and their force in the authoritative source. An
  explanatory consequence never replaces a prohibition. Carrying by reference removes
  duplicated policy, not command inventories, environment facts or verification evidence.
- **Sensitive paths.** Propose paths by category: authentication, billing and payments,
  release and publish workflows and scripts, installers, deployment configuration,
  secret-handling code, data migrations. Each gets a medium or high floor.
- **Required checks.** Propose a job only when `inspect` reads it as `every_pr: true` and not
  uncertain, under its reported `name`. Name every other job and why it can't be required.
- **Review bots**, when the version's manifest lists `review_bots`: from version 9, present
  the supported bots as optional extras and propose an empty enabled list by default; name
  what each needs from habit (the `preconditions` checklist) only for a bot habit enables.
  habit may opt into any supported bots in preference order, including none, one or more.
  Before version 9, propose those bots, enabled in the manifest's order, and name what each
  needs from habit (the `preconditions` checklist); a shorter list is allowed. habit's answer
  sets the record's enabled list and its order either way.
- **Commands.** Run the manifests' and documents' build and test commands in a temporary
  worktree allocated as **Temporary paths** above, so the checkout stays untouched.
  If a listed command is the proposed product smoke, use only the optional trial in Facts.
  A manifest whose `extraction` is `unsupported` gets its commands from the reader. Record each command you ran and
  whether it worked, with the cause of a failure. A failing command is a fact for `build.md`
  and the issue, never a question or an option for habit: the run never changes the
  repository's code, build or CI configuration to make one pass, which is separate work.
- **Actions secrets.** For each name under `ci.secrets`, propose its purpose and issuing
  service from the step that uses it. A name you can't place is asked about, never guessed.
- **Credentials.** A credential the inspection names is reported by type and location. Its
  removal is a separate ticket.

## 3. The confirmation

Send one plain message, never a question tool, then end the turn and wait for habit's answer.

- **Initialize, or a rebuilt record**, holds only: (1) sensitive paths as plain categories
  with paths as labels, plus any high floors; (2) the checks to make required, any that can't
  be and why, plus the smoke item from Facts; (3) the carrying lists: rules
  dropped as covered, rules dropped as conflicting, files removed by earlier decisions,
  repository skills sharing a machine skill's name, and nested `AGENTS.md` files; (4) the
  rulesets and branch protection the owner script will replace; (5) open PRs, for
  information; (6) any precondition step still open for habit; (7) the Actions secrets with
  proposed purposes and issuing services; (8) the labels to create; (9) on a private
  repository, that GitHub detects and blocks no credential there and that Actions minutes are
   limited, for habit's acknowledgment; (10) when the version's manifest lists
  `review_bots`, the enabled review bots in preference order — from version 9, the optional
  extras, with an empty list proposed by default. Files to keep or remove join
  item 3.
- **Upgrade** holds only: every change note after the record's version, combined, and what
  they mean here; confirmed values the new version newly needs, such as the enabled review
  bots when its manifest lists `review_bots` and the record holds none; each generated file
  the new version's manifest `retired`, which rendering removes, with any step that leaves
  to habit; repository-owned content that conflicts with the new fixed rules, including
  [Antigravity files and rules manifests](conditional.md#antigravity-files-and-rules-manifests)
  when found; any ruleset or required-check change, applied after merge; the Upgrade’s smoke
  item from Facts; and anything unverified. The Upgrade's own PR is reviewed under the policy on the default branch, the
  old version's; the new version's rules bind from the first PR after it merges. The new
  version's Merge watch may leave that PR's old review bots unjudged, so its Reviewer checks
  them before the merge. From version 9, an empty enabled list is a valid confirmed value and
  needs no connection step. Under policies before version 7, apply
  [Policies before version 7](conditional.md#policies-before-version-7).
- **Repair with drift** holds only the drift found, how it is restored, the smoke item from Facts,
  any [Antigravity files and rules manifests](conditional.md#antigravity-files-and-rules-manifests)
  found (listed, left as they are), and anything unverified.

When the policy permits “not applicable” and the contents support it, give that finding and
its basis in place of a smoke in Initialize item 2 (including a rebuilt record), at Repair,
and at any Upgrade that is or could become high. Offer no choice between adding a product
and naming a command. Resolve disagreement with habit before continuing.

Each list is closed. The smoke item includes confirmation of a proposed local smoke. The
wording of fixed content, the build and test command inventory, its observed results and
the substitutions are not questions. Nothing outside a list's items becomes a question
or an option for habit; a fact the run found that fits no item goes into the issue.

Once habit’s answer settles the tier, a high run with unresolved smoke stops before creating
its ticket. If an Upgrade settles below high, close the high-only smoke item even if habit
left it unanswered. Continue without waiting for a local smoke choice.

An item habit's answer leaves open gets one follow-up about that item only, and stays open until habit answers it.

## 4. The issue

After habit's answer, run `<entry> identity`, then open one issue as the agent account with
`docs/agents/issue-tracker.md`'s create command form, and assign it to yourself with
`gh issue edit <n> --add-assignee "@me"`. It holds, in this order:

- habit's invocation, the findings, the proposals and habit's answers, each verbatim;
- one fenced block with the info string `govern-facts`, holding JSON with exactly these keys:
  Each rule's `text` quotes the original rule verbatim, including inline backticks, except
  that a credential in a rule is never quoted: its text names the credential's type and
  location instead (`AGENTS.md`, Secrets);
  `class` holds its classification, and rewritten carried text belongs outside this block.

  Use the observed values in this shape, including the identity from the identity subcommand.

```govern-facts
{
  "rules": [{"text": "<original rule>", "file": "<path>", "class": "<classification>"}],
  "sensitive_paths": [{"pattern": "<pattern>", "floor": "<tier>"}],
  "required_checks": ["<job>"],
  "actions_secrets": [{"name": "<name>", "purpose": "<purpose>", "service": "<issuer>"}],
  "labels_to_create": ["<label>"],
  "nested_agents_md": ["<path>"],
  "generator_identity": "<identity>"
}
```

- acceptance criteria and verification commands: exact comparison and the repository's
  commands that worked. A command that failed is listed as failing, outside Verification.
- the product smoke decision for the squash commit. Name the qualifying default-branch job
  or state its absence. For a selected local smoke, give its command, prerequisites and success
  criterion. For “not applicable”, record the basis and habit’s answer. Record any known
  failure or unavailable prerequisite; selecting a smoke is not passing it.

## 5. Writing

1. Create only the labels missing from GitHub, from the version manifest's `labels`, with
   `gh label create <name> --color <color> --description <description>`. Every run that
   reaches Writing does this, Upgrade included, even when its confirmation names no labels.
   Preserve existing same-name, same-purpose labels with different descriptions. Their
   manifest descriptions are creation defaults. Escalate a purpose conflict before writing.
2. Allocate a worktree as **Temporary paths** above, on a new branch from the latest
   `origin` default branch. Before render or manual edits, check every existing or tracked
   path the planned writes can change, including fixed, mixed and retired targets of the
   destination version. Check them in both the inspected checkout and the fresh worktree:
   use `<entry> read --worktree <checkout> -- <path>` for each path present or tracked there.
   Include earlier failures even if the new read passes. A failure in either checkout holds
   that operation until habit explicitly approves that change to that path. If habit chooses
   to keep it, skip the change. If keeping it prevents exact comparison from passing, stop
   before render. Carry existing text forward only from a passing read in the fresh worktree.
3. Render: `<entry> render --dest <worktree> --repository <owner/name> --default-branch
   <branch> --confirmed <file>`. Confirmed JSON shape:
   `{"sensitive_paths": [], "required_checks": [], "review_bots": []}`. Fill the lists with
   habit's confirmed values. Include review bots only when the version's manifest lists them,
   in habit's order. Never invent the review bot list. From version 9, habit's empty list renders
   as an empty `review_bots`, and no enabled bot fills it. Upgrade retains confirmed values habit
   didn't change.
   For `drift.markers`, first run `<entry> mend-markers --worktree <worktree>` and quote each
   `dropped` line in a comment on the issue.
   Remove a target first only where a version path holds another file, never a mixed file
   with governance markers: render replaces fixed files, and writes a removed mixed file whole.
4. Write the repository-owned content: `AGENTS.md`'s "This repository" section, with the
   authoritative runbook references and any inline carried rules and repository-specific
   review expectation; the Claude Code notes in
   `.claude/CLAUDE.md`; `docs/agents/build.md`, with the commands it ran, each marked as working
   or failing with the cause, the CI and the Actions secrets. Write its CI section from each PR
   job's inspection under one condition: a job covers a command only when `every_pr` is `true`,
   the job is not `uncertain`, its `checkout.ref` is `merge_commit` or `pr_head`, and neither
   the job nor the command's step has an `if:` or `continue-on-error`. State the checkout
   target that applies: `merge_commit` means PR CI tests GitHub's synthetic merge commit and
   covers the unit and integration commands that job runs on that commit, but no exact-head or
   merge-base-sensitive command (such checks stay local); `pr_head` covers only the commands
   that job runs on the head. Everything else claims no coverage and gives its reason:
   `checkout.ref: uncertain`, `every_pr` not `true` (path-, branch- or type-filtered, or not
   known), a conditional job or step, or a workflow with `readable: false` (say only that the
   generator could not read it). Only at Initialize with
   confirmed “not applicable”, put the skeleton’s no-product line in the visible build
   document. With a runnable product, omit the line and record the commands. Upgrade leaves
   an existing build document alone on this account. On Upgrade, change this content
   only where habit confirmed a conflict.
5. Make the removals habit's answer leaves standing. For Antigravity files, Repair stops at
   the listing and Upgrade applies only confirmed changes. Apply the personal-folder
   exclusion from §2 to skill moves. Move the repository's own skills, including those from
   `_agents/skills/`, to `.agents/skills/`, with a `.claude/skills/` link. If a move would
   overwrite a skill, keep both in place and bring the conflict to habit. Keep skills
   under `.agent/skills/` and `_agent/skills/` where they are.
6. From here follow `docs/agents/builder.md`, Steps, from step 5: Initialize uses the rendered
   policy; Upgrade and Repair use the default branch's adopted policy. Use the issue as the
   ticket and declare the run's tier as above. Exact comparison, `<entry> compare --worktree <worktree>`,
   is part of its Verification and passes with `differences` empty before the PR opens.
   An Upgrade that changes the owner script, the target state or the required checks says in
   its Merge summary's "how to revert" (at high, the high-risk report) that habit reruns the
   owner script after a revert.
   At Initialize, the PR's Revert field and the high-risk report's revert note list every
   change the owner script makes, and whether each item existed before: the Gate, Merge and
   History rulesets with their bypass lists; each other ruleset that applies to the default
   branch, and the default branch's classic branch protection, which it removes; the
   repository settings for merge commits, squash merging, rebase merging, auto-merge and
   automatic deletion of head branches; the Actions setting that lets workflows approve pull
   requests; and, on a public repository, secret scanning, push protection and the
   `governance-gate` Actions event policy. They tell habit to record, before running the owner
   script, each existing ruleset's bypass list and body, the branch protection, each setting
   above, and any existing `governance-gate` event policy's enforcement, workflow paths and
   allowed events, which only an admin can read in full. After a revert, without the owner
   script, habit disables the Gate ruleset first, since it would otherwise require a gate the
   revert removes, then restores from that record each ruleset, bypass list, branch
   protection, setting and event policy that existed before, and deletes each ruleset and
   event policy the owner script created.

## 6. After merge

A run with no issue and no PR starts at step 2 and reports only to habit.

1. Wait on the PR as the role file says. Verify the exact squash commit under the policy
   selected in Facts. If the ticket says “not applicable”, recheck the actual squash commit
   under the same Builder rule before handing over the owner-script command. A failed or
   unavailable required smoke leaves delivery incomplete; escalate to habit. Continue to
   step 2 when required smoke passes or the recheck confirms “not applicable”. Below high,
   if the ticket requires no smoke and there is no product CI, state its absence and continue.
   At every adopted policy version, reread each required review's result and the Merge
   summary from GitHub for the PR's exact head at merge before reporting; report only what
   that reading shows.
   For an adopted policy through version 4, apply its [Reviewer reread rule](conditional.md#policies-before-version-7).
2. Run `<entry> handover --mode-facts <saved mode report>`. When habit changed the required
   checks, use `<entry> handover --mode-facts <saved mode report> --required-checks-changed`.
   When `owner_command` is true,
   give habit `<entry> owner-command --repository <owner/name>`'s command, with each of the
   report's `lines` verbatim beside it and each unverified item named. Hand it once per run.
   When it is false, the run ends here with the Chinese report.
3. After habit's run, fetch `origin` and allocate a temporary worktree as **Temporary paths**
   above at the default branch's head, then run `<entry> mode` and `<entry> preconditions` once there. Report on the issue in
   English, where there is one, and to habit in Chinese, with whatever stays unread beside
   habit's owner-script report. When the `private` item fails, the issue records
   `rules_in_effect.issue_line` and habit hears its `habit_lines` verbatim. Its `command`, when
   there is one, is a second hand-over of the owner-script command, since the first run left a
   Gate or Merge rule out of effect.
