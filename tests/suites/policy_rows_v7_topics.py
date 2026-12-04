"""Draft v7 clauses replacing shared condition-table wording. Released rows retain their text."""

from merge_summary_wording import (
    HIGH_ANSWERS,
    HIGH_SECURITY,
    REVIEW_KINDS,
)

NEW_HEAD_REVIEWS = (
    "On every new head, including a sync, Builder runs self-verification before pushing the committed head "
    "(`builder.md`, step 6), handles findings and updates evidence after pushing. Get the applicable "
    "bot-slot review under [Review bots](review-bots.md) and a Reviewer pass over the change at high or if "
    "a Reviewer ran at medium."
)
SECURITY_TASK = (
    "At high, when authentication, privacy or secret handling is involved, Reviewer runs a security-review "
    "subagent under [Subagents with no conversation context](#subagents-with-no-conversation-context). "
    "Supply the merge-base diff and ticket. Check authentication and authorization, credentials and Actions "
    "secrets in code, logs, errors and CI output, trust in user, PR and network input, and private data "
    "exposure."
)
SUMMARY_WRITERS = (
    "After the last clear review, Builder writes at low and medium unless a Reviewer ran at medium. That "
    "Reviewer writes it. At high, Reviewer writes the high-risk report unless habit waived that Reviewer, "
    "in which case Builder writes it. Before writing, read [Merge summary](merge-summary.md)."
)
REVIEWER_HANDOFF = (
    "| Reviewer | After the Merge summary, follow [The merge handoff](merge-summary.md#the-merge-handoff) "
    "in full. Give habit the pinned command from item 1 with the PR number and full reviewed SHA. The "
    "session can close after handoff. |"
)
REVIEWER_MINIMUM = (
    "| Reviewer | — | Reviewer substitute for the bot slot or Reviewer required alongside the bot, same "
    "vendor allowed under [Review bots](review-bots.md) | Required. Use a vendor different from every "
    "pushing Builder's, per Session marks. |"
)
RERUN_DEFINITION = (
    "2. A required check that fails, times out or is cancelled, then passes on the same head, is an "
    "unrepaired **rerun-only pass** unless a changed input or configuration used by that check fixes its "
    "failure. Ignore unrelated edits. A PR-body edit repairs the gate only if it corrects the failed gate "
    "input."
)
RERUN_INSPECTION = (
    "3. Reviewer and Merge summary writer inspect every attempt on the head, including earlier attempts. "
    "Compare changes with the evidence comment and verify each claimed repair fixes that check's failure."
)
RERUN_ISSUE = (
    "4. Builder links an open cause issue for each rerun-only pass, including outside causes (`builder.md`, "
    "step 9). Reviewer and writer verify it is open and covers the cause. Missing, closed or unrelated is "
    "Important and blocks merge."
)
LOWER_TIER = (
    "| Lower | Only habit lowers a tier, in a PR comment. Builder updates the line and links that comment "
    "in the reason. Apply the floors and confirmed-revert rules in the [gate "
    "contract](../../.github/governance/gate.py), steps 3–4. |"
)
REJECT_IMPORTANT = (
    "| Reject a bot's Important at low or medium | Builder first raises the PR to high. |"
)
RAISE_TIER = (
    "| Raise | Self-verification subagent, bot tier challenge or Reviewer may raise. Builder updates the "
    "line. Reviews at the lower tier do not count. |"
)
WAYFINDER_TICKETS = (
    "**Map**: one issue labelled `wayfinder:map`. Its child tickets are sub-issues labelled "
    "`wayfinder:<type>` (research, prototype, grilling or task). Use native blocking above."
)
SESSION_DISPOSITION = (
    "3. State whether this session can close. If it stays open, say what it awaits and what habit says on "
    "return."
)
RETRO_PROOF = (
    "| Proof of a new check | Name a past instance it must reject. Require that failure in the ticket, "
    "demonstrated outside the suite if the committed suite cannot run it. |"
)

RETRO_WORDING = {
    "First structure, which removes the cause":
        "Use the highest level that works. First remove the cause structurally.",
    "Then a mechanical check: the gate, Merge watch, CI or a test. Text comes last and says why neither "
    "higher level works.":
        "Next try a mechanical check (gate, Merge watch, CI or test). Propose text only with reasons both "
        "higher levels fail.",
    "names the past instance the check must fail on, and its ticket asks the delivery to show that failure":
        RETRO_PROOF,
    "If the check cannot run on that instance in the committed suite, demonstrate the failure outside the "
    "suite.":
        RETRO_PROOF,
    "A bug class that recurs after its fix merged has a failed fix: propose the next level up.":
        "If the class recurs after its fix merged, propose the next level up.",
    "Each candidate states the CI time, files and fixtures it adds, the policy text it adds or removes, and "
    "whether it changes fixed content.":
        "State added CI time, files and fixtures, policy text added or removed, and whether fixed content "
        "changes.",
    "Recommend at most three new tickets per retro, and list the other candidates as not recommended, each "
    "with its reason.":
        "Recommend at most three new tickets per retro. List each remaining candidate as not recommended, "
        "with its reason.",
    "Read the record, the merged PR with its review threads, its evidence comment and Merge summary, and its "
    "ticket. Read session logs only when habit names them.":
        "Read the record, merged PR and review threads, evidence comment, Merge summary and ticket. Read "
        "session logs only when habit names them.",
    "Give habit the candidate lessons in Chinese, by severity, and post the English detail as a comment on "
    "the record.":
        "Give habit candidate lessons in Chinese by severity. Comment the English detail on the record.",
    "A confirmed process miss for a review kind makes moving that check into the governance gate the default "
    "candidate.":
        "For a confirmed process miss for a review kind, propose moving that check into the governance gate "
        "by default.",
    "a mechanical rule decidable from the PR: a governance gate check, or the repository's own CI":
        "| Mechanical rule decidable from the PR | Governance gate or repository CI |",
    "a review judgment: `AGENTS.md`'s Code Review Rules, with `review.md` saying how it applies":
        "| Review judgment | `AGENTS.md` Code Review Rules, application in `review.md` |",
    "a role's behavior: that role file":
        "| Role behavior | That role's file |",
    "something repository-specific: `AGENTS.md`'s repository section or `build.md`, through a medium ticket "
    "here":
        "| Repository-specific | Repository section of `AGENTS.md` or `build.md`, via a medium ticket here |",
    "The first three are fixed content. Each such pick becomes an incoming issue in "
    "`Habit130/agent-repo-governance`, quoting habit's decision.":
        "The first three change fixed content. For each, open an incoming issue in "
        "`Habit130/agent-repo-governance` quoting habit's decision.",
    "For a retro on a miss record, link that record. For a class retro, link its class retro issue.":
        "Link the source miss record or class retro issue.",
}

TOPIC_CLAUSES = {
    **RETRO_WORDING,
    # docs/agents/handoff.md
    "Give habit the command from `merge-summary.md`, The merge handoff, item 1": REVIEWER_HANDOFF,
    "**This session**: whether it can be closed, or stays open, with what it waits for and the words habit "
    "says on return.":
        SESSION_DISPOSITION,
    "whether it can be closed":
        SESSION_DISPOSITION,
    "with what it waits for and the words habit says on return.":
        SESSION_DISPOSITION,
    "**Reviewer**: after the Merge summary, following `merge-summary.md`, The merge handoff.":
        REVIEWER_HANDOFF,
    "The vendor choice follows `review.md`, Minimum reviews.":
        "| Builder | Reviewer handoff (vendor choice under `review.md`, Minimum reviews), merge handoff after "
        "writing the summary at any tier, after-merge report, or results-comment completion summary. |",
    "using PR #57 and the full head SHA from the summary.":
        REVIEWER_HANDOFF,
    "本 session 可以关闭。":
        REVIEWER_HANDOFF,
    "For its terminal and GitHub forms, see `planner.md`, Tickets, The dispatch plan.":
        "Follow `planner.md`, Tickets, The dispatch plan, for terminal and GitHub forms and which starts are "
        "ready together.",
    "for open misses in the delivery, follow `merge-summary.md`, The merge handoff, item 3;":
        "For open misses follow `merge-summary.md`, The merge handoff, item 3.",
    "An escalation is a mid-session request: the full question and its options in the terminal, and one "
    "\"Waiting on habit: …\" line on the PR or ticket.":
        "Give the full question and options in the mid-session request. Put one \"Waiting on habit: …\" line on "
        "the PR or ticket.",
    # docs/agents/issue-tracker.md
    "A miss is governance letting through something its rules should have stopped.":
        "Record each failure of governance to stop what its rules cover as one `miss` issue in the affected "
        "repository.",
    "Each one gets one issue labelled `miss`, in the repository where it happened.":
        "Record each failure of governance to stop what its rules cover as one `miss` issue in the affected "
        "repository.",
    "When one already covers the miss, comment there instead.":
        "Comment on a matching record.",
    "While a `red-default-branch` record is open, the default branch counts as still red, and no second one "
    "opens.":
        "While a `red-default-branch` record is open, count the branch as red and do not open another such record.",
    "A bug keeps its own issue, which goes through triage as usual and which the record links.":
        "Link each bug's separate issue, which follows ordinary triage.",
    "- **Map**: an issue labelled `wayfinder:map`.":
        WAYFINDER_TICKETS,
    "- **Child ticket**: a sub-issue of the map labelled `wayfinder:<type>`, where type is `research`, "
    "`prototype`, `grilling` or `task`.":
        WAYFINDER_TICKETS,
    "The **map** is one issue, and its **child** issues are its tickets.":
        WAYFINDER_TICKETS,
    "The body opens with these six field lines, in this order, each starting with its name":
        "Begin with these six named lines in order.",
    # docs/agents/merge-summary.md
    "2. At high, match each finding on the reviewed head, including Nits, to the Builder's answer on GitHub. "
    "Read the answer itself. A successful `Reviewer` status, a resolved thread or a mention in the report "
    "cannot supply it.":
        HIGH_ANSWERS,
    "On the same head, a reasoned answer to keep the current behavior can settle a Nit without a repair push.":
        HIGH_ANSWERS,
    "If any answer is missing, hold both the high-risk report and the pinned merge command.":
        HIGH_ANSWERS,
    "Wait as the harness permits, then reread the PR and check the answers again":
        HIGH_ANSWERS,
    "Once all answers are present and the other merge requirements pass, publish the report and link each "
    "disposition to the Builder's answer.":
        HIGH_ANSWERS,
    "At high, use `review.md`, Security review, to decide whether the security review applies.":
        HIGH_SECURITY,
    "With `yes`, include `security=clear` or `security=waived` on the second line. A waiver requires habit's "
    "exact-head comment for `security`.":
        HIGH_SECURITY,
    "With `no`, list `security=clear` only if a security review ran, otherwise omit the row.":
        HIGH_SECURITY,
    "Include every required kind and each listed bot slot's provider. For the audit of an incomplete line, see "
    "[`parse_reviews`](../../.github/governance/merge_watch.py).":
        REVIEW_KINDS,
    # docs/agents/review.md
    "The Reviewer judges each rejection and reopens one it disagrees with.":
        "Reviewer judges each rejection and reopens any it disputes.",
    "Fix it and reply \"Fixed in `<sha>`\", or reject it with evidence: \"Not fixing:\" plus a command and its "
    "output, or a concrete fact. Then resolve the thread.":
        "Fix and reply \"Fixed in `<sha>`\", or reject with \"Not fixing:\" and a command plus output or a "
        "concrete fact. Resolve the thread.",
    "**Pre-existing.** File the Important-severity findings in one `needs-triage` issue per PR. Link it from "
    "the Merge summary.":
        "| Pre-existing | Group Important-severity findings in one `needs-triage` issue per PR. Link it from "
        "the Merge summary. |",
    "**Nit.** Optional at low and medium; at high, answer each.":
        "| Nit | Optional at low and medium. At high answer each. |",
    "A change that adds or edits an exception to a review requirement or an authorization rule, such as a "
    "waiver or a fallback, is checked at every place that states it: the decision point, each machine-read "
    "grammar, the examples and the reports.":
        "Check every added or changed review or authorization exception at its decision point, in each "
        "machine-read grammar, example and report.",
    "after the last clear review":
        SUMMARY_WRITERS,
    "Written by the Builder at low and medium":
        SUMMARY_WRITERS,
    "when a Reviewer ran at medium, that Reviewer writes it.":
        SUMMARY_WRITERS,
    "At high the Reviewer writes the high-risk report":
        SUMMARY_WRITERS,
    "the Builder does when habit waived the Reviewer session":
        SUMMARY_WRITERS,
    "a vendor different from every Builder session that pushed to the PR, judged by the session marks":
        REVIEWER_MINIMUM,
    "**High adds:** give before-and-after evidence in plain words.":
        "At high give plain before-and-after evidence.",
    "A required check that failed, timed out or was cancelled on a head, then passed on that same head, is a "
    "**rerun-only pass** unless a change to an input or configuration used by that check repairs the failure. "
    "A rerun-only pass counts as unrepaired.":
        RERUN_DEFINITION,
    "The Reviewer and the Merge summary's writer inspect the required checks' run history on the head, earlier "
    "attempts included: GitHub's default listing shows only the latest attempt.":
        RERUN_INSPECTION,
    "Compare changes between attempts with the evidence comment, verifying that each claimed repair addresses "
    "that check's failure.":
        RERUN_INSPECTION,
    "For each rerun-only pass, the Builder links an open issue for its cause, including an outside cause.":
        RERUN_ISSUE,
    "The Reviewer and the writer confirm the issue is open and covers the cause. A missing, closed or "
    "unrelated issue is an Important finding and blocks the merge.":
        RERUN_ISSUE,
    "A governance gate run after a PR body edit qualifies as repaired only when the edit corrects the failed "
    "gate input, such as its Risk declaration.":
        RERUN_DEFINITION,
    "An unrelated PR edit is not a repair.":
        RERUN_DEFINITION,
    "A result for an older head never counts for this one, and only a completed review is ever written as "
    "clear.":
        "Assign one state per review per head: clear (completed with no open Important finding), flagged "
        "(an Important finding is open), waived or unavailable. A slot may use a fallback or have no enabled "
        "provider. Never count an older head.",
    "a sync included":
        NEW_HEAD_REVIEWS,
    "First the Builder reruns self-verification (`builder.md`, step 6) on the committed head before pushing, "
    "deals with its findings, then updates the evidence comment on the pushed head.":
        NEW_HEAD_REVIEWS,
    "Any new head, a sync included, gets its applicable bot-slot review under [Review bots](review-bots.md)":
        NEW_HEAD_REVIEWS,
    "at high or when a Reviewer ran at medium, a Reviewer pass over the change.":
        NEW_HEAD_REVIEWS,
    "After three rounds with an Important finding still open, the Builder escalates":
        "After three rounds with an Important still open, Builder escalates. Offer a changed approach, split, "
        "more rounds or drop.",
    "gets its applicable bot-slot review under [Review bots](review-bots.md)":
        NEW_HEAD_REVIEWS,
    "At high, when the change involves authentication, privacy or secret handling, the Reviewer runs a "
    "security-review subagent":
        SECURITY_TASK,
    "Start it under Subagents with no conversation context.":
        SECURITY_TASK,
    "Its task names the diff against the merge-base, the ticket, and these checks":
        SECURITY_TASK,
    "Self-verification and the security review each run in a subagent that receives none of the starting "
    "session's conversation.":
        "Explicitly start separate subagents for self-verification and security review with no "
        "starting-session history. Supply role, PR or diff, ticket, files to read and expected output in the "
        "task.",
    "the Builder updates the line. Reviews run under the lower tier don't count toward the new one.":
        RAISE_TIER,
    "Only habit lowers a tier, in a PR comment. The Builder records it by updating the line, its reason "
    "linking habit's comment.":
        LOWER_TIER,
    "**Lowering.** Only habit lowers a tier, in a PR comment. The Builder records it by updating the line, its "
    "reason linking habit's comment.":
        LOWER_TIER,
    "**Rejecting below high.** A Builder that wants to reject a review bot's Important finding at low or "
    "medium first raises the PR to high.":
        REJECT_IMPORTANT,
    "at low or medium first raises the PR to high.":
        REJECT_IMPORTANT,
    "Reviews run under the lower tier don't count toward the new one.":
        RAISE_TIER,
    "No agent writes, edits or widens a waiver.":
        "No agent issues, edits or widens a waiver.",
    # docs/agents/triage-labels.md
    "Use the table for category roles. For state and dispatch, see State roles and `ready-for-agent`.":
        "For state and dispatch see State roles and `ready-for-agent`.",
    "It authorizes nothing by itself.":
        "The label alone grants no authority.",
    "**Dispatch** is habit naming the ticket in a start instruction, which starts its Builder. No comment "
    "marks it, and the Builder's claim follows":
        "habit dispatches by naming the ticket in the Builder start instruction. No dispatch comment. Builder "
        "then claims (`issue-tracker.md`, Tickets).",
}
