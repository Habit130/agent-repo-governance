"""Version 10 task-contract tickets, Builder autonomy, and optional-bot wording parity."""

import json
import os
import sys

import support

sys.path.insert(0, os.path.join(support.REPO, "skill-copies", "scripts"))
import copylib  # noqa: E402
from govlib import store
from materialized_version_support import VersionThreeRendered, flat
from policy_text import Section


class VersionTenTaskContract(VersionThreeRendered):
    """Draft version 10 as a governed repository reads it: contract-only tickets, no
    mandatory session-called skill lists, Builder autonomy, and completion-only
    optional-bot declaration."""

    VERSION = 10

    def test_planner_tickets_are_contract_only_and_low_is_redefined(self):
        planner = self.text("docs/agents/planner.md")
        tickets = flat(Section("docs/agents/planner.md", "## Tickets").read(planner))
        for phrase in (
            "goal, authorized scope and non-goals",
            "verifiable acceptance criteria",
            "diff-invisible constraints",
            "implementation steps, and session-called skill prescriptions",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, tickets)
        self.assertNotIn("**Skills**:", tickets)
        difficulty = flat(Section("docs/agents/planner.md", "## Difficulty").read(planner))
        self.assertIn("| low | Narrow, unambiguous scope with no design trade-off; "
                      "a deterministic command or exact comparison confirms |", difficulty)

    def test_no_implement_spec_requirement_or_mandatory_skills_lists(self):
        for path in ("AGENTS.md", "docs/agents/planner.md", "docs/agents/builder.md",
                     "docs/agents/reviewer.md"):
            with self.subTest(path=path):
                text = self.text(path)
                self.assertNotIn("implement-spec", text)
                self.assertNotIn("Skills:", text)
        manifest = store.Store(support.REAL_STORE).manifest(10)
        self.assertNotIn("implement-spec", manifest["relied_on_skills"])
        agents = self.text("AGENTS.md")
        self.assertIn("Role: Builder. Ticket: #<n>.", agents)
        self.assertIn("Role: Builder. Spec: #322.", agents)
        builder = self.text("docs/agents/builder.md")
        self.assertIn("`Role: Builder. Spec: #<n>.`", builder)
        self.assertIn("- habit invokes: none", builder)

    def test_implement_spec_stays_in_the_machine_skill_set_for_lagging_repositories(self):
        released = store.Store(support.REAL_STORE).manifest(9)
        self.assertIn("implement-spec", released["relied_on_skills"])
        self.assertIn("implement-spec", copylib.relied_on())
        copy_skill = os.path.join(support.REPO, "skill-copies", "skills", "implement-spec", "SKILL.md")
        self.assertTrue(os.path.isfile(copy_skill), copy_skill)
        with open(os.path.join(support.REPO, "skill-copies", "provenance.json")) as handle:
            provenance = json.load(handle)
        self.assertIn("implement-spec", [entry["name"] for entry in provenance["copies"]])

    def test_builder_autonomy_preserves_the_hard_boundaries(self):
        agents = flat(self.text("AGENTS.md"))
        builder = flat(self.text("docs/agents/builder.md"))
        for text in (agents, builder):
            with self.subTest(text=text[:40]):
                self.assertIn("committed governance beats conflicting skill text", text)
                self.assertIn("absent optional session-called skill does not halt", text)
        self.assertIn("Builder chooses session-called skills within scope", agents)
        self.assertIn("choose installed session-called skills, sibling worktrees, and worker subagents autonomously", builder)
        self.assertIn("an absent optional session-called skill does not halt the session", builder)
        self.assertIn("uninvoked required user-invoked skill or missing hard dependency stops the session", agents)
        self.assertIn("Ticket edits need habit's recorded agreement", agents)
        self.assertIn("**Reviewer**: medium and high.", agents)
        summary = self.text("docs/agents/merge-summary.md")
        self.assertIn("exact-head", flat(summary))
        self.assertIn("--match-head-commit <sha>", summary)

    def test_optional_bot_wording_matches_completion_only_verification(self):
        bots = self.text("docs/agents/review-bots.md")
        self.assertNotIn("counted", bots)
        self.assertIn("Missing supported bots are disabled (never requested, retried, awaited, "
                      "or reported unavailable).", flat(bots))
        self.assertIn("regardless of its place in the enabled list", flat(bots))
        summary = self.text("docs/agents/merge-summary.md")
        checks = flat(Section("docs/agents/merge-summary.md", "## Checks first").read(summary))
        self.assertIn("verify the named provider's completion on this head.", checks)
        self.assertNotIn("position in the enabled list", summary)
        self.assertIn("| Any optional bot completed on this head with no open Important finding | "
                      "`clear(<bot>)` |", summary)
        self.assertNotIn("First enabled provider completed", summary)

    def test_parity_assertions_reject_the_frozen_v9_wording(self):
        # Past-instance proof: the contradicting phrases the parity test forbids are
        # present verbatim in frozen version 9, so the assertions above discriminate.
        for path, phrase in (
            ("docs/agents/review-bots.md", "awaited, counted, or reported unavailable"),
            ("docs/agents/merge-summary.md", "its position in the enabled list"),
            ("docs/agents/merge-summary.md", "First enabled provider completed"),
        ):
            with self.subTest(path=path, phrase=phrase):
                candidate = os.path.join(support.REAL_STORE, "9", "templates", path)
                with open(candidate) as handle:
                    self.assertIn(phrase, handle.read())
        # Version 9's manifest still relies on implement-spec.
        self.assertIn("implement-spec", store.Store(support.REAL_STORE).manifest(9)["relied_on_skills"])
