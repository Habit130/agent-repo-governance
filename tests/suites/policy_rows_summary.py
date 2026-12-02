"""Version 7 relocations for #389, including all branches of the pre-split rows."""

import re

from merge_summary_conditions import CONDITIONS
from policy_text import Clause, PolicyRow, Section


REVIEW = "docs/agents/review.md"
SUMMARY = "docs/agents/merge-summary.md"
SOURCE = Section(REVIEW)
WRITER = Section(REVIEW, "## Merge summary")

# Each replacement is a pointer whose context changed when the four sections moved.
POINTERS = (
    ("in Rerun-only passes", "in [Rerun-only passes](review.md#rerun-only-passes)"),
    ("(Review bots)", "([Review bots](review.md#review-bots))"),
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


def moved_summary_rows():
    for title, conditions in CONDITIONS.items():
        home = Section(SUMMARY, "## " + title)
        yield PolicyRow(
            "389/" + title,
            home=(Clause(home, home.heading),),
            pointers=(Clause(WRITER, "Before writing, read [Merge summary](merge-summary.md)."),),
            red=tuple(Clause(SOURCE, re.escape(text)) for _, text in conditions),
            search=title,
            branches=tuple((name, (Clause(home, moved_text(text)),)) for name, text in conditions),
        )
