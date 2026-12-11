"""Version 7's slimmed wording for clauses the consolidated condition table pinned in older wording.

Versions 1 to 6 keep their rows untouched. From version 7, a pinned clause whose text is
slimmed is read in its new wording below, stating the full rule (actor, condition, quantifier,
and scope) rather than a partial fragment. Values may be a string or a tuple of strings when
one pre-v7 sentence splits into a default baseline plus a harness-table row. Every entry must
be applied at least once, so a stale mapping fails instead of silently weakening a row.
"""

from merge_summary_wording import HIGH_ANSWERS, REVIEW_KINDS
from policy_rows_v7_topics import NEW_HEAD_REVIEWS, REVIEWER_MINIMUM, SUMMARY_WRITERS, TOPIC_CLAUSES
from policy_text import Clause, Section

_BASELINE_DEFAULT = (
    "**Default** unless row overrides: one paste unverified; PR waiting unverified "
    "(stop and say what you wait for); no machine rules against `ghm`/Actions-secret writes (instructions only)."
)

SLIMMED = {
    **TOPIC_CLAUSES,
    # AGENTS.md
    "Highest tier in the change wins.": "Highest tier in change wins.",
    "**Sensitive paths**: `.github/governance/record.yml`; defaults medium, confirmed medium/high. "
    "Changes, deletions and either rename side take at least the path's floor.":
        "**Sensitive paths**: `.github/governance/record.yml` (defaults medium, confirmed medium/high); "
        "changes, deletions, either rename side take ≥ path floor.",
    "- For rerun-only findings, see `review.md`, Rerun-only passes.":
        "rerun-only findings (`review.md`, Rerun-only passes);",
    "Only habit writes Actions secrets, in the browser, from a session's settings link and exact name. "
    "No session writes them by command.":
        "**Actions secrets**: only habit writes in browser from session's settings link and exact name; "
        "no session writes by command",
    "Under-declaration is Important: name the warranted tier and why.":
        "Under-declaration is Important: name warranted tier and why.",
    "Review only changes since the last reviewed head and open findings.":
        "Review only changes since last reviewed head and open findings;",
    "Separate context. No pushes or PR, ticket or label edits.":
        "Separate context; no pushes or PR, ticket, or label edits.",
    "Waiting on a PR is unverified: stop and say what you wait for.": _BASELINE_DEFAULT,
    "The generator never runs there. Waiting is unverified: stop and say what you wait for.": (
        _BASELINE_DEFAULT,
        '| deepseekharness | Desktop 1st message or `dsh --profile headless "<start instruction>"`; '
        "`/name`; habit picks sandbox | No generator. |",
    ),
    "use the installed `wait-on-pr` skill when available; if unavailable, poll within that limit or stop "
    "and say what the session is waiting for.":
        "Poll ≤5 min; Codex Desktop Local Builder/Reviewer uses installed `wait-on-pr` if available, "
        "else polls ≤5 min or stops and says what it waits for.",
    "any review or authorization exception broader than its narrowest statement":
        "review/authorization exception broader than narrowest statement",
    "**Important** blocks the merge while open:": "**Important** blocks merge while open:",
    "**Pre-existing** never blocks: anything not introduced by the change, at any severity.":
        "**Pre-existing** never blocks: anything not introduced by change, at any severity.",
    "No agent merges, enables auto-merge, force-pushes, rewrites pushed history, or changes rulesets, "
    "repository or Actions settings, or Actions secrets.":
        "No agent merges, enables auto-merge, force-pushes, rewrites pushed history, or edits rulesets, "
        "repo/Actions settings, or Actions secrets.",
    "Never call habit's alias `ghm`, even from handoffs":
        "Never call habit's alias `ghm`, even from handoffs",
    "**Agent to agent**: on GitHub, in English; keep later sessions' needed context there.":
        "**Agent to agent**: GitHub, English; keep later sessions' needed context there.",
    "**Agent to habit**: in the terminal, in plain Chinese":
        "**Agent to habit**: terminal, plain Chinese",
    "**habit's decisions**: record needed terminal decisions on GitHub.":
        "**Decisions & summaries**: record terminal decisions on GitHub;",
    "**Summaries**: keep an English Merge summary or high-risk report on the PR.":
        "**Decisions & summaries**: record terminal decisions on GitHub; keep English Merge summary or high-risk report on PR.",
    "**Trusted authors**: habit and the agent account; others' PRs are outside PRs":
        "**Trusted authors**: habit and agent account; others' PRs are outside PRs",
    "On GitHub use the agent account, the machine's own `gh` login.":
        "GitHub uses agent account (`gh` default login).",
    "Never read, print, commit or post a credential. Name only its type and location, even to habit or "
    "in a miss record.":
        "**Never read, print, commit, or post a credential**: name only type and location (to habit and in "
        "miss records).",
    "**An exposed credential**, merged or not, private or public: tell habit its type and location at once.":
        "**Exposed credential** (merged or not, private/public): tell habit type and location at once;",
    "Remove the value where possible by a new commit, deleting own comment or editing a body; never rewrite "
    "history.":
        "remove where possible via new commit, deleted own comment, or body edit (never rewrite history);",
    "habit rotates it, whoever's it is.": "habit rotates whoever's it is.",
    "Open a miss record (`issue-tracker.md`, Miss records) and give habit a start request for its `retro`.":
        "Open a miss record (`issue-tracker.md`, Miss records) and give habit a Planner start request for its `retro`.",
    "Pre-governance credentials follow this response without a miss record; removal is a ticket.":
        "Pre-governance credentials follow this response without a miss record; removal is a ticket.",
    "Start instructions name role, target and only session-called skills in `Skills:`":
        "Block names role, target, only session-called skills in `Skills:`",
    "For a manual invocation, line one is the bare skill name and any arguments. Put the complete role "
    "instruction on the next line.":
        "Manual invocation: line 1 = bare skill + args; line 2 = role instruction.",
    "Example for an approved whole-spec delivery: ```text implement-spec Role: Builder. Spec: #322. "
    "Skills: tdd, research, writing-for-agents. ```":
        "Approved whole-spec example: ```text implement-spec Role: Builder. Spec: #322. "
        "Skills: tdd, research, writing-for-agents. ```",
    "One-way doors (data migrations, destructive operations, releases, publishing)":
        "One-way doors (data migrations, destructive ops, releases, publishing);",

    # docs/agents/planner.md
    "**Actions secrets**: each one CI needs, by name, purpose and issuing service, never a value.":
        "**Actions secrets**: CI secrets by name, purpose, issuing service (never value);",
    "For the owner action follow `AGENTS.md`, Secrets, during ticket approval.":
        "owner action follows `AGENTS.md`, Secrets, at ticket approval.",
    "Use the issue.": "escalation messages follow `handoff.md`, Three kinds of message, on the issue.",
    "Only a Planner updates it, such as when a Builder or a Reviewer reports something the plan didn't foresee.":
        "only Planner updates plan (unforeseen split/order change, etc.).",
    "**The dispatch plan.** When habit approves, the Planner's final handoff (`handoff.md`) carries the "
    "dispatch plan: every approved ticket of the effort, whether a spec, a map, a parent issue or a "
    "release, in dispatch order, each with its difficulty line, start instruction and its condition":
        "**The dispatch plan.** On approval, Planner's final handoff (`handoff.md`) gives dispatch plan as "
        "a list (never table) in dispatch order for every approved ticket of the effort (spec, map, parent "
        "issue, or release): difficulty line, canonical start block (`AGENTS.md`, How to start; identical in "
        "terminal and GitHub; routine Builder may switch eligible harness without amending plan), and condition",
    "A spec approved for whole-spec delivery is one entry, with the spec's start instruction.":
        "Approved whole-spec = 1 entry with spec start block;",
    "habit dispatches from it without opening a Planner after each merge.":
        "Approved whole-spec = 1 entry with spec start block; habit dispatches without reopening Planner.",
    "The Planner also writes the plan in English, using the canonical form from `AGENTS.md`, How to start, "
    "as a comment on the effort's parent issue.":
        "Post English copy on effort's parent issue (`AGENTS.md`, How to start);",
    "A spec holds `to-spec`'s sections plus a Delivery section: the shape chosen above, and why.":
        "Spec = `to-spec` sections + `Delivery` (chosen shape and why).",
    "After `to-tickets`, dispatch only the tickets.": "After `to-tickets`, dispatch tickets only;",
    "Dispatch a spec approved for whole-spec delivery as one entry.":
        "dispatch approved whole-spec as 1 entry.",
    "It is a list, never a table.": "**The dispatch plan.** On approval, Planner's final handoff (`handoff.md`) gives dispatch plan as a list (never table)",
    "Use the same start block on GitHub and in the terminal":
        "canonical start block (`AGENTS.md`, How to start; identical in terminal and GitHub;",
    "A routine Builder may use a different eligible harness from the Planner without amending the dispatch.":
        "routine Builder may switch eligible harness without amending plan)",
    "using the canonical form from `AGENTS.md`, How to start, as a comment on the effort's parent issue.":
        "Post English copy on effort's parent issue (`AGENTS.md`, How to start);",
    "Use `AGENTS.md`, How to start, for the canonical whole-spec start instruction and the tickets' "
    "session-called skills.":
        "use `AGENTS.md`, How to start, for canonical start block and session-called skills.",
    "For spec closure, see [Closing a spec](issue-tracker.md#closing-a-spec)":
        "Closure: [Closing a spec](issue-tracker.md#closing-a-spec).",
    "See `AGENTS.md`, Risk tiers, for what counts as a one-way door, `review.md`, Minimum reviews, for high "
    "PR scope and rehearsal, and [After merge](after-merge.md) for approval before execution.":
        "a ticket with a one-way door always gets its own PR (`AGENTS.md`, Risk tiers; `review.md`, "
        "Minimum reviews; [After merge](after-merge.md)).",
    "Foreseen-high tickets join it only when every ticket is high for the same reason and none holds a "
    "one-way door.":
        "Foreseen-high tickets join only when every ticket is high for the same reason and none holds a one-way door;",
    "A ticket with a one-way door always gets its own PR.":
        "a ticket with a one-way door always gets its own PR",
    "When triage traces a bug to a merged PR, open a miss record for that PR (`issue-tracker.md`), linking "
    "the bug's own triaged issue.":
        "When triage traces bug to merged PR, open miss record (`issue-tracker.md`) linking bug's triaged issue,",
    "Tell habit at once, with a start request for a Planner session":
        "and give habit a Planner start request at once:",
    "For a bug linked to a merged PR, follow Misses below. For closing its miss record, see "
    "`issue-tracker.md`, Miss records.":
        "if linked to merged PR, follow `Misses`. Closing its miss record: `issue-tracker.md`, Miss records.",
    "**A bug** arrives as an issue, through `triage`, or as a direct request to a Builder":
        "| Bug | Issue (`triage`) or Builder direct request (`diagnosing-bugs`);",

    # docs/agents/builder.md
    "the head's full SHA": "head 40-char SHA;",
    "For the cause issue and merge condition, see `review.md`, Rerun-only passes.":
        "cause issues and merge conditions follow `review.md`, Rerun-only passes",
    "each required check's rerun-only pass on this head, with the failed run and the cause's open issue, "
    "or an explicit statement that there were none;":
        "each required check's rerun-only pass on head (failed run + open cause issue), or explicit statement of none;",
    "every session mark of every Builder session that pushed a commit to the PR, at every tier, kept on "
    "every head's update":
        "every pushing Builder's session mark across all tiers, kept on updates",
    "each distinct Verification command and its result from the Builder's full run on this head":
        "each distinct Verification command and result from full run on head;",
    "for a pure Upgrade, both facts in": "pure Upgrade: both facts in",
    "for a required check that passed after a repair on this head, the failed run, the repair and why it "
    "fixes that check's failure":
        "checks passing after repair on head: failed run, repair, why it fixes failure;",
    "each required check's rerun-only pass on this head, with the failed run and the cause's open issue, "
    "or an explicit statement that there were none":
        "each required check's rerun-only pass on head (failed run + open cause issue), or explicit statement of none;",
    "the self-verification subagent's finding count, and how each finding was handled":
        "self-verification finding count and dispositions;",
    "each bot slot's state on this head":
        "each bot slot's state on this head in [Merge summary’s words](merge-summary.md#on-the-pr),",
    "and each waiver's link": "plus waiver links;",
    "whether habit requested the optional Codex security review and what it posted":
        "whether habit requested optional Codex security review and what it posted;",
    "`pr`'s before-and-after evidence": "`pr` before-and-after evidence.",
    "For the owner action follow `AGENTS.md`, Secrets.":
        "owner action follows `AGENTS.md`, Secrets.",
    "Before relying on an Actions secret the ticket names, confirm it exists by name with `gh secret list`, "
    "which shows names only.":
        "Before relying on an Actions secret the ticket names, confirm it exists by name with "
        "`gh secret list` (names only);",
    "**An Actions secret** the ticket names is missing, or the work needs one the ticket doesn't name.":
        "**An Actions secret** named in ticket is missing, or work needs an unnamed one.",
    "**One PR**: apply [Closing a spec](issue-tracker.md#closing-a-spec) for scope and closure. "
    "Self-verification, the evidence comment and every review cover that one PR.":
        "**One PR**: apply [Closing a spec](issue-tracker.md#closing-a-spec) for scope and closure. "
        "Self-verification, evidence comment, reviews cover that PR;",
    "Each subagent runs only its ticket's focused tests.": "Subagents run focused tests only;",
    "On each committed integration head, run the union of all tickets' Verification commands, each distinct "
    "command once.":
        "run union of all tickets' Verification commands (each distinct command once) on each committed integration head.",
    "Their work merges onto one integration branch":
        "merging onto Builder's single integration branch",
    "and only that branch is pushed.": "merging onto Builder's single integration branch (only it is pushed).",
    "For a direct change request with no ticket, apply `AGENTS.md`, How to start.":
        "For a direct change request with no ticket, apply `AGENTS.md`, How to start",
    "The direct request carries no difficulty":
        "For a direct change request with no ticket, apply `AGENTS.md`, How to start (no difficulty: session is already running):",
    "Open an issue quoting habit's request and every clarifying question and answer verbatim":
        "open issue quoting habit's request and every clarifying question and answer verbatim,",
    "Work that needs more than one session, a spec or further decisions: hand habit a start request for a "
    "Planner instead, and stop. A fresh Builder builds what the Planner produces.":
        "Scope >1 session, spec, or further decisions: hand habit a Planner start request instead and stop. "
        "A fresh Builder builds what the Planner produces.",
    "Apply the completion-difficulty rule in [After merge](after-merge.md).":
        "applying completion-difficulty rule in [After merge](after-merge.md).",
    "Use the affected PR or ticket.":
        "escalation messages follow `handoff.md`, Three kinds of message, on the affected PR or ticket:",
    'For **"粘贴给 agent"**, use the start instruction in `reviewer.md`, Start.':
        '**"粘贴给 agent"**: exact start block from `reviewer.md`, Start.',
    "For the optional extra, follow [The Codex review bot](review-bots.md#the-codex-review-bot), and record "
    "the request and output under Evidence comment.":
        "offer optional extra ([The Codex review bot](review-bots.md#the-codex-review-bot)) and record "
        "request/output in evidence comment.",
    "Use the writer selected in `review.md`, Merge summary.":
        "Use writer in `review.md`, Merge summary.",
    "On a new head follow `review.md`, Rounds, and `AGENTS.md`, From round 2.":
        "New head follows `review.md`, Rounds, and `AGENTS.md`, From round 2.",
    "After it passes, start a subagent under `review.md`, Subagents with no conversation context.":
        "Once green, run a subagent under `review.md`, Subagents with no conversation context:",
    "run `code-review` on the committed diff against its merge-base":
        "run `code-review` on committed diff vs default-branch merge-base",
    "subagents build the tickets, each in its own worktree":
        "Subagents build tickets in separate worktrees",
    "At high state the vendor constraint from `review.md`, Minimum reviews.":
        "at high state vendor constraint (`review.md`, Minimum reviews)",
    "fill the bot slot under [Review bots](review-bots.md) on every head that needs one":
        "from medium, fill bot slot under [Review bots](review-bots.md) on every head needing one;",
    "Any bot request needed on this head under [Review bots](review-bots.md).":
        "list needed bot requests ([Review bots](review-bots.md))",
    "On completion, post one English results comment answering each acceptance criterion":
        "On completion: post 1 English results comment answering each acceptance criterion,",
    "Then close the ticket as completed": "close ticket as completed;",
    "Build it as your ticket.": "build as your ticket.",
    "If it cannot complete, follow Escalations.": "(escalate if unable to complete).",
    "A PR by anyone but the repository owner or the agent account fails the governance gate.":
        "PRs from anyone except repo owner or agent account fail gate.",
    "with its author credited as co-author, at medium or higher":
        "crediting author as co-author at medium+;",
    "once your PR is open, close the original with a link to it.":
        "once open, close original linking yours.",
    "Use the canonical whole-spec start instruction in `AGENTS.md`, How to start.":
        "use canonical whole-spec start block (`AGENTS.md`, How to start).",
    "Then close the ticket as completed and follow [Closing a spec](issue-tracker.md#closing-a-spec) for its parent.":
        "close ticket as completed; follow [Closing a spec](issue-tracker.md#closing-a-spec);",

    # docs/agents/reviewer.md
    "Use the PR.": "Escalation messages follow `handoff.md`, Three kinds of message, on the PR:",
    "If any required Builder mark is missing or a vendor matches, stop before reviewing and escalate":
        "if any required Builder mark is missing or vendor matches, stop before reviewing and escalate",
    "once the PR is open and its self-verification findings are dealt with":
        "after PR opens and self-verification findings are handled.",
    "Follow [Outputs](#outputs) for when to post each one.":
        "Follow [Outputs](#outputs) for when to post each.",
    "For an exhausted bot slot at high, follow `review-bots.md`, No bot left at high.":
        "Exhausted bot slot at high: `review-bots.md`, No bot left at high.",
    "At high, wait for its review on the head or habit's waiver":
        "High: wait for completed bot review on head or habit's waiver",
    "Use `review.md`, Security review, to decide whether the security review applies and run it when required.":
        "Decide security review under `review.md`, Security review, run if required,",
    "Apply `AGENTS.md`, The tier challenge, and follow `review.md`, The tier, for the effective tier.":
        "**Classify the tier** independently (`AGENTS.md`, The tier challenge; `review.md`, The tier).",
    "If the tier rises to high, post the tier finding, then repeat step 1":
        "If raised to high, post tier finding and repeat step 1",
    "For independence and write limits, follow `AGENTS.md`, Hard limits and Voices.":
        "Post only Reviewer's own findings (`AGENTS.md`, Hard limits and Voices).",
    "Leave the Builder's conversation unread and base the review on what GitHub holds.":
        "leave Builder's conversation unread and review from GitHub.",
    "**One Comment review**": "**Comment review**:",
    "**A `Reviewer` commit status**": "**`Reviewer` commit status**:",
    "before publishing the Merge summary (the high-risk report at high).":
        "before posting Merge summary (high-risk report at high),",
    "A Reviewer that cannot make these writes, under a read-only instruction or a denied permission, stops "
    "and tells habit instead of posting a summary alone.":
        "If unable to write (read-only instruction or denied permission), stop and tell habit rather than posting summary alone;",
    "For permission problems, follow Start and the escalation message above.":
        "Permission problems: follow Start and escalation message above.",
    "If a denied permission blocks other Reviewer work, stop the affected work and follow Escalations.":
        "if denied permission blocks other Reviewer work, stop affected work and follow Escalations.",
    "At high apply the vendor constraint from `review.md`, Minimum reviews.":
        "High: apply vendor constraint (`review.md`, Minimum reviews);",
    "At medium, record your own mark without comparing vendors or requiring Builder marks.":
        "Medium: state own mark without comparing vendors or requiring Builder marks.",
    "If any required Builder mark is missing or a vendor matches, stop before reviewing":
        "if any required Builder mark is missing or vendor matches, stop before reviewing",
    "if no different vendor is available, see `review.md`, Waivers.":
        "if none available, see `review.md`, Waivers).",
    "`failure` while an Important finding is open, `success` otherwise.":
        "`failure` while Important finding open, `success` otherwise).",

    # docs/agents/after-merge.md
    "When the dispatch plan gave a difficulty and the actual difficulty differed, say so in one sentence.":
        "State in 1 sentence if actual difficulty differed from dispatch plan;",
    "Otherwise omit the difficulty.":
        "State in 1 sentence if actual difficulty differed from dispatch plan; omit difficulty otherwise.",
    "When the dispatch plan gave a difficulty and the actual difficulty differed, say so in one sentence. "
    "Otherwise omit the difficulty.":
        "State in 1 sentence if actual difficulty differed from dispatch plan; omit difficulty otherwise.",
    "At high, when its permitted in-session wait returns, the original Builder must read the intended "
    "repository and PR number on GitHub.":
        "**High in-session return**: original Builder rereads intended repo and PR on GitHub, then acts by state:",
    "If that wait is unsupported or interrupted, or the GitHub read is inconclusive, say what evidence is "
    "pending, keep your worktree and stop. To resume, habit may say “继续” (continue) in the original "
    "Builder chat. On return, repeat the same GitHub checks, including the open-PR branch.":
        "Wait unsupported / interrupted / inconclusive | State pending evidence, keep worktree, stop. habit may say `“继续”` "
        "in original Builder chat to resume (repeat same GitHub checks, open-PR check included).",
    "At medium, a Builder that cannot wait leaves its worktree, and nobody nudges it.":
        "At medium, a Builder unable to wait leaves worktree; nobody nudges it.",
    "For a PR closed without merge, an unrelated event or a mismatched identity, report the discrepancy and stop.":
        "Closed without merge / unrelated / mismatch | Report discrepancy and stop.",
    "If GitHub shows a merge, confirm that habit merged it into the intended default branch, the full PR head "
    "SHA at merge matches the reviewed head pinned for habit, and GitHub identifies the resulting squash commit. "
    "Only then begin verification":
        "Merged | Confirm habit merged into intended default branch, the full PR head SHA at merge matches pinned "
        "reviewed head, GitHub names squash commit; only then begin verification",
    "At high, hand over the owner script when called for or request a one-way-door step only after required "
    "smoke passes or the squash check confirms “not applicable”. Ask habit for the go-ahead one step at a "
    "time, saying what it does and whether it can be undone. When no product smoke ran, say so in the request.":
        "**High handover**: hand over owner script when called for, or ask habit for the go-ahead for each "
        "one-way-door step, one at a time, saying what it does and whether it can be undone, only after required "
        "smoke passes or squash check confirms `\"not applicable\"` (if no product smoke ran, say so in the request).",

    # docs/agents/review-bots.md
    "No bot left at high.** Escalate to habit, who waits or waives the slot ([Waivers](review.md#waivers)). "
    "The Reviewer's review proceeds either way.":
        "No bot left at high.** Escalate to habit, who waits or waives the slot ([Waivers](review.md#waivers)); "
        "Reviewer's review proceeds either way.",
    "No bot left at medium.** After reading the bot policy, check whether every enabled bot is unavailable or "
    "the list started empty. A Reviewer session substitutes only when one of these conditions holds.":
        "No bot left at medium.** Check bot policy first: a Reviewer substitutes (same vendor allowed) only if every "
        "enabled bot is unavailable or list started empty.",
    "offered in the Builder's Reviewer handoff only on a PR that is high for authentication, privacy or secret handling.":
        "optional extra offered in Reviewer handoff only on PRs high for auth, privacy, or secret handling",
    "habit may leave the request with no waiver.": "(habit may omit without waiver).",
    "no posted finding is not a completed clean review.": "so zero comments != completed clean review.",
    "Only habit posts a manual request.": "Only habit posts manual requests;",
    "When a request is needed, including after a repair push, the Builder hands habit the request from the "
    "provider's subsection below.":
        "when needed (after repair pushes included), Builder hands habit the provider step below.",
    "Only a request comment writes a bot's trigger": "only request comments write a bot trigger;",
    '`ghm pr comment <n> --body "@codex review"`, which habit runs.':
        '`ghm pr comment <n> --body "@codex review"` (habit runs;',
    "When Codex takes the slot, first look for a completed review on the head under "
    "[The Codex review bot](#the-codex-review-bot). An automatic completion fills the slot without a manual request.":
        "when Codex takes the slot, check first for a completed review on the head ([The Codex review bot](#the-codex-review-bot)); "
        "an automatic completion fills the slot without a manual request.",
    "its comment's `codex-review-state:v1` marker, whose `code_review.commit_sha` is the head and whose "
    "`code_review.status` is `completed`.":
        'comment\'s `codex-review-state:v1` marker has `code_review.commit_sha == <head>` and '
        '`code_review.status == "completed"`.',
    "A completed review with findings is completed.": "a review with findings counts as completed),",
    "When it is unavailable, the next enabled bot takes the slot":
        "When unavailable (no completed review on the head within its wait after one more request, error, "
        "or no quota; a review with findings counts as completed), try the next enabled bot (**fallback**).",
    "no completed review on the head within the bot's wait after one more request":
        "no completed review on the head within its wait after one more request,",
}

# Section-specific overrides where the identical pre-slim text slimmed differently by section.
SLIMMED_BY_SECTION = {
    (Section("docs/agents/planner.md", "## The docs PR"),
     "Tier the Planner's docs PR under `AGENTS.md`, Risk tiers, using this repository's actual sensitive paths."):
        "`GLOSSARY.md` & ADRs change only in Planner's docs PR, tiered per `AGENTS.md`, Risk tiers, using repo sensitive paths.",
    (Section("docs/agents/builder.md", "## Escalations"),
     "For the escalation message, follow `handoff.md`, Three kinds of message."):
        "escalation messages follow `handoff.md`, Three kinds of message, on the affected PR or ticket:",
    (Section("docs/agents/planner.md", "## Escalations"),
     "For the escalation message, follow `handoff.md`, Three kinds of message."):
        "escalation messages follow `handoff.md`, Three kinds of message, on the issue.",
    (Section("docs/agents/reviewer.md", "## Escalations"),
     "For the escalation message, follow `handoff.md`, Three kinds of message."):
        "Escalation messages follow `handoff.md`, Three kinds of message, on the PR:",
    (Section("docs/agents/reviewer.md", "## Steps"),
     "For PR waiting and the fallback, follow `AGENTS.md`, How to start."):
        "PR waiting/fallback follows `AGENTS.md`, How to start",
    (Section("docs/agents/builder.md", "## Syncing and waiting"),
     "For PR waiting and the fallback, follow `AGENTS.md`, How to start."):
        "PR waiting/fallback follow `AGENTS.md`, How to start",
    (Section("docs/agents/reviewer.md", "## Steps"),
     "For the set of tickets this PR covers, follow [Closing a spec](issue-tracker.md#closing-a-spec)."):
        "Ticket scope follows [Closing a spec](issue-tracker.md#closing-a-spec).",
}


# Version 9 rewords the v7 texts below for the optional-bot ladder. Keys are the v7
# effective texts (after the slimming above); values state the v9 rule in the same homes.
HIGH_ANSWERS_V9 = (
    "2. At high, match every open Important finding on the reviewed head to the Builder's actual GitHub "
    "answer. A status, resolved thread or report mention cannot answer one. Hold the report and pinned "
    "command for any missing Important answer. [Wait for the Builder](reviewer.md#waiting-for-the-builder), "
    "then reread the PR and recheck answers. If the head changed, follow [Rounds](review.md#rounds). "
    "Nits are advisory: they never hold the report or pinned command, and a reasoned same-head answer can "
    "settle one without a push. When all Important answers and other merge requirements pass, publish and "
    "link each disposition to the Builder's answer."
)
REVIEW_KINDS_V9 = (
    "List every [required review](review.md#minimum-reviews) and each extra review that ran, in order: "
    "`self-verification`, `bot-1`, `reviewer`, `security`. Include the provider for each declared bot. See "
    "[`parse_reviews`](../../.github/governance/merge_watch.py) for incomplete lines."
)
SUMMARY_WRITERS_V9 = (
    "After the last clear review, Builder writes at low. At medium and high, Reviewer writes it unless "
    "habit waived that Reviewer, in which case Builder writes it. Before writing, read "
    "[Merge summary](merge-summary.md)."
)
NEW_HEAD_REVIEWS_V9 = (
    "On every new head, including a sync, Builder runs self-verification before pushing the committed head "
    "(`builder.md`, step 6), handles findings and updates evidence after pushing. Get the required Reviewer "
    "pass at medium and high; an optional bot review, when habit requests one under "
    "[Review bots](review-bots.md), binds like any review on the head."
)
REVIEWER_MINIMUM_V9 = (
    "| Reviewer | — | Required; same vendor as Builder allowed. | Required. Use a vendor different from "
    "every pushing Builder's, per Session marks. |"
)
PR_WAITING_V9 = (
    "**PR waiting**: Builder/Reviewer in Claude Code, Codex Desktop Local, Antigravity app, "
    "deepseekharness Desktop and OpenCode arm `wait-on-pr` (50-min wall-clock deadline) "
    "after round's last write."
)
PR_WAITING_FALLBACK_V9 = (
    "Other harness/missing skill/failed startup: stop, say what "
    "you wait for; Codex may first poll ≤5 min."
)
V9_OVERRIDES = {
    HIGH_ANSWERS: HIGH_ANSWERS_V9,
    REVIEW_KINDS: REVIEW_KINDS_V9,
    SUMMARY_WRITERS: SUMMARY_WRITERS_V9,
    NEW_HEAD_REVIEWS: NEW_HEAD_REVIEWS_V9,
    REVIEWER_MINIMUM: REVIEWER_MINIMUM_V9,
    "Assign one state per review per head: clear (completed with no open Important finding), flagged "
    "(an Important finding is open), waived or unavailable. A slot may use a fallback or have no enabled "
    "provider. Never count an older head.":
        "Assign one state per review per head: clear (completed with no open Important finding), flagged "
        "(an Important finding is open), waived or unavailable. Never count an older head.",
    "each bot slot's state on this head in [Merge summary’s words](merge-summary.md#on-the-pr),":
        "each optional bot review that ran on this head, in [Merge summary’s words](merge-summary.md#on-the-pr),",
    "| Nit | Optional at low and medium. At high answer each. |":
        "| Nit | Optional at every tier. Nits never block merge or hold the Merge summary. |",
    "| Reject a bot's Important at low or medium | Builder first raises the PR to high. |":
        ("| Reject an optional bot's Important at low | Builder first raises the PR to medium, "
         "bringing in an independent Reviewer. |",
         "| Reject an optional bot's Important at medium or high | The tier's Reviewer adjudicates "
         "the rejection; no tier raise is needed. |"),
    "from medium, fill bot slot under [Review bots](review-bots.md) on every head needing one;":
        "from medium, hand over to the required Reviewer (step 9); an optional bot runs only when "
        "habit requests it ([Review bots](review-bots.md)).",
    "list needed bot requests ([Review bots](review-bots.md))":
        "list any optional bot requests habit chooses to make ([Review bots](review-bots.md))",
    "when Codex takes the slot, check first for a completed review on the head "
    "([The Codex review bot](#the-codex-review-bot)); an automatic completion fills the slot without a manual request.":
        "check first for a completed review on the head ([The Codex review bot](#the-codex-review-bot)); "
        "an automatic completion counts without a manual request.",
    "When unavailable (no completed review on the head within its wait after one more request, error, "
    "or no quota; a review with findings counts as completed), try the next enabled bot (**fallback**).":
        "When it is unavailable (no completed review on the head within its wait after one more request, "
        "error, or no quota; a review with findings counts as completed), try the next enabled bot.",
    # Version 9 unifies PR waiting in one AGENTS.md rule and closes the Builder–Reviewer
    # auto-wake loop; the Evidence comment's first line is the Reviewer's wake marker.
    _BASELINE_DEFAULT: (
        "**Default** unless row overrides: 1-paste unverified; no machine rules against "
        "`ghm`/Actions-secret writes (instruction only).",
        PR_WAITING_V9,
    ),
    '| deepseekharness | Desktop 1st message or `dsh --profile headless "<start instruction>"`; '
    "`/name`; habit picks sandbox | No generator. |":
        '| deepseekharness | Desktop 1st message or `dsh --profile headless "<start instruction>"`; '
        "`/name`; habit picks sandbox | `/name` 1 paste supported (contract + habit); "
        "depth-2 nesting cap observed. No generator. |",
    "Poll ≤5 min; Codex Desktop Local Builder/Reviewer uses installed `wait-on-pr` if available, "
    "else polls ≤5 min or stops and says what it waits for.": PR_WAITING_FALLBACK_V9,
    "PR waiting/fallback follows `AGENTS.md`, How to start":
        "Keep it while an Important finding is open ([Waiting for the Builder](#waiting-for-the-builder)).",
    "PR waiting/fallback follow `AGENTS.md`, How to start":
        "then arm `wait-on-pr` `role --direction review` (`AGENTS.md`, How to start)",
    "head 40-char SHA;":
        "One Builder PR comment, first line `Head: <40-char SHA>`, updated on every pushed head and every "
        "answered round, naming the round:",
    "**High in-session return**: original Builder rereads intended repo and PR on GitHub, then acts by state:":
        "**In-session return** (medium and high): original Builder rereads intended repo and PR on GitHub, "
        "then acts by state:",
    "Wait unsupported / interrupted / inconclusive | State pending evidence, keep worktree, stop. habit may say "
    "`“继续”` in original Builder chat to resume (repeat same GitHub checks, open-PR check included).":
        "Wait unsupported / deadline / interrupted / inconclusive | State pending evidence, keep worktree, stop. "
        "habit may say `“继续”` in original Builder chat to resume (repeat same GitHub checks, open-PR check included).",
    "At medium, a Builder unable to wait leaves worktree; nobody nudges it.":
        "A Builder unable to wait keeps its worktree and stops; nobody nudges it.",
}

# Version 10 drops mandatory session-called `Skills:` lists and the
# `implement-spec` invocation. Keys are the v9-effective texts; values state the
# v10 rule in the same homes.
V10_OVERRIDES = {
    "Block names role, target, only session-called skills in `Skills:`":
        "Block names role and target only (same in role files, dispatch plans, terminal requests); "
        "Builder chooses session-called skills within scope.",
    "Approved whole-spec example: ```text implement-spec Role: Builder. Spec: #322. "
    "Skills: tdd, research, writing-for-agents. ```":
        "Approved whole-spec example: ```text Role: Builder. Spec: #322. ```",
    "```text Role: Builder. Ticket: #<n>. Skills: tdd. ```":
        "```text Role: Builder. Ticket: #<n>. ```",
    "use `AGENTS.md`, How to start, for canonical start block and session-called skills.":
        "use `AGENTS.md`, How to start, for canonical start block.",
    "use canonical whole-spec start block (`AGENTS.md`, How to start).":
        "use canonical whole-spec start block (`AGENTS.md`, How to start): `Role: Builder. Spec: #<n>.`",
    "```text Role: Reviewer. PR: #<n>. Skills: code-review. Post on the PR: the Comment review, "
    "the Reviewer status and, when clear, the Merge summary. ```":
        "```text Role: Reviewer. PR: #<n>. Post on the PR: the Comment review, "
        "the Reviewer status and, when clear, the Merge summary. ```",
    # Version 10 tiers self-verification and deduplicates pre-push CI-covered suites:
    # keys are the v9-effective texts, values state the v10 rule in the same homes.
    "run union of all tickets' Verification commands (each distinct command once) on each committed "
    "integration head.":
        "main Builder follows `builder.md`, step 6 per integration head (union of tickets' Verification, deduplicated).",
    "each distinct Verification command and result from full run on head;":
        "each distinct Verification command and result on head (full local, or focused/uncovered "
        "local plus green covering CI links when deduplication applies);",
    "self-verification finding count and dispositions;":
        "self-verification mode (`autonomous` or `subagent`), finding count and dispositions, "
        "and each acceptance criterion's result;",
    "owner action follows `AGENTS.md`, Secrets.": "owner action: `AGENTS.md`, Secrets.",
    "Before relying on an Actions secret the ticket names, confirm it exists by name with "
    "`gh secret list` (names only);":
        "Before relying on a ticket-named secret, confirm by name with `gh secret list` (names only);",
    "For the summary writer, see [Merge summary](#merge-summary).":
        "Writer: [Merge summary](#merge-summary).",
    "New head follows `review.md`, Rounds, and `AGENTS.md`, From round 2.":
        "New head: `review.md`, Rounds; `AGENTS.md`, From round 2.",
    "Explicitly start separate subagents for self-verification and security review with no "
    "starting-session history. Supply role, PR or diff, ticket, files to read and expected output in the task.":
        "Start separate no-history subagents for security review and for self-verification only where "
        "`builder.md`, step 6 requires one (voluntary use allowed). Supply role, PR or diff, ticket, "
        "files to read and expected output.",
    "Once green, run a subagent under `review.md`, Subagents with no conversation context:":
        "fresh no-history subagent under `review.md`, Subagents with no conversation context (`code-review`)",
    "run `code-review` on committed diff vs default-branch merge-base":
        "self-review the diff vs merge-base against ticket/spec",
    "For merge authority, follow [Hard limits](../../AGENTS.md#hard-limits) and "
    "[The merge handoff](merge-summary.md#the-merge-handoff) for habit's command.":
        "For merge authority, follow [Hard limits](../../AGENTS.md#hard-limits) and "
        "[The merge handoff](merge-summary.md#the-merge-handoff).",
    "No agent issues, edits or widens a waiver.": "no agent issues, edits or widens one.",
    "If selected, first read [Merge summary](merge-summary.md).":
        "If selected, read [Merge summary](merge-summary.md) first.",
    "decision under `merge-summary.md`, On the PR.": "record under `merge-summary.md`, On the PR.",
    "list any optional bot requests habit chooses to make ([Review bots](review-bots.md))":
        "list optional bot requests habit chooses ([Review bots](review-bots.md))",
    "(escalate if unable to complete).": "(escalate if unable).",
    "applying completion-difficulty rule in [After merge](after-merge.md).":
        "per the completion-difficulty rule in [After merge](after-merge.md).",
    "| Raise | Self-verification subagent, bot tier challenge or Reviewer may raise. Builder updates "
    "the line. Reviews at the lower tier do not count. |":
        "| Raise | Self-verification, bot tier challenge or Reviewer may raise. Builder updates "
        "the line. Reviews at the lower tier do not count. |",
    "At high give plain before-and-after evidence.": "At high: plain before-and-after evidence;",
    "Rehearse each one-way door on a copy, attach the result and perform its recovery once.":
        "rehearse each one-way door on a copy (attach result, perform recovery once).",
}

HANDOFF_FILE = Section("docs/agents/handoff.md")
HANDOFF_EXAMPLES = Section(HANDOFF_FILE.path, "## Examples")
FINAL_HANDOFF = Section(HANDOFF_FILE.path, "## A final handoff")
WHOLE_SPEC = Section("docs/agents/builder.md", "## Whole-spec delivery")


def slimmed_clauses(clause, version, used, *, red=False):
    if version < 7:
        return (clause,)
    by_section = (clause.section, clause.text)
    if clause.section == HANDOFF_EXAMPLES:
        # Its rules moved to the final handoff. Forbid duplicate instructions throughout the file.
        clause = clause._replace(section=HANDOFF_FILE if red else FINAL_HANDOFF)
    if red:
        if (version >= 10 and clause.section == WHOLE_SPEC
                and clause.text == r"Role: Builder\. Spec|habit invokes: implement-spec"):
            # Version 10's whole-spec section shows the plain start block; it still
            # forbids every `implement-spec` requirement.
            return (Clause(clause.section, r"implement-spec"),)
        return (clause,)
    if version >= 8 and "ghm pr merge <n> --admin" in clause.text:
        return (Clause(clause.section, clause.text.replace("ghm pr merge <n> --admin",
                                                          "ghm pr merge <n> --repo Habit130/tally --admin")),)
    if by_section in SLIMMED_BY_SECTION:
        used.add(by_section)
        mapped = SLIMMED_BY_SECTION[by_section]
    elif clause.text in SLIMMED:
        used.add(clause.text)
        mapped = SLIMMED[clause.text]
    else:
        mapped = clause.text
    if version >= 8 and mapped == "PRs from anyone except repo owner or agent account fail gate.":
        return (Clause(Section(".github/governance/gate.py"),
                       "1. Author: the repository owner or the record's agent account."),)
    texts = mapped if isinstance(mapped, tuple) else (mapped,)
    if version >= 9:
        overridden = []
        for text in texts:
            replacement = V9_OVERRIDES.get(text)
            if replacement is None:
                overridden.append(text)
            else:
                overridden.extend(replacement if isinstance(replacement, tuple) else (replacement,))
        texts = tuple(overridden)
    if version >= 10:
        texts = tuple(V10_OVERRIDES.get(text, text) for text in texts)
    return tuple(Clause(clause.section, text) for text in texts)


# Row 30's exhausted-bot clauses retire with the rule at version 9 (see policy_rows_v9).
V9_RETIRED_SLIMMED = {
    "For an exhausted bot slot at high, follow `review-bots.md`, No bot left at high.",
    "At high, wait for its review on the head or habit's waiver",
    "No bot left at high.** Escalate to habit, who waits or waives the slot ([Waivers](review.md#waivers)). "
    "The Reviewer's review proceeds either way.",
    "No bot left at medium.** After reading the bot policy, check whether every enabled bot is unavailable "
    "or the list started empty. A Reviewer session substitutes only when one of these conditions holds.",
}


def unused_failures(version, used):
    if version < 7:
        return []
    retired = V9_RETIRED_SLIMMED if version >= 9 else set()
    failures = ["slimmed clause never applied: %r" % text
                for text in SLIMMED if text not in used and text not in retired]
    failures.extend("slimmed section clause never applied: %r" % (key,)
                    for key in SLIMMED_BY_SECTION if key not in used)
    return failures
