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

    def test_builder_prepush_deduplication_and_postpush_ci_gate(self):
        builder = flat(self.text("docs/agents/builder.md"))
        for phrase in (
            "declares required PR CI covers a command, run only focused tests for the change "
            "locally before pushing (step 8)",
            "every other Verification command runs locally before pushing",
            "wait for every covering required PR CI check to pass cleanly on the exact head",
            "zero unrepaired rerun-only passes; rerun-only = non-covering, run locally",
            "repair red CI first",
            "Before Reviewer handoff or a low-tier Merge summary",
            "main Builder follows `builder.md`, step 6 per integration head (union of tickets' Verification, deduplicated)",
            "update evidence with green covering links",
            "covering CI per `builder.md`, step 8 wait first",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, builder)
        build = flat(self.text("docs/agents/build.md"))
        self.assertIn("only commands so declared covered may skip a local pre-push rerun", build)
        self.assertIn("when in doubt about the commit difference, keep the command local", build)
        self.assertIn("`merge_commit` means PR CI tests GitHub's synthetic merge commit and covers the "
                      "unit and integration commands that job runs on that commit, but no exact-head or "
                      "merge-base-sensitive command (such checks stay local);", build)
        self.assertNotIn("covers no exact-head Verification command", build)

    def test_tiered_self_verification_modes_preserve_clear_at_every_tier(self):
        builder = flat(self.text("docs/agents/builder.md"))
        for phrase in (
            "whole-spec first pushes (any tier) and low first pushes: fresh no-history subagent",
            "medium and high PRs and every round 2+ repair or sync push make an explicit autonomous "
            "committed-diff self-check against acceptance criteria, authorized scope, sensitive paths and risk tier",
            "voluntary no-history subagent permitted for large/complex diffs",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, builder)
        self.assertNotIn("Once green, run a subagent", builder)
        review = self.text("docs/agents/review.md")
        minimum = flat(Section("docs/agents/review.md", "## Minimum reviews").read(review))
        self.assertIn("mandatory subagent (low first, whole-spec first at any tier)", minimum)
        self.assertIn("`self-verification=clear` at every tier regardless of mode", minimum)
        subagents = flat(Section("docs/agents/review.md", "## Subagents with no conversation context").read(review))
        self.assertIn("for self-verification only where `builder.md`, step 6 requires one", subagents)
        summary = self.text("docs/agents/merge-summary.md")
        self.assertIn("`self-verification`, `bot-1`, `reviewer`, `security`", summary)
        self.assertIn("Self-verification, Reviewer and security take `clear` or `waived`", summary)

    def test_evidence_comment_and_reviewer_check_record_mode_results_and_covering_ci(self):
        builder = self.text("docs/agents/builder.md")
        evidence = flat(Section("docs/agents/builder.md", "## Evidence comment").read(builder))
        for phrase in (
            "self-verification mode (`autonomous`/`subagent`), finding count/dispositions, "
            "each acceptance criterion's result;",
            "plus green covering CI links when deduplication applies)",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, evidence)
        reviewer = flat(self.text("docs/agents/reviewer.md"))
        self.assertIn("green covering runs beside the evidence comment's local results", reviewer)

    def test_reviewer_comment_review_uses_json_input(self):
        reviewer = flat(self.text("docs/agents/reviewer.md"))
        for phrase in (
            "submit with `gh api repos/{owner}/{repo}/pulls/<n>/reviews --input <json-file>`",
            "`commit_id=<head>`, `event=COMMENT`",
            "never `-f body=@<path>`",
        ):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, reviewer)
        outputs = flat(Section("docs/agents/reviewer.md", "## Outputs").read(self.text("docs/agents/reviewer.md")))
        self.assertIn("body opens with Important, Nit, Pre-existing counts", outputs)
        self.assertIn("own session marks at medium/high", outputs)
        # Past-instance proof: frozen version 9 still invites the field-flag footgun.
        frozen = os.path.join(support.REAL_STORE, "9", "templates", "docs/agents/reviewer.md")
        with open(frozen) as handle:
            frozen_text = handle.read()
        self.assertNotIn("--input <json-file>", frozen_text)
        self.assertIn("`gh api repos/{owner}/{repo}/pulls/<n>/reviews` with `commit_id=<head>`", frozen_text)

    def test_tiered_wording_assertions_reject_the_frozen_v9_wording(self):
        # Past-instance proof: the universal mandates the assertions above forbid are
        # present verbatim in frozen version 9, so they discriminate.
        for path, phrase in (
            ("docs/agents/builder.md", "Once green, run a subagent"),
            ("docs/agents/builder.md", "run full Verification on committed head"),
            ("docs/agents/builder.md", "each distinct Verification command and result from full run on head;"),
            ("docs/agents/build.md", "covers no exact-head Verification command"),
        ):
            with self.subTest(path=path, phrase=phrase):
                candidate = os.path.join(support.REAL_STORE, "9", "templates", path)
                with open(candidate) as handle:
                    self.assertIn(phrase, handle.read())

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
