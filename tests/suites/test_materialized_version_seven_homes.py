"""Version 7 reading order and shared rules at the rendered-text seam."""

import re

from materialized_version_support import VersionThreeRendered, flat
from policy_text import Section


class VersionSevenRuleHomes(VersionThreeRendered):
    VERSION = 7

    def section(self, file, title):
        path = "docs/agents/" + file + ".md"
        return flat(Section(path, title).read(self.text(path)))

    def test_ticket_and_spec_rules(self):
        rules = self.section("issue-tracker", "## Ticket and spec rules")
        for clause in (
            "A published ticket is frozen.",
            "Propose the change on the ticket, and edit it only after habit's agreement is recorded there.",
            "Delivery: results comment, no PR", "there is no separate label or approval record",
            "The work changes no tracked repository file, creates no branch and pushes nothing.",
            "No tier, review, evidence comment, Merge summary or after-merge step",
            "habit decides on a separate PR-delivered ticket", "Direct requests use the PR path.",
            "Completion requires passing Verification and every acceptance criterion met.",
            "That merge is the completion record.", "builder.md#product-smoke",
            "A ticket is unblocked once every blocker under `blockedBy` is done.",
            "A wayfinder ticket is unblocked once every blocker is closed.",
            "There is no spec-level acceptance.", "the Planner closes it",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, rules)
        for command in ("--add-sub-issue", "--add-blocked-by", "gh issue list", "Miss: <kind>"):
            self.assertNotIn(command, rules)
        builder = self.text("docs/agents/builder.md")
        for old in ("## Closing a spec", "A published ticket is frozen.", "That merge is the completion record.",
                    "Delivery: results comment, no PR"):
            self.assertNotIn(old, builder)
        self.assertIn("issue-tracker.md#changing-a-published-ticket", self.section("builder", "## Escalations"))
        self.assertIn("issue-tracker.md#closing-a-spec", self.text(".github/PULL_REQUEST_TEMPLATE.md"))
        self.assertIn("post one English results comment", self.section("builder", "## Results-comment tickets"))

    def test_builder_owns_evidence_contents(self):
        evidence = self.section("builder", "## Evidence comment")
        for clause in (
            "One PR comment by the Builder", "updated on every new head", "the head's full SHA",
            "every session mark of every Builder session that pushed", "kept on every head's update",
            "each distinct Verification command and its result", "for a pure Upgrade, both facts",
            "the failed run, the repair and why it fixes that check's failure",
            "each required check's rerun-only pass", "the failed run and the cause's open issue",
            "or an explicit statement that there were none", "the self-verification subagent's finding count",
            "and how each finding was handled", "each bot slot's state", "each waiver's link",
            "whether habit requested the optional Codex security review and what it posted",
            "`pr`'s before-and-after evidence",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, evidence)
        review = self.text("docs/agents/review.md")
        self.assertNotIn("## Evidence comment", review)
        self.assertIn("builder.md#evidence-comment", review)
        self.assertIn("builder.md#evidence-comment", self.text(".github/PULL_REQUEST_TEMPLATE.md"))

    def test_every_retro_starts_with_its_shared_disciplines(self):
        retro = self.text("docs/agents/class-retro.md")
        shared = self.section("class-retro", "## Running retro")
        for clause in ("highest level that works", "neither higher level works", "past instance the check must fail on",
                       "demonstrate the failure outside the suite", "propose the next level up",
                       "deleting text whose mistake a check now prevents", "CI time, files and fixtures",
                       "at most three new tickets per retro", "other candidates as not recommended",
                       "reports events, never rates", "Step 3 also applies to a class retro",
                       "Read session logs only when habit names them", "default candidate",
                       "Ticket each pick into one home", "a governance gate check", "a review judgment",
                       "a role's behavior", "through a medium ticket here", "link its class retro issue",
                       "Close the record, quoting habit's decision"):
            with self.subTest(clause=clause):
                self.assertIn(clause, shared)
        self.assertIn("only for a class retro", retro[:retro.index("## Running retro")])
        self.assertIn("7. **Report.**", self.section("class-retro", "## Class retro steps"))
        planner = self.text("docs/agents/planner.md")
        self.assertIn("read [Running retro](class-retro.md#running-retro) first", flat(planner))
        self.assertNotIn("## Running retro", planner)
        self.assertIn("Close the issue once habit's picks are ticketed.", self.section("planner", "## Tickets"))

    def test_role_reading_order(self):
        planner = flat(self.text("docs/agents/planner.md").split("## Entry points")[0])
        builder = self.section("builder", "## Steps")
        reviewer = self.section("reviewer", "## Start")
        self.assertIn("Read `AGENTS.md`, this file and [Ticket and spec rules]", planner)
        self.assertIn("Read** `AGENTS.md`, this file, all of `review.md`, [Ticket and spec rules]", builder)
        self.assertIn("`docs/agents/build.md`, the ticket and its spec if it has one.", builder)
        self.assertIn("Read `AGENTS.md`, this file and all of `review.md`.", reviewer)
        self.assertLess(reviewer.index("check the PR's declared tier and evidence comment"),
                        reviewer.index("After that check, read the diff, ticket and spec"))
        self.assertIn("review bots' findings with the Builder's answers", reviewer)
        for role in ("planner", "builder", "reviewer"):
            text = flat(self.text("docs/agents/" + role + ".md"))
            with self.subTest(role=role):
                self.assertIn("Before exploring the project, read `domain.md`.", text)
                self.assertIn("Before a mid-session request or final handoff, read `handoff.md`.", text)
        self.assertIn("issue-tracker.md#ticket-and-spec-rules", self.section("reviewer", "## Steps"))
        self.assertIn("`docs/agents/build.md`", self.section("reviewer", "## Steps"))

    def test_builder_normal_steps_precede_special_cases(self):
        builder = self.text("docs/agents/builder.md")
        headings = re.findall(r"^## (.+)$", builder, re.M)
        required = ["Steps", "After merge", "A direct request", "Results-comment tickets",
                    "Whole-spec delivery", "Takeover", "Pure reverts", "Outside PRs"]
        self.assertEqual([item for item in headings if item in required], required)
        self.assertEqual(headings[:2], required[:2])
        steps = re.findall(r"^(\d+)\. \*\*([^*]+)\*\*", Section("builder", "## Steps").read(builder), re.M)
        self.assertEqual(steps, list(zip(map(str, range(1, 10)), (
            "Read", "Claim", "Worktree", "Implement", "Commit", "Self-verify",
            "Open the PR", "Review", "Hand over"))))
        intro = builder.split("## Steps")[0]
        for name in ("direct request", "results-comment", "whole-spec", "takeover", "pure revert", "outside PR"):
            self.assertIn(name, intro)

    def test_state_roles_cover_the_category_only_exceptions(self):
        labels = self.text("docs/agents/triage-labels.md")
        state = self.section("triage-labels", "## State roles")
        for clause in ("carry only a category label", "Planning issues and issues waiting for an observation",
                       "Specs split into tickets", "approved for whole-spec delivery keeps `ready-for-agent`",
                       "its tickets never take it", "Parked tickets", "remove `ready-for-agent`",
                       "comment stating what would resume them",
                       "Every other triaged issue carries exactly one category role and one state role"):
            with self.subTest(clause=clause):
                self.assertIn(clause, state)
        self.assertNotIn("Every triaged issue carries exactly", flat(labels))
        self.assertIn("triage-labels.md#state-roles", self.section("planner", "## Specs"))

    def test_sender_and_target_apply_to_requests_and_handoffs(self):
        agents = flat(self.text("AGENTS.md"))
        handoff = self.section("handoff", "## Three kinds of message")
        self.assertIn("Name sender and target in mid-session requests and final handoffs.", agents)
        self.assertNotIn("Name sender and target. Follow", agents)
        self.assertIn("Name sender and target in a mid-session request or final handoff.", handoff)
        self.assertIn("Ordinary conversation**: discussion, answers, progress. No form.", handoff)

    def test_claude_start_forms(self):
        start = Section("AGENTS.md", "## How to start").read(self.text("AGENTS.md"))
        entry = flat(start.split("- **Claude Code**:", 1)[1].split("- **OpenCode**:", 1)[0])
        translation = flat(self.text(".claude/CLAUDE.md"))
        self.assertIn("terminal argument without a manual skill", entry)
        self.assertIn("with `/name`, only a fresh first-message paste is verified", entry)
        self.assertIn("Without a manual skill invocation, pass the start instruction as a terminal argument", translation)
        self.assertIn('claude "<start instruction>"', translation)
        self.assertIn("With a manual skill invocation, type the `/` prefix and paste the whole block once", translation)
        self.assertIn("Only this fresh-session first message was verified. A terminal argument is unverified", translation)
        self.assertNotIn("for the copy block and the scope of the first-message observation", translation)

    def test_topic_index_points_directly_to_each_procedure(self):
        index = Section("AGENTS.md", "## Where to find more").read(self.text("AGENTS.md"))
        for subject, file in (("dispatch plans", "planner"), ("retro", "class-retro"),
                              ("handoffs", "handoff"), ("miss records", "issue-tracker")):
            with self.subTest(subject=subject):
                rows = [
                    line for line in index.splitlines() if line.startswith("|") and subject in line.split("|")[1].lower()
                ]
                self.assertEqual(len(rows), 1, rows)
                self.assertIn(f"`docs/agents/{file}.md`", rows[0])
