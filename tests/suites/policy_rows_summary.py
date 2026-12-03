"""Version 7 relocations for #389, including all branches of the pre-split rows."""

import re

import support
from govlib import store
from merge_summary_conditions import CONDITIONS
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
        Clause(topic("handoff", "## A final handoff"), "`merge-summary.md`, The merge handoff"),
        Clause(topic("handoff", "## Only the Planner arranges what comes next"), "`merge-summary.md`, The merge handoff, item 3"),
        Clause(topic("handoff", "## Examples"), "`merge-summary.md`, The merge handoff, item 1"),
    ),
}


def moved_summary_rows(version):
    # The manifest is the inventory: future topics are covered as soon as they exist.
    manifest = store.Store(support.REAL_STORE).manifest(version)
    other_files = [Section(entry["path"]) for entry in manifest["templates"] if entry["path"] != SUMMARY]
    for title, conditions in CONDITIONS.items():
        home = Section(SUMMARY, "## " + title)
        pointers = READ_FIRST + PROCEDURE_POINTERS[title]
        old_and_new = dict.fromkeys(form for _, text in conditions for form in (text, moved_text(text)))
        red = [Clause(place, re.escape(text)) for place in other_files for text in old_and_new]
        # Check the new file too: elsewhere in it, or twice inside its correct section.
        for _, old in conditions:
            new = moved_text(old)
            if new != old:
                red.append(Clause(Section(SUMMARY), re.escape(old)))
            red.append(Clause(Section(SUMMARY), re.escape(new) + ".*?" + re.escape(new)))
        yield PolicyRow(
            "389/" + title,
            home=(Clause(home, home.heading),),
            pointers=pointers,
            red=tuple(red),
            search=title,
            branches=tuple((name, (Clause(home, moved_text(text)),)) for name, text in conditions),
        )
