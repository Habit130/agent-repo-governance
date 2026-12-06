"""Version 7 relocations for #389, including all branches of the pre-split rows."""

import re

import support
from govlib import store
from merge_summary_conditions import CONDITIONS
from merge_summary_wording import SUMMARY_WORDING
from policy_text import Clause, PolicyRow, Section


REVIEW = "docs/agents/review.md"
SUMMARY = "docs/agents/merge-summary.md"
WRITER = Section(REVIEW, "## Merge summary")

# Each replacement is a pointer whose context changed when the four sections moved.
POINTERS = (
    ("in Rerun-only passes", "in [Rerun-only passes](review.md#rerun-only-passes)"),
    ("(Review bots)", "([Review bots](review-bots.md))"),
    ("(`builder.md`, After merge)", "([After merge](after-merge.md))"),
    ("(Waivers)", "([Waivers](review.md#waivers))"),
    ("follow Rounds", "follow [Rounds](review.md#rounds)"),
    ("(Minimum reviews)", "([Minimum reviews](review.md#minimum-reviews))"),
    ("[Waivers](#waivers)", "[Waivers](review.md#waivers)"),
    ("follow Waivers", "follow [Waivers](review.md#waivers)"),
    ("applying The tier", "applying [The tier](review.md#the-tier)"),
)


def moved_text(text):
    for before, after in POINTERS:
        text = text.replace(before, after)
    return text


def relocate(clause):
    section, text = clause
    for title in CONDITIONS:
        if section == Section(REVIEW, "### " + title):
            return Clause(Section(SUMMARY, "## " + title), moved_text(text))
    # External pointers already witnessed in the condition table.
    for old, new in (
        ("[Checks first](#checks-first)", "[Checks first](merge-summary.md#checks-first)"),
        ("[The merge handoff](#the-merge-handoff)", "[The merge handoff](merge-summary.md#the-merge-handoff)"),
        ("`review.md`, The merge handoff", "`merge-summary.md`, The merge handoff"),
        ("The writer selected in Merge summary runs the checks,",
         "For the writer, see [Merge summary](#merge-summary). Before writing, read [Merge summary](merge-summary.md)"),
    ):
        text = text.replace(old, new)
    return Clause(section, text)


def summary_relocations(row):
    def move(clauses):
        return tuple(relocate(clause) for clause in clauses)
    return row._replace(home=move(row.home), pointers=move(row.pointers), red=move(row.red),
                        branches=tuple((label, move(clauses)) for label, clauses in row.branches))


def topic(file, heading):
    return Section("docs/agents/" + file + ".md", heading)


READ_FIRST = (
    Clause(WRITER, "Before writing, read [Merge summary](merge-summary.md)."),
    Clause(topic("builder", "## Steps"), "If selected, first read [Merge summary](merge-summary.md)."),
    Clause(topic("reviewer", "## Outputs"), "First read [Merge summary](merge-summary.md)."),
    Clause(topic("planner", "## The docs PR"), "first read [Merge summary](merge-summary.md)."),
)
WATCH = Section(".github/governance/merge_watch.py")
PROCEDURE_POINTERS = {
    "Checks first": (
        Clause(topic("review", "## Minimum reviews"), "[Checks first](merge-summary.md#checks-first), item 2"),
        Clause(topic("reviewer", "## Outputs"), "[Checks first](merge-summary.md#checks-first)"),
    ),
    "On the PR": (
        Clause(Section("docs/agents/review-bots.md", "# Review bots"), "[On the PR](merge-summary.md#on-the-pr)"),
        Clause(topic("reviewer", "## Steps"), "decision under `merge-summary.md`, On the PR."),
        Clause(topic("builder", "## Evidence comment"), "[Merge summary’s words](merge-summary.md#on-the-pr)"),
        Clause(topic("issue-tracker", "### Format"), "[Merge summary kind](merge-summary.md#on-the-pr)"),
        Clause(Section(".github/PULL_REQUEST_TEMPLATE.md"), "[Merge summary](../docs/agents/merge-summary.md#on-the-pr)"),
        Clause(WATCH, "For an unused low slot, see `docs/agents/merge-summary.md`, On the PR."),
        Clause(WATCH, "encode the result under `docs/agents/merge-summary.md`, On the PR."),
        Clause(WATCH, "The Merge summary header (docs/agents/merge-summary.md, On the PR)."),
    ),
    "In the terminal": (),
    "The merge handoff": (
        Clause(topic("review", "## Waivers"), "[The merge handoff](merge-summary.md#the-merge-handoff)"),
        Clause(topic("reviewer", "## Outputs"), "[The merge handoff](merge-summary.md#the-merge-handoff)"),
        Clause(topic("handoff", "## A final handoff"), "[The merge handoff](merge-summary.md#the-merge-handoff)"),
        Clause(topic("handoff", "## Only the Planner arranges what comes next"), "`merge-summary.md`, The merge handoff, item 3"),
        Clause(topic("handoff", "## A final handoff"), "Give habit the pinned command from item 1"),
    ),
}


# The protection command now owns these branches. Keep the row-to-fact mapping here.
# The stand-in audit and branch_rules_recording also exercise the command and its remedies.
AUDIT = Section(".github/governance/branch_rules.py")
OWNER = Section(".github/governance/owner.sh")
GATE = Section(".github/governance/gate.py")
PROTECTION_FACTS = {
    "Gate protections and Actions publisher": (
        Clause(AUDIT, 'GATE_TYPES = ("deletion", "non_fast_forward", "pull_request", "required_status_checks")'),
        Clause(AUDIT, 'all(type(p) is int and p == ACTIONS_APP for p in publishers)'),
        Clause(GATE, 'CHECK = "governance-gate"'), Clause(GATE, "ACTIONS_APP = 15368")),
    "Merge update restriction": (Clause(AUDIT, 'check_ruleset("Merge", ("update",)'),),
    "Bypass capability and visible actor lists": (
        Clause(AUDIT, 'return decision == "never" and actors_match'),
        Clause(AUDIT, "== EXPECTED_BYPASS_ACTORS[name]")),
    "Confirmed default-branch checks": (
        Clause(AUDIT, "confirmed_checks = read_confirmed_checks(path, branch, private)"),
        Clause(AUDIT, 'parse_record(data)["confirmed"]["required_checks"]')),
    "Product check publisher and owner rerun": (
        Clause(AUDIT, "if name not in contexts"), Clause(OWNER, 'checks.append({"context": name})')),
    "Disabled ruleset": (Clause(AUDIT, "have habit re-enable the ruleset"),),
    "Name occupied by tag, push or repository ruleset": (
        Clause(AUDIT, 'OTHER_TARGETS = ("tag", "push", "repository")'),
        Clause(AUDIT, "have habit rename the conflicting ruleset")),
    "Scope excludes default branch": (Clause(AUDIT, "have habit correct its scope or rename it before"),),
    "Absent ruleset, missing rule or confirmed check, wrong gate publisher": (
        Clause(AUDIT, 'RERUN = REMEDY + "have habit rerun the owner script"'),
        Clause(AUDIT, '"%s ruleset missing%s" % (name, RERUN)'),
        Clause(AUDIT, '"%s missing %s%s" % (label, ", ".join(missing), RERUN)'),
        Clause(AUDIT, '"%s missing confirmed required check: %s%s" % (label, name, RERUN)'),
        Clause(AUDIT, '"; expected %s@%d%s" % (GATE_CONTEXT, ACTIONS_APP, RERUN)')),
    "Bypass mismatch": (Clause(AUDIT, "confirm this command runs as the agent account, then have habit rerun the owner script"),),
    "Hidden actor membership and owner-only verification": (
        Clause(AUDIT, "Full bypass_actors membership is hidden from non-admins and verified by the owner script."),
        Clause(OWNER, "can_approve_pull_request_reviews"), Clause(OWNER, "secret_scanning_push_protection"),
        Clause(OWNER, "actions_can_run(")),
    "Unreadable response": (Clause(AUDIT, 'RETRY = REMEDY + "check agent access and retry"'),),
    "Private rules refused for lack of Pro": (
        Clause(AUDIT, 'if private and "(HTTP 403)" in result.stderr and PRO_REFUSAL in result.stderr:'),
        Clause(AUDIT, 'have habit renew student verification or make the repository " "public')),
}


# In v8 the same rule witnesses all three PR histories in the condition inventory.
V8_COMMON_HANDOFF = "For every non-Initialize PR, follow the receipt procedure below."
PR_HISTORIES = ("PR kept open across Upgrade or policy change", "Uncertain applicability", "Unaffected PR")


def summary_branches(title, home, conditions, version):
    for name, old in conditions:
        if title == "Checks first" and name in PROTECTION_FACTS:
            yield name, PROTECTION_FACTS[name]
            continue
        wording = SUMMARY_WORDING.get((title, name), moved_text(old))
        if version >= 8 and title == "The merge handoff" and name in PR_HISTORIES:
            wording = V8_COMMON_HANDOFF
        if version >= 8 and (title, name) == ("On the PR", "Waived declaration only for an eligible required review"):
            wording = "Use `waived` only for [eligible required reviews](review.md#waivers)."
        texts = (wording,) if isinstance(wording, str) else wording
        yield name, tuple(Clause(home, text) for text in texts)


def moved_summary_rows(version):
    manifest = store.Store(support.REAL_STORE).manifest(version)
    other_files = [Section(entry["path"]) for entry in manifest["templates"] if entry["path"] != SUMMARY]
    names = {(title, name) for title, conditions in CONDITIONS.items() for name, _ in conditions}
    stale = set(SUMMARY_WORDING) | {("Checks first", name) for name in PROTECTION_FACTS}
    if stale - names:
        raise AssertionError(f"Unknown Merge summary conditions: {sorted(stale - names)}")
    for title, conditions in CONDITIONS.items():
        home = Section(SUMMARY, "## " + title)
        branches = tuple(summary_branches(title, home, conditions, version))
        current = {clause.text for _, clauses in branches for clause in clauses if clause.section == home}
        previous = {form for _, text in conditions for form in (text, moved_text(text))}
        if version >= 8 and title == "The merge handoff":
            previous.update(SUMMARY_WORDING[title, name] for name in PR_HISTORIES)
        red = [Clause(place, re.escape(text)) for place in other_files for text in sorted(previous | current)]
        # Old unqualified pointers and retired examples must leave the summary. A former
        # phrase may still be part of an active condition, including one in another section.
        for old in sorted(previous - current):
            if not any(old in text for text in current):
                red.append(Clause(Section(SUMMARY), re.escape(old)))
        for text in sorted(current):
            red.append(Clause(Section(SUMMARY), re.escape(text) + ".*?" + re.escape(text)))
        yield PolicyRow("389/" + title, home=(Clause(home, home.heading),),
                        pointers=READ_FIRST + PROCEDURE_POINTERS[title], red=tuple(red),
                        search=title, branches=branches)
