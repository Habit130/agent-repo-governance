"""Version 9 replacements for condition rows whose rule the v9 ladder retired or changed."""

from policy_text import Clause, PolicyRow, Section

BOTS = Section("docs/agents/review-bots.md", "# Review bots")
REVIEW_STEPS = Section("docs/agents/reviewer.md", "## Steps")
REVIEW_ESCALATE = Section("docs/agents/reviewer.md", "## Escalations")


def from_version_nine(entry, v9_row):
    """Keep the released row in its inventory position and select the v9 row from version 9."""
    def for_version(version):
        if version >= 9:
            return v9_row
        return entry(version) if callable(entry) else entry

    return for_version


# Row 30 kept the exhausted-bot escalation. From version 9 an unavailable bot needs no
# waiver, substitution or escalation: the required Reviewer simply proceeds.
V9_ROW_30 = PolicyRow(
    "30",
    home=(Clause(BOTS, "**No bot available**: nothing to waive or escalate, and bot quota never blocks a tier. "
                       "The required Reviewer proceeds either way."),),
    pointers=(),
    red=(Clause(REVIEW_ESCALATE, r"at high the bot slot has no enabled bot left"),
         Clause(BOTS, r"No bot left at (medium|high)|waits or waives the slot|Reviewer substitutes")),
    search=r"nothing to waive or escalate|bot quota never blocks",
    branches=(
        ("judge optional bot answers", (Clause(
            REVIEW_STEPS, "If an optional bot completed on the head, judge Builder answers to its findings "
                          "([Review bots](review-bots.md))."),)),
        ("no bot required", (Clause(
            BOTS, "Review bots are optional at every tier: no tier requires a bot."),)),
    ),
)
