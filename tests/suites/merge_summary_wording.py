"""Rendered v7 wording for the named Merge summary conditions that changed in ticket #408."""

HIGH_ANSWERS = (
    "2. At high, match every finding on the reviewed head, including Nits, to the Builder's actual GitHub "
    "answer. A status, "
    "resolved thread or report mention cannot answer one. A reasoned same-head answer to keep behavior can "
    "settle a Nit without a push. Hold the report and pinned command for any missing answer. [Wait as the "
    "harness permits](../../AGENTS.md#how-to-start), then reread the PR and recheck answers. If the head "
    "changed, follow [Rounds](review.md#rounds). When all answers and other merge requirements pass, "
    "publish and link each disposition to the Builder's answer."
)
REVIEW_KINDS = (
    "List every [required review](review.md#minimum-reviews) and each extra review that ran, in order: "
    "`self-verification`, `bot-1`, `reviewer`, `security`. Include the provider for each listed bot slot. See "
    "[`parse_reviews`](../../.github/governance/merge_watch.py) for incomplete lines."
)
HIGH_SECURITY = (
    "At high, apply [Security review](review.md#security-review). Write `Security review applies: yes` when "
    "applicable and include `security=clear` or `security=waived` on line two. A security waiver needs "
    "habit's exact-head comment for `security`. For `Security review applies: no`, list `security=clear` "
    "only if one ran, else omit security. Record optional Codex security review separately in the evidence "
    "comment."
)
MEDIUM_SUBSTITUTION = (
    "| Medium substitution only | Include `reviewer=clear`. For `bot-1` use `unavailable(<last enabled "
    "bot>)` only for the last provider in the base record's ordered list, or `no-provider(none)` for a "
    "known list initially empty or fully exhausted. Verify actual requests and unavailability. |"
)
FIRST_BOT_CLEAR = "| First enabled provider completed with no open Important finding | `clear(<bot>)` |"
FALLBACK_CLEAR = (
    "| Medium or high, earlier enabled providers unavailable and a later provider completed with no open "
    "Important finding | `fallback(<bot>)` |"
)
# Each branch has its own witness. Join the seven items only for the ordering check.
TERMINAL_TIER = "1. Tier and reason."
TERMINAL_CHANGES = "2. Changes in three to five bullets."
TERMINAL_ACCEPTANCE = "3. Each acceptance criterion and whether met."
TERMINAL_EVIDENCE = "4. Plain evidence."
TERMINAL_WAIVERS = "List each waiver's item, reason and link, and each fallback."
REVIEWER_CI = "When citing CI, the Reviewer links each run with its head SHA and the commands it covers."
LOCAL_RERUNS = "The Reviewer reports local rerun results alongside the cited runs."
TERMINAL_FINDINGS = "5. Each finding and its answer in one sentence."
TERMINAL_GAPS = "6. What the checks leave uncovered."
TERMINAL_REVERT = "7. How to revert."
TERMINAL_ITEMS = " ".join((
    "Include all seven items in order.", TERMINAL_TIER, TERMINAL_CHANGES, TERMINAL_ACCEPTANCE,
    TERMINAL_EVIDENCE, TERMINAL_WAIVERS, REVIEWER_CI, LOCAL_RERUNS, TERMINAL_FINDINGS, TERMINAL_GAPS,
    TERMINAL_REVERT,
))

SUMMARY_WORDING = {
    ("Checks first", "Affected PR receipt"):
        "Except at Initialize, obtain the receipt under [The merge handoff](#the-merge-handoff) for the "
        "summary. Then check:",
    ("Checks first", "Required and additional reviews; medium substitution and head-bound waivers"):
        "Verify each required review and each listed extra review is clear on this head. Accept a Reviewer "
        "substitute only for an eligible medium bot slot ([Review bots](review-bots.md)), or habit's waiver "
        "of an eligible required review for this head ([Waivers](review.md#waivers)).",
    ("Checks first", "Bot completion and enabled order"):
        "For any bot declared complete, verify the named provider's completion on this head and its position "
        "in the enabled list.",
    ("Checks first", "Waiver eligibility, item and exact head"):
        "Declare a waiver only for an eligible required review named in habit's exact-head comment.",
    ("Checks first", "Match every high finding and Nit to the actual answer"):
        HIGH_ANSWERS,
    ("Checks first", "Status, resolved thread and report cannot stand in for an answer"):
        HIGH_ANSWERS,
    ("Checks first", "Reason to keep a Nit on the same head"):
        HIGH_ANSWERS,
    ("Checks first", "Missing answer holds report and command"):
        HIGH_ANSWERS,
    ("Checks first", "Harness-bounded wait and reread"):
        HIGH_ANSWERS,
    ("Checks first", "Publish and link answers when eligible"):
        HIGH_ANSWERS,
    ("Checks first", "Default branch, active IDs and effective rule types"):
        "Cite the verified default branch, active Gate and Merge IDs, and effective rule types for each.",
    ("Checks first", "Chinese report of missing, mismatched or unreadable facts"):
        "Report each missing, mismatched or unreadable fact to habit in Chinese with the remediation from the "
        "script output.",
    ("On the PR", "Tier names and full lowercase SHA"):
        "Use `low`, `medium` or `high` and all 40 lowercase hex digits of the PR head.",
    ("On the PR", "v4-to-v5 seven-digit title"):
        "Write an Upgrade's summary under the policy on its base.",
    ("On the PR", "First v5 PR uses full head"):
        "Use `low`, `medium` or `high` and all 40 lowercase hex digits of the PR head.",
    ("On the PR", "High security applicability"):
        HIGH_SECURITY,
    ("On the PR", "Exact security decision line"):
        HIGH_SECURITY,
    ("On the PR", "Applicable review declarations"):
        HIGH_SECURITY,
    ("On the PR", "Security waiver comment"):
        HIGH_SECURITY,
    ("On the PR", "Inapplicable security row, including voluntary review"):
        HIGH_SECURITY,
    ("On the PR", "Optional Codex security review in evidence"):
        HIGH_SECURITY,
    ("On the PR", "Kinds, tier minimum, extras and order"):
        REVIEW_KINDS,
    ("On the PR", "Allowed self-verification, Reviewer and security states"):
        "Self-verification, Reviewer and security take `clear` or `waived`.",
    ("On the PR", "First provider and medium/high fallback"):
        (FIRST_BOT_CLEAR, FALLBACK_CLEAR),
    ("On the PR", "Waived provider and exhausted slot"):
        "| habit waived the required slot | `waived(<bot>)` for an enabled provider, `waived(none)` if none "
        "remained |",
    ("On the PR", "Unused low slot"):
        "| Low, optional slot unused | Omit the slot. |",
    ("On the PR", "Unavailable and no-provider reserved states"):
        MEDIUM_SUBSTITUTION,
    ("On the PR", "Required kinds and provider of each listed slot"):
        REVIEW_KINDS,
    ("On the PR", "Parser for an incomplete line"):
        REVIEW_KINDS,
    ("On the PR", "Substituting Reviewer and last enabled provider"):
        MEDIUM_SUBSTITUTION,
    ("On the PR", "Earlier unavailable provider is ineligible"):
        MEDIUM_SUBSTITUTION,
    ("On the PR", "Empty list or all providers unavailable under known policy"):
        MEDIUM_SUBSTITUTION,
    ("On the PR", "Verify actual requests and unavailability"):
        MEDIUM_SUBSTITUTION,
    ("On the PR", "High privacy example and fixed lines"):
        (
            "At high, write all three on consecutive lines.",
            "Write `Security review applies: yes` when applicable and include `security=clear` or "
            "`security=waived` on line two.",
        ),
    ("On the PR", "Medium outside-instructions fallback example and fixed lines"):
        FALLBACK_CLEAR,
    ("On the PR", "Medium exhausted or empty list substitution example and fixed lines"):
        MEDIUM_SUBSTITUTION,
    ("On the PR", "English first line and seven items, high additions"):
        "Continue in English with the terminal first line, seven items and any high-risk additions.",
    ("In the terminal", "Chinese terminal copy"):
        "Write in Chinese. First line: tier, verdict and counts of Important, Nit and Pre-existing findings.",
    ("In the terminal", "Tier, verdict and three finding counts"):
        "First line: tier, verdict and counts of Important, Nit and Pre-existing findings.",
    ("In the terminal", "Seven required items"): TERMINAL_ITEMS,
    ("In the terminal", "Tier and reason"): TERMINAL_TIER,
    ("In the terminal", "Three to five change bullets"): TERMINAL_CHANGES,
    ("In the terminal", "Each acceptance criterion"): TERMINAL_ACCEPTANCE,
    ("In the terminal", "Evidence in plain words"): TERMINAL_EVIDENCE,
    ("In the terminal", "Finding and answer in one sentence"): TERMINAL_FINDINGS,
    ("In the terminal", "Uncovered behavior"): TERMINAL_GAPS,
    ("In the terminal", "Revert"): TERMINAL_REVERT,
    ("In the terminal", "Waiver item, reason and link; each fallback"): TERMINAL_WAIVERS,
    ("In the terminal", "Reviewer CI run, SHA and covered commands"): REVIEWER_CI,
    ("In the terminal", "Local reruns alongside CI"): LOCAL_RERUNS,
    ("In the terminal", "High risk, rehearsal and pending approvals with impact and reversibility"):
        "| High | Explain why high, the rehearsal result, and each step awaiting habit's go-ahead, its effect "
        "and reversibility. |",
    ("In the terminal", "Both copies identify Builder and Reviewer vendors; waived Reviewer"):
        "| High, item 4 in both copies | Name every Builder vendor and the Reviewer vendor in one plain "
        "sentence. For a waived Reviewer follow [Waivers](review.md#waivers). |",
    ("In the terminal", "Builder at low/medium uses checkable evidence and discloses independent review"):
        "| Builder at low or medium | Give checkable facts in items 4 and 5 and say whether an independent "
        "session reviewed. |",
    ("In the terminal", "Medium bot or exact-head waiver"):
        "| Builder at medium | Name the bot that reviewed or its exact-head waiver. |",
    ("In the terminal", "Code references excluded in both copies"):
        "Neither copy includes paths, line numbers, diffs or snippets.",
    ("The merge handoff", "PR kept open across Upgrade or policy change"):
        "Recheck a PR held open across an Upgrade or a policy change read by the gate.",
    ("The merge handoff", "Uncertain applicability"):
        "Recheck if uncertain.",
    ("The merge handoff", "Unaffected PR"):
        "For an ordinary PR also run judge and confirm before handing over the pinned command.",
    ("The merge handoff", "Initialize bootstrap"):
        "On Initialize follow [Checks first](#checks-first), item 4.",
    ("The merge handoff", "Upgrade itself judged under its base"):
        "Judge an Upgrade under its base policy.",
    ("The merge handoff", "Named PR and full reviewed SHA in both commands"):
        "Use the PR number and full reviewed SHA in both commands.",
    ("The merge handoff", "Fresh verified default clone before helper"):
        "Verify a fresh temporary default-branch clone against the remote before running its helper.",
    ("The merge handoff", "Save first line for confirmation"):
        "Save line 1 (absolute clone path).",
    ("The merge handoff", "Verbatim JSON receipt as sole machine-readable evidence"):
        "Record line 2 (JSON receipt) verbatim in the English PR Merge summary as its one machine-readable evidence line.",
    ("The merge handoff", "Chinese receipt result"):
        "The Chinese terminal copy reports the outcome in plain words.",
    ("The merge handoff", "Pure revert result in tier decision"):
        "Use `pure_revert` in [The tier](review.md#the-tier).",
    ("The merge handoff", "Same-head review, required checks and rerun history"):
        "Complete Checks first, including reviews, required checks and rerun history on that head.",
    ("The merge handoff", "Immediately before handoff use saved clone and confirm command"):
        "Immediately before handoff, substitute the saved clone path and confirm: ```sh cd '<clone-path>' && "
        "python3 .github/governance/handoff_recheck.py confirm '<pr-number>' '<reviewed-head>' < ../receipt "
        "```",
    ("The merge handoff", "Only successful matching receipt permits handoff"):
        "Hand over only on successful confirmation matching the recorded receipt.",
    ("The merge handoff", "Failure, unreadable evidence or changed input holds command"):
        "Hold on failure, unreadable evidence or changed input.",
    ("The merge handoff", "Fresh retry and updated evidence"):
        "When eligible repeat from a fresh clone and update the evidence.",
    ("The merge handoff", "Last observation; branch or PR can change"):
        "The receipt records the last observation. The branch or PR can still change.",
    ("The merge handoff", "Writer's final handoff follows summary"):
        "After the summary give the writer's final terminal handoff (`handoff.md`). Its first line is the "
        "summary verdict.",
}
