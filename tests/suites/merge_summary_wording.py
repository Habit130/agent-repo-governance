"""Rendered v7 wording for the named Merge summary conditions that changed in ticket #408."""

SUMMARY_WORDING = {
    ("Checks first", "Required and additional reviews; medium substitution and head-bound waivers"):
        "For every required or listed extra review, verify completion on this head, substitution at medium "
        "([Review bots](review-bots.md)) or habit's waiver for this head ([Waivers](review.md#waivers)).",
    ("Checks first", "Bot completion and enabled order"):
        "Check a completed bot's provider and position in the enabled list.",
    ("Checks first", "Waiver eligibility, item and exact head"):
        "Declare a waiver only for an eligible required review named in habit's exact-head comment.",
    ("Checks first", "Match every high finding and Nit to the actual answer"):
        "2. At high read the Builder's actual GitHub answer to every finding, including Nits.",
    ("Checks first", "Status, resolved thread and report cannot stand in for an answer"):
        "A status, resolved thread or report mention cannot answer one.",
    ("Checks first", "Reason to keep a Nit on the same head"):
        "A reasoned same-head answer to keep behavior can settle a Nit without a push.",
    ("Checks first", "Missing answer holds report and command"):
        "Hold the report and pinned command for any missing answer.",
    ("Checks first", "Harness-bounded wait and reread"):
        "[Wait as the harness permits](../../AGENTS.md#how-to-start), then reread the PR and recheck answers.",
    ("Checks first", "Publish and link answers when eligible"):
        "When all answers and other merge requirements pass, publish and link each disposition to the "
        "Builder's answer.",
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
        "At high, apply [Security review](review.md#security-review).",
    ("On the PR", "Exact security decision line"):
        (
            "Write `Security review applies: yes` when applicable",
            "For `Security review applies: no`, list `security=clear` only if one ran, else omit security.",
        ),
    ("On the PR", "Applicable review declarations"):
        "include `security=clear` or `security=waived` on line two.",
    ("On the PR", "Security waiver comment"):
        "A security waiver needs habit's exact-head comment for `security`.",
    ("On the PR", "Inapplicable security row, including voluntary review"):
        "For `Security review applies: no`, list `security=clear` only if one ran, else omit security.",
    ("On the PR", "Optional Codex security review in evidence"):
        "Record optional Codex security review separately in the evidence comment.",
    ("On the PR", "Kinds, tier minimum, extras and order"):
        "List every [required review](review.md#minimum-reviews) and each extra review that ran, in order: "
        "`self-verification`, `bot-1`, `reviewer`, `security`.",
    ("On the PR", "Allowed self-verification, Reviewer and security states"):
        "Self-verification, Reviewer and security take `clear` or `waived`.",
    ("On the PR", "First provider and medium/high fallback"):
        (
            "| First enabled provider completed | `clear(<bot>)`",
            "| Later enabled provider completed at medium or high | `fallback(<bot>)` |",
        ),
    ("On the PR", "Waived provider and exhausted slot"):
        "| habit waived the required slot | `waived(<bot>)` for an enabled provider, `waived(none)` if none "
        "remained |",
    ("On the PR", "Unused low slot"):
        "| Low, optional slot unused | Omit the slot. |",
    ("On the PR", "Unavailable and no-provider reserved states"):
        "| Medium substitution only | Include `reviewer=clear`. For `bot-1` use `unavailable(<last enabled "
        "bot>)` only for the last provider in the base record's ordered list, or `no-provider(none)` for a "
        "known list initially empty or fully exhausted.",
    ("On the PR", "Required kinds and provider of each listed slot"):
        "List every [required review](review.md#minimum-reviews) and each extra review that ran, in order: "
        "`self-verification`, `bot-1`, `reviewer`, `security`. Include the provider for each listed slot.",
    ("On the PR", "Parser for an incomplete line"):
        "See [`parse_reviews`](../../.github/governance/merge_watch.py) for incomplete lines.",
    ("On the PR", "Substituting Reviewer and last enabled provider"):
        "| Medium substitution only | Include `reviewer=clear`. For `bot-1` use `unavailable(<last enabled "
        "bot>)` only for the last provider in the base record's ordered list, or `no-provider(none)` for a "
        "known list initially empty or fully exhausted.",
    ("On the PR", "Earlier unavailable provider is ineligible"):
        "`unavailable(<last enabled bot>)` only for the last provider in the base record's ordered list",
    ("On the PR", "Empty list or all providers unavailable under known policy"):
        "`no-provider(none)` for a known list initially empty or fully exhausted.",
    ("On the PR", "Verify actual requests and unavailability"):
        "Verify actual requests and unavailability.",
    ("On the PR", "High privacy example and fixed lines"):
        (
            "At high, write all three on consecutive lines.",
            "Write `Security review applies: yes` when applicable and include `security=clear` or "
            "`security=waived` on line two.",
        ),
    ("On the PR", "Medium outside-instructions fallback example and fixed lines"):
        "| Later enabled provider completed at medium or high | `fallback(<bot>)` |",
    ("On the PR", "Medium exhausted or empty list substitution example and fixed lines"):
        "| Medium substitution only | Include `reviewer=clear`. For `bot-1` use `unavailable(<last enabled "
        "bot>)` only for the last provider in the base record's ordered list, or `no-provider(none)` for a "
        "known list initially empty or fully exhausted.",
    ("On the PR", "English first line and seven items, high additions"):
        "Continue in English with the terminal first line, seven items and any high-risk additions.",
    ("In the terminal", "Chinese terminal copy"):
        "Write in Chinese. First line: tier, verdict and counts of Important, Nit and Pre-existing findings.",
    ("In the terminal", "Tier, verdict and three finding counts"):
        "First line: tier, verdict and counts of Important, Nit and Pre-existing findings.",
    ("In the terminal", "Seven required items"):
        "1. Tier and reason. 2. Changes in three to five bullets. 3. Each acceptance criterion and whether "
        "met.",
    ("In the terminal", "Tier and reason"):
        "1. Tier and reason.",
    ("In the terminal", "Three to five change bullets"):
        "2. Changes in three to five bullets.",
    ("In the terminal", "Each acceptance criterion"):
        "3. Each acceptance criterion and whether met.",
    ("In the terminal", "Evidence in plain words"):
        "4. Plain evidence.",
    ("In the terminal", "Finding and answer in one sentence"):
        "5. Each finding and its answer in one sentence.",
    ("In the terminal", "Uncovered behavior"):
        "6. What the checks leave uncovered.",
    ("In the terminal", "Revert"):
        "7. How to revert.",
    ("In the terminal", "Waiver item, reason and link; each fallback"):
        "List each waiver's item, reason and link, and each fallback.",
    ("In the terminal", "Reviewer CI run, SHA and covered commands"):
        "Reviewer citing CI links each run with its head SHA and covered commands,",
    ("In the terminal", "Local reruns alongside CI"):
        "alongside local rerun results.",
    ("In the terminal", "High risk, rehearsal and pending approvals with impact and reversibility"):
        "At high add why high, rehearsal result and each step awaiting habit's go-ahead, its effect and "
        "reversibility.",
    ("In the terminal", "Both copies identify Builder and Reviewer vendors; waived Reviewer"):
        "In item 4 of both copies, name every Builder vendor and the Reviewer vendor in one plain sentence. "
        "For a waived Reviewer follow [Waivers](review.md#waivers).",
    ("In the terminal", "Builder at low/medium uses checkable evidence and discloses independent review"):
        "For a Builder-written low or medium summary, give checkable facts in items 4 and 5 and say whether an "
        "independent session reviewed.",
    ("In the terminal", "Medium bot or exact-head waiver"):
        "At medium name the bot that reviewed or its exact-head waiver.",
    ("In the terminal", "Code references excluded in both copies"):
        "Neither copy includes paths, line numbers, diffs or snippets.",
    ("The merge handoff", "PR kept open across Upgrade or policy change"):
        "Recheck a PR held open across an Upgrade or a policy change read by the gate.",
    ("The merge handoff", "Uncertain applicability"):
        "Recheck if uncertain.",
    ("The merge handoff", "Unaffected PR"):
        "For an unaffected PR go straight to the ordinary handoff.",
    ("The merge handoff", "Initialize bootstrap"):
        "For Initialize apply Checks first's bootstrap.",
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
