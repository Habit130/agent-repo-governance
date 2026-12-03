"""Version 7 homes for conditions moved by ticket #388; older versions retain their rows."""

import re

from policy_rows_summary import summary_relocations
from policy_text import Clause, PolicyRow, Section


def topic(file, heading=None):
    return Section("docs/agents/" + file + ".md", heading)


CLOSURE = topic("issue-tracker", "### Closing a spec")
CHANGES = topic("issue-tracker", "### Changing a published ticket")
DELIVERY = topic("issue-tracker", "### Results-comment delivery")
COMPLETION = topic("issue-tracker", "### Completion and blockers")
BLOCKING = topic("issue-tracker", "## Sub-issues and blocking")
RESULTS = topic("builder", "## Results-comment tickets")
WHOLE = topic("builder", "## Whole-spec delivery")
AFTER = topic("builder", "## After merge")
ESCALATIONS = topic("builder", "## Escalations")
PLANNER_TICKETS = topic("planner", "## Tickets")
PLANNER_SPECS = topic("planner", "## Specs")
STEPS = topic("builder", "## Steps")
REVIEW_START = topic("reviewer", "## Start")
REVIEW_STEPS = topic("reviewer", "## Steps")
EVIDENCE = topic("builder", "## Evidence comment")
RETRO = topic("class-retro", "## Running retro")
CLOSE_LINK = "[Closing a spec](issue-tracker.md#closing-a-spec)"
CHANGE_LINK = "[Changing a published ticket](issue-tracker.md#changing-a-published-ticket)"
RESULT_LINK = "[Results-comment delivery](issue-tracker.md#results-comment-delivery)"
COVERAGE = "For the set of tickets this PR covers, follow " + CLOSE_LINK + "."
PR_COMPLETION = ("A delivering PR's `Closes #<n>` lines close the named issues, including its ticket, "
                 "when habit merges it into the default branch. That merge is the completion record.")


# Rows 12–15 change the division between shared conditions and each role's steps.
TICKET_ROWS = {
    "12": PolicyRow(
        "12",
        home=(Clause(CLOSURE, "A whole-spec PR covers the spec and every ticket."),),
        pointers=(Clause(REVIEW_START, COVERAGE), Clause(REVIEW_STEPS, COVERAGE),
                  Clause(WHOLE, "**One PR**: apply " + CLOSE_LINK + " for scope and closure. "
                                "Self-verification, the evidence comment and every review cover that one PR.")),
        red=(Clause(REVIEW_START, r"for a whole-spec PR, the spec and every ticket it closes"),
             Clause(REVIEW_STEPS, r"for a whole-spec PR, every ticket's"),
             Clause(WHOLE, r"closes the spec and its tickets|against the spec and every ticket")),
        search=r"every ticket|each of its tickets|closes the spec",
        branches=(
            ("whole spec", (
                Clause(WHOLE, "Each subagent runs only its ticket's focused tests."),
                Clause(WHOLE, "On each committed integration head, run the union of all tickets' "
                              "Verification commands, each distinct command once."),
                Clause(CLOSURE, "It closes the spec and its tickets, with a `Closes` line for each."),
                Clause(WHOLE, "Their work merges onto one integration branch"),
                Clause(WHOLE, "and only that branch is pushed."),
            )),
            ("one ticket", (Clause(REVIEW_STEPS, "Verify the ticket on the pinned head."),)),
        ),
    ),
    "13": PolicyRow(
        "13",
        home=(Clause(DELIVERY, "A ticket whose body carries the exact line `Delivery: results comment, no PR` "
                              "is a results-comment ticket."),
              Clause(DELIVERY, "habit approves this delivery by approving the ticket; "
                               "there is no separate label or approval record."),
              Clause(DELIVERY, "A Builder cannot choose this delivery: adding the line to a frozen ticket "
                               "requires habit's recorded agreement"),
              Clause(DELIVERY, "Completion requires passing Verification and every acceptance criterion met."),
              Clause(DELIVERY, "The work changes no tracked repository file, creates no branch and pushes nothing."),
              Clause(DELIVERY, "Working files stay in ignored local paths or on the tracker."),
              Clause(DELIVERY, 'If a repository change becomes necessary, stop and escalate as "the ticket must change"; '
                               'habit decides on a separate PR-delivered ticket.'),
              Clause(DELIVERY, "No tier, review, evidence comment, Merge summary or after-merge step applies"),
              Clause(RESULTS, "On completion, post one English results comment answering each acceptance criterion"),
              Clause(RESULTS, "Then close the ticket as completed")),
        pointers=(Clause(BLOCKING, "[Completion and blockers](#completion-and-blockers)"),
                  Clause(RESULTS, RESULT_LINK), Clause(PLANNER_TICKETS, RESULT_LINK),
                  Clause(COMPLETION, "check [Results-comment delivery](#results-comment-delivery) "
                                     "and the Builder's completion comment and closure.")),
        red=(Clause(BLOCKING, r"PR-delivered ticket has merged|results-comment ticket .* is closed as completed"
                              r"|builder.md`, Results-comment tickets"),
             Clause(AFTER, r"That merge is the completion record"),
             Clause(RESULTS, r"Delivery: results comment, no PR|Completion requires passing Verification"
                             r"|changes no tracked repository file|No tier, review")),
        search=r"results.comment|no PR|PR-delivered",
        branches=(
            ("absent declaration and direct request", (
                Clause(DELIVERY, "A ticket without the line follows the PR path."),
                Clause(DELIVERY, "Direct requests use the PR path."),
                Clause(topic("builder", "## A direct request"), "Build it as your ticket."),
                Clause(COMPLETION, PR_COMPLETION),
            )),
            ("all native blockers", (
                Clause(BLOCKING, "`gh issue view <n> --repo Habit130/tally --json parent,subIssues,blockedBy,blocking`."),
                Clause(COMPLETION, "A ticket is unblocked once every blocker under `blockedBy` is done."),
            )),
            ("merged closing PR", (
                Clause(COMPLETION, PR_COMPLETION),
                Clause(COMPLETION, "For a PR-delivered blocker, check the closing merge and apply "
                                   "[Product smoke](builder.md#product-smoke)."),
            )),
            ("PR closed without merge", (Clause(AFTER, "For a PR closed without merge, an unrelated event "
                                                       "or a mismatched identity, report the discrepancy and stop."),)),
            ("incomplete results", (Clause(DELIVERY, "Otherwise, leave the ticket open and stop for habit's decision."),
                                    Clause(RESULTS, "If it cannot complete, follow Escalations."))),
            ("wayfinder closure", (Clause(COMPLETION, "A wayfinder ticket is unblocked once every blocker is closed."),)),
        ),
    ),
    "14": PolicyRow(
        "14",
        home=(Clause(CLOSURE, "There is no spec-level acceptance."),),
        pointers=(Clause(PLANNER_SPECS, "For spec closure, see " + CLOSE_LINK),
                  Clause(RESULTS, "Then close the ticket as completed and follow " + CLOSE_LINK + " for its parent."),
                  Clause(WHOLE, "**One PR**: apply " + CLOSE_LINK)),
        red=(Clause(PLANNER_SPECS, r"close any spec still open|all its tickets are done"),
             Clause(RESULTS, r"last open sub-issue"), Clause(topic("builder"), r"There is no spec-level acceptance")),
        search=r"last open sub-issue|all its tickets are done|closes the spec",
        branches=(
            ("last results-comment ticket", (Clause(CLOSURE, "After the Builder closes a results-comment ticket, "
                                                    "it closes the spec if that ticket was its last open sub-issue."),)),
            ("whole-spec PR", (Clause(CLOSURE, "It closes the spec and its tickets, with a `Closes` line for each."),)),
            ("last individual PR", (Clause(CLOSURE, "For an individual ticket PR, the Builder adds `Closes #<spec>` "
                                            "only if the ticket is its spec's last open sub-issue."),)),
            ("spec still open after all tickets", (Clause(CLOSURE, "If a spec remains open once all its tickets "
                                                          "are done, the Planner closes it."),)),
        ),
    ),
    "15": PolicyRow(
        "15",
        home=(Clause(CHANGES, "A published ticket is frozen."),),
        pointers=(Clause(PLANNER_TICKETS, CHANGE_LINK), Clause(ESCALATIONS, CHANGE_LINK), Clause(WHOLE, CHANGE_LINK)),
        red=(Clause(PLANNER_TICKETS, r"once published it is frozen|habit agrees, and the ticket records both"),
             Clause(ESCALATIONS, r"A published ticket is frozen|Propose the change on the ticket")),
        search=r"frozen|recorded agreement|agreement is recorded",
        branches=(
            ("proposal enters the ticket", (Clause(CHANGES, "Propose the change on the ticket"),)),
            ("edit after recorded agreement", (Clause(CHANGES, "edit it only after habit's agreement is recorded there."),)),
        ),
    ),
}

# These individual witnesses in otherwise unchanged branches moved with their rules.
MOVED_SECTIONS = {
    topic("review", "## Evidence comment"): EVIDENCE,
    topic("planner", "## Running retro"): RETRO,
}
MOVED_CLAUSES = {
    Clause(RESULTS, "Direct requests use the PR path."): Clause(DELIVERY, "Direct requests use the PR path."),
    Clause(STEPS, "For a results-comment ticket, continue with Results-comment tickets above"):
        Clause(STEPS, "For a results-comment ticket, continue with Results-comment tickets below"),
}


def relocated_clause(clause):
    if clause.section in MOVED_SECTIONS:
        return Clause(MOVED_SECTIONS[clause.section], clause.text)
    return MOVED_CLAUSES.get(clause, clause)


# The two newly consolidated procedures travel with their existing rows 09 and 63.
EVIDENCE_ITEMS = (
    ("head", "the head's full SHA"),
    ("marks", "every session mark of every Builder session that pushed a commit to the PR, at every tier, "
              "kept on every head's update"),
    ("Verification", "each distinct Verification command and its result from the Builder's full run on this head"),
    ("pure Upgrade", "for a pure Upgrade, both facts in"),
    ("repair", "for a required check that passed after a repair on this head, the failed run, the repair "
               "and why it fixes that check's failure"),
    ("rerun", "each required check's rerun-only pass on this head, with the failed run and the cause's open "
              "issue, or an explicit statement that there were none"),
    ("self-verification", "the self-verification subagent's finding count, and how each finding was handled"),
    ("bot slots", "each bot slot's state on this head"),
    ("waivers", "and each waiver's link"),
    ("optional security review", "whether habit requested the optional Codex security review and what it posted"),
    ("before and after", "`pr`'s before-and-after evidence"),
)
RETRO_ITEMS = (
    ("level", "First structure, which removes the cause"),
    ("mechanical before prose", "Then a mechanical check: the gate, Merge watch, CI or a test. "
                                "Text comes last and says why neither higher level works."),
    ("proof", "names the past instance the check must fail on, and its ticket asks the delivery to show that failure"),
    ("proof outside the suite", "If the check cannot run on that instance in the committed suite, "
                                "demonstrate the failure outside the suite."),
    ("recurrence", "A bug class that recurs after its fix merged has a failed fix: propose the next level up."),
    ("deletion", "Propose deleting text whose mistake a check now prevents."),
    ("cost", "Each candidate states the CI time, files and fixtures it adds, the policy text it adds or removes, "
             "and whether it changes fixed content."),
    ("cap", "Recommend at most three new tickets per retro, and list the other candidates as not recommended, "
            "each with its reason."),
    ("report limit", "A retro reports events, never rates."),
    ("step scope", "Use steps 1 to 4 for a miss record. Step 3 also applies to a class retro."),
    ("step 1", "Read the record, the merged PR with its review threads, its evidence comment and Merge summary, "
               "and its ticket. Read session logs only when habit names them."),
    ("step 2", "Give habit the candidate lessons in Chinese, by severity, and post the English detail "
               "as a comment on the record."),
    ("default candidate", "A confirmed process miss for a review kind makes moving that check into the "
                          "governance gate the default candidate."),
    ("step 3", "habit picks. Ticket each pick into one home"),
    ("mechanical pick", "a mechanical rule decidable from the PR: a governance gate check, or the repository's own CI"),
    ("judgment pick", "a review judgment: `AGENTS.md`'s Code Review Rules, with `review.md` saying how it applies"),
    ("role pick", "a role's behavior: that role file"),
    ("repository pick", "something repository-specific: `AGENTS.md`'s repository section or `build.md`, "
                        "through a medium ticket here"),
    ("fixed-content picks", "The first three are fixed content. Each such pick becomes an incoming issue in "
                            "`Habit130/agent-repo-governance`, quoting habit's decision."),
    ("source issue", "For a retro on a miss record, link that record. For a class retro, link its class retro issue."),
    ("step 4", "Close the record, quoting habit's decision."),
)


def moved_procedure(row, home, former_file, pointers, items):
    branches = tuple((name, (Clause(home, text),)) for name, text in items)
    old_statements = tuple(Clause(former_file, re.escape(text)) for _, text in items)
    return row._replace(home=row.home + (Clause(home, items[0][1]),),
                        pointers=row.pointers + pointers, red=row.red + old_statements,
                        branches=row.branches + branches)



STATE = topic("triage-labels", "## State roles")
READY = topic("triage-labels", "## `ready-for-agent`")


def spec_labels(row):
    return row._replace(
        home=row.home + (Clause(STATE, "The following issues carry only a category label:"),),
        pointers=(Clause(READY, "For spec labels, see [State roles](#state-roles). "
                                "For the dispatch unit, see `planner.md`, Specs."),
                  Clause(topic("issue-tracker", "## Tickets"), "For the dispatch unit, see `planner.md`, Specs. "
                         "For spec labels, see [State roles](triage-labels.md#state-roles)."),
                  Clause(PLANNER_SPECS, "[State roles](triage-labels.md#state-roles)")),
        red=row.red + (Clause(PLANNER_SPECS, r"remove `ready-for-agent`|it keeps the label"),
                       Clause(topic("triage-labels"), r"Every triaged issue carries exactly")),
        branches=(
            ("separate tickets", (Clause(STATE, "Specs split into tickets lose `ready-for-agent`."),
                                  Clause(PLANNER_SPECS, "After `to-tickets`, dispatch only the tickets."))),
            ("approved whole spec", (Clause(STATE, "A spec approved for whole-spec delivery keeps `ready-for-agent`; "
                                            "its tickets never take it."),
                                     Clause(PLANNER_SPECS, "Dispatch a spec approved for whole-spec delivery as one entry."))),
            ("planning and observation", (Clause(STATE, "Planning issues and issues waiting for an observation."),)),
            ("parked", (Clause(STATE, "Parked tickets: remove `ready-for-agent` and leave a comment "
                               "stating what would resume them."),)),
            ("other triaged issues", (Clause(STATE, "Every other triaged issue carries exactly one category role "
                                             "and one state role."),)),
        ),
    )


def from_version_seven(original):
    """Keep the released row in its inventory position and select the new home by version."""
    def for_version(version):
        if version < 7:
            return original
        if original.number == "10":
            return spec_labels(original)
        if original.number == "70":
            return original._replace(home=tuple(
                Clause(READY, "It marks a ticket or whole spec that habit approved for dispatch. "
                              "It authorizes nothing by itself.") if item.section == READY else item
                for item in original.home
            ))
        if original.number in TICKET_ROWS:
            return TICKET_ROWS[original.number]
        row = original._replace(branches=tuple(
            (name, tuple(relocated_clause(clause) for clause in clauses))
            for name, clauses in original.branches
        ))
        if row.number in {"08", "09", "17", "24", "32", "34", "40", "48", "66"}:
            row = summary_relocations(row)
        if row.number == "09":
            return moved_procedure(row, EVIDENCE, topic("review"), (
                Clause(STEPS, "[Evidence comment](#evidence-comment)"),
                Clause(topic("review", "## Minimum reviews"), "comment](builder.md#evidence-comment)"),
            ), EVIDENCE_ITEMS)
        if row.number == "63":
            return moved_procedure(row, RETRO, topic("planner"), (
                Clause(topic("planner", "## Misses"), "read [Class retro](class-retro.md) first"),
                Clause(topic("class-retro", "## Class retro steps"), "[Running retro](#running-retro), step 3"),
            ), RETRO_ITEMS)
        return row

    return for_version
