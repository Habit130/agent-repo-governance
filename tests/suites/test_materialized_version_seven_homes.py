"""Version 7 reading order and shared rules at the rendered-text seam."""

import json
from pathlib import Path
import re

import support

from condition_table import condition_failures
from materialized_version_support import VersionThreeRendered, flat
from policy_text import Section


class VersionSevenRuleHomes(VersionThreeRendered):
    VERSION = 7

    def section(self, file, title):
        path = "docs/agents/" + file + ".md"
        return flat(Section(path, title).read(self.text(path)))

    def test_ticket_and_spec_rules(self):
        rules = self.section("issue-tracker", "## Ticket and spec rules")
        for heading in ("Changing a published ticket", "Results-comment delivery",
                        "Completion and blockers", "Closing a spec"):
            self.assertIn("### " + heading, rules)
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
        self.assertIn("One PR comment by the Builder, bound to the head it names and updated on every new head:",
                      evidence)
        review = self.text("docs/agents/review.md")
        self.assertNotIn("## Evidence comment", review)
        self.assertIn("builder.md#evidence-comment", review)
        self.assertIn("builder.md#evidence-comment", self.text(".github/PULL_REQUEST_TEMPLATE.md"))

    def test_every_retro_starts_with_its_shared_disciplines(self):
        retro = self.text("docs/agents/class-retro.md")
        opening = retro.split("## Running retro")[0]
        self.assertIn("[Running retro](#running-retro)", opening)
        self.assertIn("For a class retro, follow [Class retro steps](#class-retro-steps)", flat(opening))
        self.assertIn("7. **Report.**", self.section("class-retro", "## Class retro steps"))
        planner = self.text("docs/agents/planner.md")
        self.assertIn("read [Class retro](class-retro.md) first", flat(planner))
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

    def test_claude_start_translation(self):
        translation = flat(self.text(".claude/CLAUDE.md"))
        self.assertIn("Without a manual skill invocation, pass the start instruction as a terminal argument", translation)
        self.assertIn('claude "<start instruction>"', translation)
        self.assertIn("With a manual skill invocation, type the `/` prefix and paste the whole block once", translation)
        self.assertIn("Only this fresh-session first message was verified. A terminal argument is unverified", translation)
        self.assertNotIn("for the copy block and the scope of the first-message observation", translation)

    def test_manual_invocations_by_harness(self):
        start = Section("AGENTS.md", "## How to start")
        released = start.read((Path(support.REAL_STORE) / "6/templates/AGENTS.md.stored").read_text())
        # Use the frozen section to retain copy-block formatting and catch contradictory additions
        # outside a harness's bullet. Keep the other harnesses' expectations independent.
        expected = released.replace(
            "The block itself carries no prefix, label or trailing punctuation\n"
            "on the skill line. The observations below apply only to the prefixed messages tested.",
            "The skill line has no prefix, label or trailing punctuation.\n"
            "Observations cover only the tested prefixed messages.",
        ).replace(
            "skills use `/name`. One paste of the prefixed invocation and role was\n"
            "  verified as a fresh session's first message. A terminal argument is unverified.",
            "terminal argument without a manual skill; with `/name`, only a fresh\n"
            "  first-message paste is verified (`.claude/CLAUDE.md`, Claude Code).",
        )
        expected = expected.split("- **Antigravity app**:", 1)[0] + """\
- **Antigravity app**: Local Checkout, habit's Auto preset, two folders: the checkout and its
  persistent sibling worktree directory, named for the checkout. Builder and temporary Reviewer
  worktrees go there. No New Worktree mode or remote projects.
  Send the start block first. Typing `/` then pasting
  once is verified in a fresh chat. With habit's whole-spec approval, use
  [`implement-spec`](docs/agents/builder.md#whole-spec-delivery).
  No-history subagents: `research`, or `self` for commands. No generator, Antigravity CLI,
  Dynamic Workflows, Swarm, Teamwork or remote agents. Waiting is unverified: stop and say
  what you wait for. Without machine rules, instructions alone limit `ghm` and Actions-secret writes.
"""
        self.assertMultiLineEqual(start.read(self.text("AGENTS.md")), expected)

    def test_antigravity_whole_spec_workers_and_integration(self):
        whole = self.section("builder", "## Whole-spec delivery")
        for clause in (
            "**Antigravity app**: from the integration worktree, run "
            "`git worktree add -b <ticket> <sibling-dir>/<ticket> HEAD` per ready writing ticket.",
            "Give a fresh no-history `self` its worktree, exclusive files/resources and focused tests.",
            'Use `Workspace="inherit"`, default `Model="inherit"`.',
            "Serialize dependencies and tickets sharing files or exclusive resources.",
            "Use the main Builder's vendor throughout.",
            "For this delivery's workers only, the main Builder merges each branch, removes its worktree, "
            "then runs `git branch -d <ticket>`.",
            "No native `share` or `branch` workspaces.",
            "this section overrides `implement-spec`.",
            "Open no PR, even a draft, before self-verification.",
            "See [Reviewer Start](reviewer.md#start) if required.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, whole)

        # 'branch' also names ordinary Git branches. Match the native workspace mode separately.
        procedure = whole.replace("No native `share` or `branch` workspaces.", "", 1).casefold()
        self.assertNotRegex(procedure, r"\b(swarm|teamwork|dynamic workflows?|run_workflow|remote agents?)\b")
        native_mode = r"(?:share|branch)"
        self.assertNotRegex(procedure, rf"""[`'"]{native_mode}[`'"]|\bworkspace\s*[:=]\s*{native_mode}\b"""
                                       rf"|\bnative {native_mode}\b|\b{native_mode} (?:mode|workspace)s?\b")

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

    def test_merge_summary_is_a_fixed_topic_with_the_four_procedures(self):
        path = "docs/agents/merge-summary.md"
        manifest = json.loads((Path(support.REAL_STORE) / "7/manifest.json").read_text())
        self.assertIn({"path": path, "class": "fixed", "mode": "100644"}, manifest["templates"])
        summary = self.text(path)
        review = self.text("docs/agents/review.md")
        self.assertEqual(summary.splitlines()[0], review.splitlines()[0])
        for title in ("Checks first", "On the PR", "In the terminal", "The merge handoff"):
            with self.subTest(title=title):
                self.assertIn("\n## " + title + "\n", summary)
                self.assertNotRegex(review, r"(?m)^#+ " + title + "$")
        self.assertIn("## Merge summary\n", review)
        self.assertIn("merge-summary.md", self.section("review", "## Merge summary"))

    def test_each_summary_writer_reads_the_topic_at_the_writing_step(self):
        for role, section, step in (
            ("builder", "## Steps", "9. **Hand over**"),
            ("planner", "## The docs PR", "the Planner in the Builder's place"),
            ("reviewer", "## Outputs", "**Final handoff.**"),
            ("review", "## Waivers", "**A waived Reviewer session.**"),
            ("review-bots", "# Review bots", "**No bot left at medium.**"),
        ):
            with self.subTest(role=role, step=step):
                text = self.section(role, section).split(step, 1)[1].split(" - **", 1)[0]
                self.assertIn("read [Merge summary](merge-summary.md)", text)
        self.assertIn("Then, at high or at medium when a Reviewer is required ([Review bots](review-bots.md)), "
                      "hand habit the Reviewer handoff below and wait on the PR.", self.section("builder", "## Steps"))
        writers = self.section("review", "## Merge summary")
        self.assertIn("Written by the Builder at low and medium, after the last clear review; when a Reviewer ran "
                      "at medium, that Reviewer writes it. At high the Reviewer writes the high-risk report, or "
                      "the Builder does when habit waived the Reviewer session", writers)

    def test_on_demand_topics_are_fixed_indexed_and_gone_from_their_old_files(self):
        manifest = json.loads((Path(support.REAL_STORE) / "7/manifest.json").read_text())
        index = Section("AGENTS.md", "## Where to find more").read(self.text("AGENTS.md"))
        notice = self.text("docs/agents/review.md").splitlines()[0]
        for path, title, sections in (
            ("docs/agents/after-merge.md", "After merge", ("Product smoke",)),
            ("docs/agents/review-bots.md", "Review bots", ("The Codex review bot", "Copilot code review")),
        ):
            with self.subTest(path=path):
                self.assertIn({"path": path, "class": "fixed", "mode": "100644"}, manifest["templates"])
                text = self.text(path)
                self.assertEqual(text.splitlines()[0], notice)
                self.assertEqual(re.findall(r"(?m)^#+ .+$", text), ["# " + title] + ["## " + s for s in sections])
                rows = [line for line in index.splitlines() if f"`{path}`" in line]
                self.assertEqual(len(rows), 1, rows)
        review = self.text("docs/agents/review.md")
        for heading in ("Review bots", "The Codex review bot", "Copilot code review"):
            with self.subTest(heading=heading):
                self.assertNotRegex(review, r"(?m)^#+ " + heading + "$")
        self.assertNotRegex(self.text("docs/agents/builder.md"), r"(?m)^#+ Product smoke$")
        # Product smoke binds a PR before merge too, such as recording the first runnable product's commands.
        self.assertEqual("## After merge For PR delivery, read [Product smoke](after-merge.md#product-smoke) before "
                         "the first commit, and all of [After merge](after-merge.md) before handing over.",
                         self.section("builder", "## After merge"))

    def test_callers_point_directly_to_the_on_demand_topics(self):
        for file, heading, pointer in (
            ("builder", "## After merge", "[After merge](after-merge.md)"),
            ("builder", "## A direct request", "[Product smoke](after-merge.md#product-smoke)"),
            ("planner", "## Tickets", "[Product smoke](after-merge.md#product-smoke)"),
            ("reviewer", "## Steps", "[Product smoke](after-merge.md#product-smoke)"),
            ("build", "## Commands", "[Product smoke](after-merge.md#product-smoke)"),
            ("builder", "## Steps", "fill the bot slot under [Review bots](review-bots.md)"),
            ("builder", "## The Reviewer handoff", "on this head under [Review bots](review-bots.md)."),
            ("builder", "## The Reviewer handoff", "[The Codex review bot](review-bots.md#the-codex-review-bot)"),
            ("reviewer", "## Steps", "declare the exhausted slot under [Review bots](review-bots.md)"),
            ("review", "## Waivers", "[Copilot condition](review-bots.md#copilot-code-review)"),
            ("review", "## Minimum reviews", "as [Review bots](review-bots.md) gives it."),
            ("merge-summary", "## Checks first", "substituted at medium ([Review bots](review-bots.md))"),
        ):
            with self.subTest(file=file, heading=heading, pointer=pointer):
                self.assertIn(pointer, self.section(file, heading))

    def test_a_moved_rule_cannot_stay_behind_in_its_old_file(self):
        for path, heading, moved, row in (
            ("docs/agents/builder.md", "## After merge", "Otherwise omit the difficulty.", "20"),
            ("docs/agents/review.md", "## Review state", "Only habit posts a manual request.", "07"),
            # A copy in its relocated wording, whose Waivers pointer changed with the move.
            ("docs/agents/review.md", "## Review state",
             "- **No bot left at high.** Escalate to habit, who waits or waives the slot "
             "([Waivers](review.md#waivers)).\n  The Reviewer's review proceeds either way.", "30"),
        ):
            def planted(name):
                text = self.text(name)
                if name == path:
                    return text.replace(heading + "\n", heading + "\n\n" + moved + "\n", 1)
                return text
            with self.subTest(path=path):
                self.assertEqual(condition_failures(self.VERSION, self.text), [])
                failures = condition_failures(self.VERSION, planted)
                self.assertTrue(any(f"row {row}, red, {path}, whole file" in failure for failure in failures),
                                failures)

    def test_summary_index_and_format_pointers(self):
        index = self.section("review", "## Minimum reviews")
        self.assertIn("[Checks first](merge-summary.md#checks-first), item 2", index)
        for source, pointer in (
            ("AGENTS.md", "| Merge summary | `docs/agents/merge-summary.md` |"),
            ("docs/agents/builder.md", "merge-summary.md#on-the-pr"),
            ("docs/agents/issue-tracker.md", "merge-summary.md"),
            ("docs/agents/handoff.md", "`merge-summary.md`, The merge handoff, item 1"),
            (".github/PULL_REQUEST_TEMPLATE.md", "../docs/agents/merge-summary.md#on-the-pr"),
        ):
            with self.subTest(source=source):
                self.assertIn(pointer, self.text(source))

    def test_fixed_summary_lines_examples_and_handoff_commands_keep_their_format(self):
        previous = Path(support.REAL_STORE) / "6/templates/docs/agents/review.md"
        old = previous.read_text().replace("@@repository@@", "Habit130/tally")
        new = self.text("docs/agents/merge-summary.md")
        for title, expected_blocks in (("On the PR", 4), ("The merge handoff", 2)):
            # Fences and all line breaks within them are part of these published formats.
            fences = r"(?ms)^([ ]*)```(text|sh)\n(.*?)^\1```$"
            before = re.findall(fences, Section("review.md", "### " + title).read(old))
            after = re.findall(fences, Section("merge-summary.md", "## " + title).read(new))
            with self.subTest(title=title):
                self.assertEqual(len(before), expected_blocks)
                self.assertEqual(after, before)

    def test_qualified_condition_cannot_be_repeated_outside_its_home(self):
        moved = ("On the head the summary names, perform the history and issue checks in "
                 "[Rerun-only passes](review.md#rerun-only-passes) and link each cause's open issue in the summary.")
        for path, heading in (("docs/agents/review.md", "## Merge summary"),
                              ("docs/agents/reviewer.md", "## Outputs"),
                              ("docs/agents/after-merge.md", "# After merge"),
                              ("docs/agents/review-bots.md", "# Review bots")):
            def planted(name):
                text = self.text(name)
                if name == path:
                    return text.replace(heading + "\n", heading + "\n\n" + moved + "\n", 1)
                return text
            with self.subTest(path=path):
                failures = condition_failures(self.VERSION, planted)
                self.assertTrue(any("389/Checks first, red, " + path in failure for failure in failures), failures)
