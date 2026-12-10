"""Version 9 rules as read by a governed repository, kept for every later version."""

import os
import re

import materialized
import support
from govlib import render, store
from materialized_version_support import VersionThreeRendered
from policy_text import Section

# A number written `#n`. Unless `owner/repository` comes right before it, in a governed repository
# it links to that repository's own issue, never to Habit130/agent-repo-governance.
NUMBER = re.compile(r"(?<!&)#\d+\b")
QUALIFIED = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+\Z")
# The start-instruction grammar (`AGENTS.md`, How to start), whose examples show a bare number.
START_INSTRUCTION = re.compile(r"^\s*Role: [A-Za-z]+\. (?:Ticket|Spec|Map): (#\d+)\.")


def bare_numbers(text):
    """[(line number, `#n`)] for every bare issue number outside a start-instruction example."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        example = START_INSTRUCTION.match(line)
        allowed = example.span(1) if example else None
        found += [(number, match.group(0)) for match in NUMBER.finditer(line)
                  if match.span() != allowed and not QUALIFIED.search(line, 0, match.start())]
    return found


class VersionNineForeignReferences(support.TempDirCase):
    """Issue #463: no rendered template from version 9 on cites this repository's issues by bare number."""

    FIRST = 9

    def test_the_detector_flags_only_bare_numbers(self):
        cases = {
            "the target is #41 §7's three rulesets": [(1, "#41")],
            '"""#41 §7\'s three rulesets"""': [(1, "#41")],
            "(#44) and `#45`": [(1, "#44"), (1, "#45")],
            "spec Habit130/agent-repo-governance#41 §7": [],
            "PR#41, tally#41 and agent-repo-governance#41": [(1, "#41"), (1, "#41"), (1, "#41")],
            "Habit130/agent-repo-governance names #41 later on the line": [(1, "#41")],
            "https://github.com/Habit130/agent-repo-governance/issues/41#issuecomment-1": [],
            "Role: Builder. Ticket: #<n>. Skills: tdd.": [],
            "  Role: Builder. Spec: #322. Skills: tdd, research, writing-for-agents.": [],
            "  Role: Builder. Spec: #322. Skills: tdd, see #44.": [(1, "#44")],
            "Prose about Spec: #322. outside a start instruction": [(1, "#322")],
            "&#8212; # heading #section": [],
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(bare_numbers(text), expected)

    def test_rendered_templates_cite_no_bare_issue_number(self):
        templates = store.Store(support.REAL_STORE)
        versions = [version for version in templates.versions() if version >= self.FIRST]
        self.assertTrue(versions, "the store holds no version from %d" % self.FIRST)
        confirmed = dict(materialized.tally_fixture()["confirmed"], review_bots=["codex", "copilot"])
        for version in versions:
            dest = self.path("rendered-%d" % version)
            render.render(templates, dest, "Habit130/tally", "main", confirmed, version, allow_unreleased=True)
            paths = [entry["path"] for entry in templates.manifest(version)["templates"]]
            self.assertIn(".github/governance/owner.sh", paths)
            for path in paths:
                with self.subTest(version=version, path=path):
                    self.assertEqual(bare_numbers(support.read_text(os.path.join(dest, path))), [])


class VersionNineOptionalReviewBots(VersionThreeRendered):
    """Version 9's review ladder as a governed repository reads it: Reviewer from medium, bots optional."""

    VERSION = 9

    def test_minimum_reviews_require_reviewer_from_medium_without_a_bot_slot(self):
        review = self.text("docs/agents/review.md")
        minimum = Section("docs/agents/review.md", "## Minimum reviews").read(review)
        self.assertNotIn("| Bot slot |", minimum)
        self.assertIn("| Reviewer | — | Required; same vendor as Builder allowed. | "
                      "Required. Use a vendor different from every pushing Builder's, per Session marks. |", minimum)
        self.assertIn("Every review run on the head binds, including an optional review bot's when one runs.", minimum)
        self.assertNotIn("substitute", minimum)

    def test_waivers_drop_bot_1_and_extend_reviewer_to_medium(self):
        waivers = Section("docs/agents/review.md", "## Waivers").read(self.text("docs/agents/review.md"))
        self.assertIn("| `reviewer` | Medium and high. |", waivers)
        self.assertNotIn("`bot-1` |", waivers)
        self.assertNotIn("Copilot condition", waivers)
        self.assertIn("| `security` | High with `Security review applies: yes`. |", waivers)

    def test_rejecting_an_optional_bot_raises_low_only_to_medium(self):
        tier = Section("docs/agents/review.md", "## The tier").read(self.text("docs/agents/review.md"))
        self.assertIn("| Reject an optional bot's Important at low | Builder first raises the PR to medium, "
                      "bringing in an independent Reviewer. |", tier)
        self.assertIn("| Reject an optional bot's Important at medium or high | The tier's Reviewer adjudicates "
                      "the rejection; no tier raise is needed. |", tier)
        self.assertNotIn("raises the PR to high", tier)

    def test_nits_never_hold_any_tier(self):
        review = self.text("docs/agents/review.md")
        self.assertIn("| Nit | Optional at every tier. Nits never block merge or hold the Merge summary. |", review)
        summary = self.text("docs/agents/merge-summary.md")
        self.assertIn("match every open Important finding", summary)
        self.assertIn("Nits are advisory: they never hold the report or pinned command", summary)
        self.assertNotIn("including Nits, to the Builder's actual GitHub answer", summary)
        after = self.text("docs/agents/after-merge.md")
        self.assertNotIn("Nits included even if", after)

    def test_review_bots_are_optional_guidance_only(self):
        bots = self.text("docs/agents/review-bots.md")
        self.assertIn("Review bots are optional at every tier:", bots)
        self.assertIn("no tier requires a bot", bots)
        for retired in ("bot-1", "No bot left at medium", "No bot left at high", "substitutes",
                        "Never the only judge", "additional Reviewer"):
            self.assertNotIn(retired, bots)
        self.assertIn("- **Name**: `codex`. **Wait**: 30 minutes.", bots)
        self.assertIn("- **Name**: `copilot`. **Wait**: 15 minutes.", bots)

    def test_roles_hand_over_to_the_required_reviewer_without_a_bot_slot(self):
        builder = self.text("docs/agents/builder.md")
        self.assertNotIn("fill bot slot", builder)
        self.assertNotIn("exhausted bot slot", builder)
        self.assertIn("At medium and high, give The Reviewer handoff", builder)
        reviewer = self.text("docs/agents/reviewer.md")
        self.assertNotIn("Check the bot slot", reviewer)
        self.assertNotIn("Exhausted bot slot", reviewer)
        agents = self.text("AGENTS.md")
        self.assertIn("- **Reviewer**: medium and high. Separate context;", agents)
        self.assertNotIn("- **Reviewer**: medium and high (`review-bots.md`).", agents)
        self.assertNotIn("medium as bot substitute", agents)

    def test_merge_summary_declares_only_optional_bots_that_ran(self):
        summary = self.text("docs/agents/merge-summary.md")
        self.assertNotIn("Medium substitution only", summary)
        self.assertNotIn("habit waived the required slot", summary)
        self.assertIn("| No optional bot ran | Omit `bot-1`. |", summary)
        self.assertIn("| Builder at medium, Reviewer waived | Name each optional bot that reviewed, "
                      "or state that none ran. |", summary)
