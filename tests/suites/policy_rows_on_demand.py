"""Version 7 homes for the two on-demand topics that ticket #406 moved out of the role files.

Released rows keep their version 6 homes. From version 7, each clause in a moved section
reads the new topic instead, each pointer reads its new wording, and the moved text must be
gone from the file it left.
"""

import re

from policy_text import Clause, Section


AFTER = "docs/agents/after-merge.md"
BOTS = "docs/agents/review-bots.md"

# Each section that moved, with the topic or topic section that now holds it.
SECTIONS = {
    Section("docs/agents/builder.md", "## After merge"): Section(AFTER, "# After merge"),
    Section("docs/agents/review.md", "## Review bots"): Section(BOTS, "# Review bots"),
    Section("docs/agents/review.md", "### The Codex review bot"): Section(BOTS, "## The Codex review bot"),
    Section("docs/agents/review.md", "### Copilot code review"): Section(BOTS, "## Copilot code review"),
}

# Each pointer whose wording changed with the move, the most specific first.
POINTERS = (
    ("follow `review.md`, Review bots, No bot left at high.", "follow `review-bots.md`, No bot left at high."),
    ("follow `review.md`, The Codex review bot, and record",
     "follow [The Codex review bot](review-bots.md#the-codex-review-bot), and record"),
    ("fill the bot slot under `review.md`, Review bots, on every head",
     "fill the bot slot under [Review bots](review-bots.md) on every head"),
    ("on this head under `review.md`, Review bots.", "on this head under [Review bots](review-bots.md)."),
    ("(`review.md`, Review bots)", "([Review bots](review-bots.md))"),
    ("[Review bots](#review-bots)", "[Review bots](review-bots.md)"),
    ("[Review bots](review.md#review-bots)", "[Review bots](review-bots.md)"),
    ("Apply the completion-difficulty rule in After merge.",
     "Apply the completion-difficulty rule in [After merge](after-merge.md)."),
    ("`builder.md`, After merge, for approval", "[After merge](after-merge.md) for approval"),
    ("(`builder.md`, After merge)", "([After merge](after-merge.md))"),
    ("[After merge, Product smoke](builder.md#product-smoke)", "[Product smoke](after-merge.md#product-smoke)"),
    ("[After merge, Product smoke](#product-smoke)", "[Product smoke](after-merge.md#product-smoke)"),
    ("[Product smoke](builder.md#product-smoke)", "[Product smoke](after-merge.md#product-smoke)"),
    # Local pointers in the moved text now name the file they stayed in.
    ("waits or waives the slot (Waivers).", "waits or waives the slot ([Waivers](review.md#waivers))."),
    ("[Waivers](#waivers)", "[Waivers](review.md#waivers)"),
    ("stays required (Security review).", "stays required ([Security review](review.md#security-review))."),
    ("follow Escalations, The ticket must change", "follow `builder.md`, Escalations, The ticket must change"),
)


def moved_text(text):
    for before, after in POINTERS:
        text = text.replace(before, after)
    return text


def relocate(clause, red):
    section = SECTIONS.get(clause.section, clause.section)
    # A red clause is a regex, written for the text it must not find; only its place moves.
    return Clause(section, clause.text if red else moved_text(clause.text))


def left_behind(clauses):
    """The moved statements, in their old and new wording, which the file they left must no longer hold."""
    for clause in clauses:
        if clause.section in SECTIONS:
            for text in dict.fromkeys((clause.text, moved_text(clause.text))):
                yield Clause(Section(clause.section.path), re.escape(text))


def on_demand_relocations(row):
    def move(clauses, red=False):
        return tuple(relocate(clause, red) for clause in clauses)

    moved = row.home + tuple(clause for _, clauses in row.branches for clause in clauses)
    return row._replace(
        home=move(row.home),
        pointers=move(row.pointers),
        red=move(row.red, red=True) + tuple(dict.fromkeys(left_behind(moved))),
        branches=tuple((label, move(clauses)) for label, clauses in row.branches),
    )


def moved_from_version_seven(entry):
    """Keep a row in its place and select its on-demand homes from version 7."""
    def for_version(version):
        row = entry(version) if callable(entry) else entry
        return on_demand_relocations(row) if version >= 7 else row

    return for_version
