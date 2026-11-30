"""Version 7's policy checks at the rendered-text seam."""

from materialized_version_support import VersionThreeRendered, flat


class VersionSevenWaiverPolicy(VersionThreeRendered):
    VERSION = 7

    def test_merge_watch_waiver_eligibility(self):
        review = self.text("docs/agents/review.md")
        waivers = review.split("\n## Waivers\n", 1)[1].split("\n## Exceptions\n", 1)[0]
        self.assertIn(
            "Merge watch checks each review waiver's author, head, item and tier eligibility after the merge.",
            flat(waivers),
        )

    def test_the_summary_reserves_waived_for_eligible_required_reviews(self):
        review = self.text("docs/agents/review.md")
        summary = review.split("\n### On the PR\n", 1)[1].split("\n### In the terminal\n", 1)[0]
        self.assertIn(
            "Use `waived` only for a required review that habit may waive under [Waivers](#waivers).",
            flat(summary),
        )
