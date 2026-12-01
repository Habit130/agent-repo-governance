"""Version 7's policy checks at the rendered-text seam."""

from materialized_version_support import VersionThreeRendered, flat, level_two_section


class VersionSevenWaiverPolicy(VersionThreeRendered):
    VERSION = 7

    def waivers(self):
        path = "docs/agents/review.md"
        return flat(level_two_section(self.text(path), "## Waivers", path))

    def test_waivers_define_eligible_reviews_and_conditions(self):
        self.assertIn(
            "- `self-verification` at every tier. "
            "- `bot-1` at medium or high. At medium, a waiver for an exhausted bot slot names `bot-1`. "
            "- `reviewer` at high only. A change to fixed content or an instruction file keeps its "
            "Reviewer when Copilot is the head's only completed bot review. "
            "- `security` at high with `Security review applies: yes`.",
            self.waivers(),
        )

    def test_merge_watch_waiver_eligibility(self):
        self.assertIn(
            "Merge watch checks each review waiver's author, head, item and tier eligibility after the merge.",
            self.waivers(),
        )

    def test_the_summary_reserves_waived_for_eligible_required_reviews(self):
        review = self.text("docs/agents/review.md")
        summary = review.split("\n### On the PR\n", 1)[1].split("\n### In the terminal\n", 1)[0]
        self.assertIn(
            "Use `waived` only for a required review that habit may waive under [Waivers](#waivers).",
            flat(summary),
        )
