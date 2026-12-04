"""Version 7 reading order and shared rules at the rendered-text seam."""

import json
from pathlib import Path
import re

import support

from condition_table import condition_failures
from materialized_version_support import VersionThreeRendered, flat, label_mismatches, triage_role_failures
from policy_text import Section
from test_start_reading import VersionSevenBudgetChecks
from test_materialized_version_six_antigravity import REPOSITORY_README


class VersionSevenRuleHomes(VersionSevenBudgetChecks, VersionThreeRendered):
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
        self.assertIn("For a direct change request with no ticket", self.section("builder", "## A direct request"))
        self.assertIn("post 1 English results comment", self.section("builder", "## Results-comment tickets"))

    def test_builder_owns_evidence_contents(self):
        evidence = self.section("builder", "## Evidence comment")
        self.assertIn("One Builder PR comment, bound to and updated on every pushed head:",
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
        self.assertIn("close once habit's picks are ticketed.", self.section("planner", "## Tickets"))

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
        manifest = json.loads((Path(support.REAL_STORE) / "7/manifest.json").read_text())
        self.assertEqual(label_mismatches(labels, manifest["labels"]), [])
        self.assertEqual(triage_role_failures(labels, manifest["labels"]), [])
        state = self.section("triage-labels", "## State roles")
        for clause in ("Category only:", "Planning issues and issues awaiting observation",
                       "Drop `ready-for-agent` from a split spec.",
                       "An approved whole spec keeps it and its tickets never take it.",
                       "Parked tickets: remove `ready-for-agent` and comment what resumes them.",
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
        self.assertIn("| Ordinary conversation | Discussion, answers, progress. No form. |", handoff)
        path = "docs/agents/handoff.md"
        section = Section(path, "## Three kinds of message").read(self.text(path))
        rows = [line.split("|")[1].strip() for line in section.splitlines()
                if line.startswith("| ") and not line.startswith("| ---")]
        self.assertEqual(rows, ["Message", "Ordinary conversation", "Mid-session request", "Final handoff"])

    def test_claude_start_translation(self):
        translation = flat(self.text(".claude/CLAUDE.md"))
        self.assertIn("| No manual skill | Use", translation)
        self.assertIn('claude "<start instruction>"', translation)
        self.assertIn("| Manual skill | Type `/` and paste the whole start block once", translation)
        self.assertIn("Verified only as a fresh session's first message. Terminal argument unverified.", translation)
        self.assertNotIn("for the copy block and the scope of the first-message observation", translation)

    def test_manual_invocations_by_harness(self):
        section = Section("AGENTS.md", "## How to start").read(self.text("AGENTS.md"))
        start = flat(section)
        self.assertIn(
            "Manual invocation: habit types harness prefix, pastes whole block once (bare skill line: no "
            "prefix/label/trailing punctuation; observations cover only tested prefixed messages). "
            "**Default** unless row overrides: one paste unverified; PR waiting unverified (stop and say what "
            "you wait for); no machine rules against `ghm`/Actions-secret writes (instructions only).",
            start,
        )
        self.assertEqual(start.count("PR waiting unverified"), 1)
        rows = {}
        for line in section.splitlines():
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if line.startswith("| ") and len(cells) == 3 and cells[0] not in ("Harness", "---"):
                rows[cells[0]] = flat(line)
        self.assertEqual(list(rows), ["Claude Code", "OpenCode", "deepseekharness", "Codex harness",
                                      "Antigravity app"])
        for harness, clauses in {
            "Claude Code": (
                "Terminal arg if no manual skill; `/name`",
                "With `/name`, only a fresh first-message paste is verified (`.claude/CLAUDE.md`, Claude Code).",
                "Machine rules block `ghm`/Actions-secret writes; generator runs; PR waiting: `.claude/CLAUDE.md`, Waiting.",
            ),
            "OpenCode": (
                '`opencode --prompt "<start instruction>"`; `@name`',
                "Machine rules block `ghm`/Actions-secret writes; generator runs.",
            ),
            "deepseekharness": (
                'Desktop 1st message or `dsh --profile headless "<start instruction>"`; `/name`; habit picks sandbox',
                "| No generator. |",
            ),
            "Codex harness": (
                "Local-mode app chat 1st message in repo dir (never Worktree mode); `$name` (app/CLI); "
                "habit picks sandbox",
                "App fresh 1st-message paste verified; CLI paste unverified.",
                "Partial machine rules (`ghm`/Actions-secret writes).",
                "Repo trusted; no cloud tasks; no generator.",
                "Poll ≤5 min; Codex Desktop Local Builder/Reviewer uses installed `wait-on-pr` if available, "
                "else polls ≤5 min or stops and says what it waits for.",
            ),
            "Antigravity app": (
                "Local Checkout, habit's Auto preset, 2 folders: checkout + persistent sibling worktree dir named "
                "for checkout (Builder & temp Reviewer worktrees go there; no New Worktree mode/remote projects);",
                "send start block first; `/`",
                "`/` + 1 paste verified in fresh chat.",
                "With habit's whole-spec approval, use "
                "[`implement-spec`](docs/agents/builder.md#whole-spec-delivery).",
                "No-history subagents: `research`, or `self` for commands.",
                "No generator, Antigravity CLI, Dynamic Workflows, Swarm, Teamwork or remote agents.",
                "Builder or Reviewer waiting on a PR: use the installed `wait-on-pr` skill if available. "
                "Otherwise stop and tell habit what the session is waiting for.",
            ),
        }.items():
            for clause in clauses:
                with self.subTest(harness=harness, clause=clause):
                    self.assertIn(clause, rows[harness])
        for harness in ("OpenCode", "deepseekharness"):
            with self.subTest(harness=harness):
                self.assertNotIn("wait-on-pr", rows[harness])
        self.assertIn("If the refresh changed an instruction file, reread it.", start)

    def test_pure_revert_keeps_builder_actions_and_points_to_the_gate(self):
        reverts = self.section("builder", "## Pure reverts")
        for clause in (
            "Undoes one merged PR's squash commit on default branch via `git revert` on fresh branch,",
            "with full commit SHA in body's `Reverts:` line per PR template.",
            "[gate contract](../../.github/governance/gate.py), step 3",
            "confirmed pure revert takes low path even on sensitive paths; unconfirmed tiers as usual "
            "(never fails gate on confirmation alone).",
            "Same issue rules apply; without `Reverts:` line, open a miss record for reverted PR when opening yours.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, reverts)
        for internal in ("parent holding the governance record", "recomputed tree", "squash commit it is",
                         "can't be read"):
            with self.subTest(internal=internal):
                self.assertNotIn(internal, reverts)

    def test_copilot_keeps_agent_duties_without_audit_internals_or_personal_reminders(self):
        bots = self.text("docs/agents/review-bots.md")
        copilot = self.section("review-bots", "## Copilot code review")
        for clause in (
            "**Never the only judge** of fixed content or instruction files (such changes are >= medium).",
            "At medium, if Copilot is head's only completed bot review, an additional Reviewer (Builder's vendor "
            "allowed) is required;",
            "at high, the required Reviewer judges it (waiver limits: [Waivers](review.md#waivers)).",
            "Sensitive-path PRs with Copilot as sole completed bot say so in Merge summary.",
            "Companion Reviewer posts successful `Reviewer` status and declares `reviewer=clear`;",
            "[Merge watch](../../.github/governance/merge_watch.py) audits medium merges.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, copilot)
        for removed in ("Conditions", "required approvals", "monthly AI credits", "Unresolved evidence",
                        "A missing declaration is a summary miss", "historical agent account"):
            with self.subTest(removed=removed):
                self.assertNotIn(removed, bots)

    def test_copilot_setup_reminders_live_in_the_maintainer_readme(self):
        readme = Section("README.md", "### Review bot 设置").read(support.read_text(REPOSITORY_README))
        self.assertIn("让 Copilot review 计入 required approvals 的设置保持关闭", readme)
        self.assertIn("Copilot 每月的 AI credits 与 habit 的其他 Copilot 用量共享", readme)

    def test_antigravity_whole_spec_workers_and_integration(self):
        whole = self.section("builder", "## Whole-spec delivery")
        for clause in (
            "**Antigravity app**: from integration worktree run "
            "`git worktree add -b <ticket> <sibling-dir>/<ticket> HEAD` per ready writing ticket;",
            "give fresh no-history `self` its worktree, exclusive files/resources, focused tests",
            '(`Workspace="inherit"`, default `Model="inherit"`, main Builder\'s vendor throughout).',
            "Serialize dependencies and shared files/resources.",
            "For this delivery's workers only, the main Builder merges each branch, removes its worktree, "
            "then runs `git branch -d <ticket>`.",
            "No native `share` or `branch` workspaces.",
            "overrides `implement-spec`;",
            "Open no PR (even draft) before self-verification.",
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
        self.assertIn("At high, or medium when Reviewer required ([Review bots](review-bots.md)), "
                      "give The Reviewer handoff and wait on PR.", self.section("builder", "## Steps"))
        writers = self.section("review", "## Merge summary")
        self.assertIn("After the last clear review, Builder writes at low and medium unless a Reviewer ran at "
                      "medium. That Reviewer writes it. At high, Reviewer writes the high-risk report unless habit "
                      "waived that Reviewer, in which case Builder writes it.", writers)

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
            ("builder", "## Steps", "from medium, fill bot slot under [Review bots](review-bots.md) on every head needing one"),
            ("builder", "## The Reviewer handoff", "list needed bot requests ([Review bots](review-bots.md))"),
            ("builder", "## The Reviewer handoff", "[The Codex review bot](review-bots.md#the-codex-review-bot)"),
            ("reviewer", "## Steps", "declare exhausted slot under [Review bots](review-bots.md)"),
            ("review", "## Waivers", "[Copilot condition](review-bots.md#copilot-code-review)"),
            ("review", "## Minimum reviews", "same vendor allowed under [Review bots](review-bots.md)"),
            ("merge-summary", "## Checks first", "Reviewer substitute only for an eligible medium bot slot ([Review bots](review-bots.md))"),
        ):
            with self.subTest(file=file, heading=heading, pointer=pointer):
                self.assertIn(pointer, self.section(file, heading))

    def test_a_moved_rule_cannot_stay_behind_in_its_old_file(self):
        for path, heading, moved, row in (
            ("docs/agents/builder.md", "## After merge", "Otherwise omit the difficulty.", "20"),
            ("docs/agents/handoff.md", "## Three kinds of message",
             "ghm pr merge <n> --admin --squash --match-head-commit <sha>", "66"),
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
            ("docs/agents/handoff.md", "[The merge handoff](merge-summary.md#the-merge-handoff)"),
            (".github/PULL_REQUEST_TEMPLATE.md", "../docs/agents/merge-summary.md#on-the-pr"),
        ):
            with self.subTest(source=source):
                self.assertIn(pointer, self.text(source))

    def test_only_the_canonical_header_and_handoff_commands_remain(self):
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
                self.assertEqual(after, before[:1] if title == "On the PR" else before)

    def test_protection_failures_use_the_branch_rules_remediation(self):
        checks = self.section("merge-summary", "## Checks first")
        self.assertIn("For public and private repositories, run `python3 .github/governance/branch_rules.py` "
                      "from the repository root as the agent account.", checks)
        self.assertIn("Report each missing, mismatched or unreadable fact to habit in Chinese "
                      "with the remediation from the script output.", checks)
        for internal in ("current_user_can_bypass", "bypass_actors", "integration ID 15368", "student verification"):
            self.assertNotIn(internal, checks)
        summary = self.section("merge-summary", "## On the PR")
        self.assertNotRegex(summary, r"v4-to-v5|seven digits|first PR governed by v5")

    def test_bot_completion_alone_cannot_prove_clear_on_the_head(self):
        path = "docs/agents/merge-summary.md"
        for original, weakened, branch in (
            ("is clear on this head", "completed on this head", "Required and additional reviews"),
            ("First enabled provider completed with no open Important finding", "First enabled provider completed",
             "First provider and medium/high fallback"),
            ("a later provider completed with no open Important finding", "a later provider completed",
             "First provider and medium/high fallback"),
        ):
            def altered(name):
                text = self.text(name)
                return text.replace(original, weakened, 1) if name == path else text

            with self.subTest(weakened=weakened):
                self.assertIn(original, self.text(path))
                failures = condition_failures(self.VERSION, altered)
                self.assertTrue(any(branch in f and path in f for f in failures), failures)

    def test_all_seven_terminal_items_are_required_in_order(self):
        path = "docs/agents/merge-summary.md"
        for original, changed in (
            ("6. What the checks leave uncovered.\n7. How to revert.",
             "7. How to revert.\n6. What the checks leave uncovered."),
            ("4. Plain evidence.", "4. Plain evidence. This item is optional at all tiers."),
        ):
            def altered(name):
                text = self.text(name)
                return text.replace(original, changed, 1) if name == path else text

            with self.subTest(changed=changed):
                failures = condition_failures(self.VERSION, altered)
                self.assertTrue(any("389/In the terminal, Seven required items" in f for f in failures), failures)
                self.assertFalse(any("389/In the terminal, Tier and reason" in f for f in failures), failures)

    def test_new_head_reviews_cannot_be_narrowed_to_syncs(self):
        path = "docs/agents/review.md"

        def narrowed(name):
            text = self.text(name)
            if name == path:
                return text.replace("Get the applicable bot-slot review", "Only on a sync: Get the applicable bot-slot review")
            return text

        failures = condition_failures(self.VERSION, narrowed)
        self.assertTrue(any("row 41," in failure and path in failure for failure in failures), failures)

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
