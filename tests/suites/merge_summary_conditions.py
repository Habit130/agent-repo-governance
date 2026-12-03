"""The pre-move conditions of #389, grouped by their four original sections.

These witnesses use the tally render. The v7 condition table changes their home
and qualifies cross-file pointers. The original statements must leave review.md.
"""


CONDITIONS = {
    "Checks first": (
        ("Same-head history and open cause issues",
         "On the head the summary names, perform the history and issue checks in Rerun-only passes and "
         "link each cause's open issue in the summary."),
        ("Affected PR receipt",
         "For an affected PR, obtain the receipt under [The merge handoff](#the-merge-handoff) for the "
         "summary. Then check:"),
        ("Required and additional reviews; medium substitution and head-bound waivers",
         "1. Check that each required review and every additional review the summary lists is clear on "
         "this head, substituted at medium (Review bots), or waived by habit for this head (Waivers)."),
        ("Bot completion and enabled order",
         "For a bot declared complete, verify the named provider's completion and position in the "
         "enabled list."),
        ("Successful Reviewer status",
         "For a clear Reviewer, verify the agent account's successful `Reviewer` status."),
        ("Waiver eligibility, item and exact head",
         "A waiver supports only a waived declaration. Before using it, confirm that the review was "
         "required and eligible for a waiver on this PR and that habit's exact-head comment names the "
         "item."),
        ("Match every high finding and Nit to the actual answer",
         "2. At high, match each finding on the reviewed head, including Nits, to the Builder's answer "
         "on GitHub. Read the answer itself."),
        ("Status, resolved thread and report cannot stand in for an answer",
         "A successful `Reviewer` status, a resolved thread or a mention in the report cannot supply it."),
        ("Reason to keep a Nit on the same head",
         "On the same head, a reasoned answer to keep the current behavior can settle a Nit without a "
         "repair push."),
        ("Missing answer holds report and command",
         "If any answer is missing, hold both the high-risk report and the pinned merge command."),
        ("Harness-bounded wait and reread",
         "Wait as the harness permits, then reread the PR and check the answers again ([harness "
         "limits](../../AGENTS.md#how-to-start))."),
        ("New head restarts round",
         "If the head changed, follow Rounds."),
        ("Publish and link answers when eligible",
         "Once all answers are present and the other merge requirements pass, publish the report and "
         "link each disposition to the Builder's answer."),
        ("Protection command, account, directory and both visibilities",
         "3. For public and private repositories, run `python3 .github/governance/branch_rules.py` from "
         "the repository root as the agent account."),
        ("Default branch, active IDs and effective rule types",
         "Cite the current default branch, the active Gate and Merge IDs and the effective rule types "
         "belonging to each."),
        ("Gate protections and Actions publisher",
         "Gate must supply deletion, non-fast-forward, pull request and required status checks, "
         "including `governance-gate` from GitHub Actions (integration ID 15368)."),
        ("Merge update restriction",
         "Merge must supply the update restriction."),
        ("Bypass capability and visible actor lists",
         "The command verifies `current_user_can_bypass` is `\"never\"` for both rulesets and checks "
         "`bypass_actors` against the target wherever GitHub returns the list."),
        ("Confirmed default-branch checks",
         "It verifies the required checks confirmed in the default branch's governance record."),
        ("Product check publisher and owner rerun",
         "Confirmed product checks are required by name, from any publisher, and an owner-script rerun "
         "replaces a publisher binding added by hand."),
        ("Chinese report of missing, mismatched or unreadable facts",
         "4. Report each missing, mismatched or unreadable fact to habit in Chinese."),
        ("Disabled ruleset",
         "For a disabled ruleset, have habit re-enable it."),
        ("Name occupied by tag, push or repository ruleset",
         "If its name is taken by a tag, push or repository ruleset, have habit rename that ruleset."),
        ("Scope excludes default branch",
         "If its reported scope excludes the default branch, have habit correct the scope or rename the "
         "ruleset before rerunning the owner script."),
        ("Absent ruleset, missing rule or confirmed check, wrong gate publisher",
         "For an absent ruleset, missing rule, missing confirmed check or wrong gate publisher, have "
         "habit rerun the owner script."),
        ("Bypass mismatch",
         "For a bypass mismatch, confirm the command runs as the agent account and have habit rerun the "
         "owner script."),
        ("Hidden actor membership and owner-only verification",
         "GitHub hides full `bypass_actors` membership from non-admins. The owner script verifies that "
         "membership along with Actions PR approval, secret scanning, push protection and the Actions "
         "event policy."),
        ("Unreadable response",
         "For an unreadable response, check agent access and retry."),
        ("Private rules refused for lack of Pro",
         "When GitHub specifically refuses private rules for lack of Pro, renew student verification or "
         "make the repository public."),
        ("Initialize bootstrap",
         "On Initialize, state that the owner script follows merge and the gate check applies from the "
         "next PR."),
        ("Pinned command after remaining requirements pass",
         "Hand over the pinned merge command when the remaining merge requirements pass."),
    ),
    "On the PR": (
        ("One English comment on final head",
         "Post one English comment on the final head."),
        ("New head gets a new comment",
         "Post a new comment when the head changes."),
        ("Low and medium two-line header",
         "Use the first two header lines at low and medium."),
        ("High consecutive three-line header and exact fixed format",
         "At high, write all three on consecutive lines. ```text ## Merge summary: <tier> at <full head "
         "sha> Required reviews: <kind>=<state>, <kind>=<state> Security review applies: <yes|no> ```"),
        ("Tier names and full lowercase SHA",
         "- Write `low`, `medium` or `high` and all 40 lowercase hex digits of the PR head."),
        ("Upgrade uses base policy",
         "Write an Upgrade's summary under the policy on its base."),
        ("v4-to-v5 seven-digit title",
         "A v4-to-v5 Upgrade uses the published v4 title with seven digits."),
        ("First v5 PR uses full head",
         "The first PR governed by v5 uses the full head."),
        ("High security applicability",
         "- At high, use `review.md`, Security review, to decide whether the security review applies."),
        ("Exact security decision line",
         "On the third line write `Security review applies: yes` if it does and `Security review "
         "applies: no` otherwise."),
        ("Applicable review declarations",
         "With `yes`, include `security=clear` or `security=waived` on the second line."),
        ("Security waiver comment",
         "A waiver requires habit's exact-head comment for `security`."),
        ("Inapplicable security row, including voluntary review",
         "With `no`, list `security=clear` only if a security review ran, otherwise omit the row."),
        ("Optional Codex security review in evidence",
         "Record the optional Codex security review separately in the evidence comment."),
        ("Kinds, tier minimum, extras and order",
         "- Kinds, in this order, each one the tier requires (Minimum reviews) and any other that ran: "
         "`self-verification`, `bot-1`, `reviewer`, `security`."),
        ("Allowed self-verification, Reviewer and security states",
         "- `self-verification`, `reviewer` and `security` take `clear` or `waived`."),
        ("Waived declaration only for an eligible required review",
         "Use `waived` only for a required review that habit may waive under [Waivers](#waivers)."),
        ("First provider and medium/high fallback",
         "- For a completed slot, write `clear(<bot>)` for the first enabled bot or, at medium and high, "
         "`fallback(<bot>)` for a later one."),
        ("Waived provider and exhausted slot",
         "When habit waives a required slot for this head, write `waived(<bot>)` for an enabled provider "
         "or `waived(none)` when none was left."),
        ("Unused low slot",
         "At low, omit an unused optional slot."),
        ("Unavailable and no-provider reserved states",
         "Reserve `unavailable(<bot>)` and `no-provider(none)` for the medium substitution below."),
        ("Required kinds and provider of each listed slot",
         "- Include every required kind and each listed bot slot's provider."),
        ("Parser for an incomplete line",
         "For the audit of an incomplete line, see "
         "[`parse_reviews`](../../.github/governance/merge_watch.py)."),
        ("Substituting Reviewer and last enabled provider",
         "- At medium a substituting Reviewer appears as `reviewer=clear`; `bot-1` must be "
         "`no-provider(none)` or `unavailable(<last enabled bot>)`, the last enabled bot in the base "
         "record's ordered list."),
        ("Earlier unavailable provider is ineligible",
         "An earlier unavailable provider does not qualify."),
        ("Empty list or all providers unavailable under known policy",
         "When the bot policy is known, `no-provider(none)` declares that the list was initially empty "
         "or all enabled bots became unavailable."),
        ("Verify actual requests and unavailability",
         "Sessions still verify the actual requests and unavailability evidence."),
        ("High privacy example and fixed lines",
         "- For example, on a high change involving privacy: ```text ## Merge summary: high at "
         "1a954628a960aaef81d7b2d4521929579f3541e6 Required reviews: self-verification=clear, "
         "bot-1=clear(codex), reviewer=clear, security=clear Security review applies: yes ```"),
        ("Medium outside-instructions fallback example and fixed lines",
         "and at medium on a repository-owned change outside the instruction files, after the first "
         "enabled bot was unavailable: ```text ## Merge summary: medium at "
         "1a954628a960aaef81d7b2d4521929579f3541e6 Required reviews: self-verification=clear, "
         "bot-1=fallback(copilot) ```"),
        ("Medium exhausted or empty list substitution example and fixed lines",
         "and at medium, after all enabled bots became unavailable (an initially empty list also "
         "qualifies), with a substituting Reviewer: ```text ## Merge summary: medium at "
         "1a954628a960aaef81d7b2d4521929579f3541e6 Required reviews: self-verification=clear, "
         "bot-1=no-provider(none), reviewer=clear ```"),
        ("English first line and seven items, high additions",
         "The rest of the comment is the terminal copy's first line and seven items, in English, with "
         "the high-risk report's additions at high."),
    ),
    "In the terminal": (
        ("Chinese terminal copy",
         "In Chinese (`AGENTS.md`, Talking to habit and to other agents):"),
        ("Tier, verdict and three finding counts",
         "- **First line**: the tier, the verdict, and the Important, Nit and Pre-existing counts."),
        ("Seven required items",
         "- **Seven items:**"),
        ("Tier and reason",
         "1. the tier and why;"),
        ("Three to five change bullets",
         "2. what changed, in three to five bullets;"),
        ("Each acceptance criterion",
         "3. each acceptance criterion, met or not;"),
        ("Evidence in plain words",
         "4. the evidence, in plain words;"),
        ("Finding and answer in one sentence",
         "5. each finding in one sentence, with its answer;"),
        ("Uncovered behavior",
         "6. what the checks don't cover;"),
        ("Revert",
         "7. how to revert."),
        ("Waiver item, reason and link; each fallback",
         "- **Item 4 also lists** each waiver, with its item, reason and link, and each fallback, in "
         "plain words."),
        ("Reviewer CI run, SHA and covered commands",
         "When the Reviewer cites CI, link each cited run with its head SHA and the commands it covers."),
        ("Local reruns alongside CI",
         "Report local rerun results alongside it."),
        ("High risk, rehearsal and pending approvals with impact and reversibility",
         "- **The high-risk report adds** why the change is high, the rehearsal result, and each step "
         "awaiting habit's go-ahead, with what it does and whether it can be undone."),
        ("Both copies identify Builder and Reviewer vendors; waived Reviewer",
         "Its evidence item adds one plain sentence naming each Builder's and the Reviewer's vendor, in "
         "both the terminal copy and the English copy; when the Reviewer is waived, follow Waivers."),
        ("Builder at low/medium uses checkable evidence and discloses independent review",
         "- **At low and at medium when the Builder writes it**, use checkable facts for items 4 and 5 "
         "and state whether a session independent of the Builder reviewed the change."),
        ("Medium bot or exact-head waiver",
         "At medium it also names the bot whose review ran, or states its exact-head waiver."),
        ("Code references excluded in both copies",
         "Neither copy points at code: no paths, line numbers, diffs or snippets."),
    ),
    "The merge handoff": (
        ("PR kept open across Upgrade or policy change",
         "If the PR remained open across an Upgrade or a change to policy the gate reads, the Merge "
         "summary writer rechecks it."),
        ("Uncertain applicability",
         "When applicability is uncertain, recheck."),
        ("Unaffected PR",
         "An unaffected PR follows the ordinary handoff below."),
        ("Initialize bootstrap",
         "For Initialize, use the bootstrap in Checks first."),
        ("Upgrade itself judged under its base",
         "Judge an Upgrade itself under the policy already adopted on its base."),
        ("Named PR and full reviewed SHA in both commands",
         "In both commands below, replace `<pr-number>` with the named PR number and `<reviewed-head>` "
         "with the full SHA from the review."),
        ("Fresh verified default clone before helper",
         "In a fresh temporary clone of this repository's default branch, verify the checkout against "
         "the remote before running its helper."),
        ("Stop on any failed command",
         "Stop on any failed command."),
        ("Judge command including clone, remote comparison, receipt and path",
         "```sh scratch=$(mktemp -d) && git clone --quiet https://github.com/Habit130/tally.git "
         "\"$scratch/default\" && cd \"$scratch/default\" && test \"$(git rev-parse HEAD)\" = \"$(git ls-remote "
         "--exit-code origin HEAD | cut -f1)\" && python3 .github/governance/handoff_recheck.py judge "
         "'<pr-number>' '<reviewed-head>' > ../receipt && pwd -P && cat ../receipt ```"),
        ("Save first line for confirmation",
         "Keep the first output line (the absolute clone path) for confirmation."),
        ("Verbatim JSON receipt as sole machine-readable evidence",
         "Record the second line (the JSON receipt) verbatim in the English PR Merge summary as its one "
         "machine-readable evidence line."),
        ("Chinese receipt result",
         "The Chinese terminal copy reports the outcome in plain words."),
        ("Pure revert result in tier decision",
         "Use the `pure_revert` result when applying The tier."),
        ("Same-head review, required checks and rerun history",
         "Complete Checks first, including the review, required checks and rerun history on that head."),
        ("Immediately before handoff use saved clone and confirm command",
         "Immediately before handing habit the pinned command, substitute the saved path for "
         "`<clone-path>` and run: ```sh cd '<clone-path>' && python3 "
         ".github/governance/handoff_recheck.py confirm '<pr-number>' '<reviewed-head>' < ../receipt ```"),
        ("Only successful matching receipt permits handoff",
         "Hand over the command only when confirmation succeeds and its receipt matches the one recorded "
         "in the summary."),
        ("Failure, unreadable evidence or changed input holds command",
         "On a failure, unreadable evidence or changed input, hold the command."),
        ("Fresh retry and updated evidence",
         "Once eligible, repeat from a fresh clone and update the evidence."),
        ("Last observation; branch or PR can change",
         "The receipt records the last observation. The branch or PR can change after the comparison."),
        ("Writer's final handoff follows summary",
         "In the terminal, after the summary, as its writer's final handoff (`handoff.md`), whose "
         "conclusion the summary's first line gives:"),
        ("Sole pinned squash command for habit and full SHA",
         "1. **The pinned merge command**, for habit to run: `ghm pr merge <n> --admin --squash "
         "--match-head-commit <sha>`, with the full head SHA. It is the only governed merge path."),
        ("High uses original Builder's wait state",
         "2. **At high**, use the original Builder's wait state (`builder.md`, After merge)."),
        ("Waiting Builder needs no reply",
         "A waiting Builder needs no reply."),
        ("Stopped wait resumes with “继续”",
         "If it stopped under the wait fallback, habit may say “继续” in that chat for the same checks."),
        ("Unknown wait state gives both alternatives",
         "If its state is unknown, give both instructions conditionally."),
        ("Only open misses, count and exact query",
         "3. **Misses**, only when any is open: the count of open miss records, `gh issue list --label "
         "miss --state open --repo Habit130/tally`."),
        ("Ordinary repositories request Planner retro on oldest open miss",
         "In every repository except the two registered sandboxes, include a Planner start request in "
         "which habit invokes `retro` on the oldest open miss."),
        ("Both registered sandboxes report count and omit default request",
         "In `Habit130/governance-sandbox` and `Habit130/governance-sandbox-private`, give the count and "
         "omit the default start request."),
        ("Individual sandbox retro remains available",
         "habit can still invoke `retro` on any sandbox record."),
        ("Reviewer closes; Builder states wait and return words",
         "4. **This session**: the Reviewer's can be closed; a Builder says whether it stays open, what "
         "it waits for and the words habit says on return."),
        ("Planner's dispatch plan for later tickets",
         "For later tickets, use [Planner → Tickets](planner.md#tickets), The dispatch plan."),
    ),
}
