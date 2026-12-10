"""Version 9 rules as read by a governed repository, kept for every later version."""

import os
import runpy
import re

import materialized
import support
from govlib import render, store
from materialized_version_support import VersionThreeRendered, flat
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


class VersionNineUnifiedWaiting(VersionThreeRendered):
    """Version 9's one PR-waiting rule and the Builder–Reviewer auto-wake loop, as a governed repository reads it."""

    VERSION = 9

    def helper(self):
        return runpy.run_path(os.path.join(support.REPO, "machine/skills/wait-on-pr/wait_on_pr.py"))

    def test_agents_routes_the_five_waiting_harnesses_to_wait_on_pr_once(self):
        agents = self.text("AGENTS.md")
        start = flat(Section("AGENTS.md", "## How to start").read(agents))
        self.assertIn("**PR waiting**: Builder/Reviewer in Claude Code, Codex Desktop Local, Antigravity app, "
                      "deepseekharness Desktop and OpenCode arm `wait-on-pr` (50-min wall-clock deadline) "
                      "after round's last write.", start)
        self.assertIn("Other harness/missing skill/failed startup: "
                      "stop, say what you wait for; Codex may first poll ≤5 min.", start)
        self.assertIn("At deadline report what you await, keep worktree, stop. "
                      "habit's \"continue\" resumes.", start)
        self.assertEqual(agents.count("`wait-on-pr`"), 1)
        self.assertNotIn("PR waiting unverified", start)
        rows = {line.split("|")[1].strip(): line for line in agents.splitlines()
                if line.startswith("| ") and not line.startswith("| Harness") and not line.startswith("| ---")}
        for harness in ("Codex harness", "Antigravity app", "OpenCode"):
            with self.subTest(harness=harness):
                self.assertNotIn("wait", rows[harness].lower())
        self.assertIn("PR waiting: `.claude/CLAUDE.md`, Waiting.", rows["Claude Code"])
        # The deepseekharness row records ticket 487's observations and keeps "No generator";
        # its waiting route is the unified paragraph above, named once.
        dsh_row = rows["deepseekharness"]
        self.assertIn("1 paste supported (contract + habit)", dsh_row)
        self.assertIn("depth-2 nesting cap observed", dsh_row)
        self.assertIn("No generator.", dsh_row)
        self.assertNotIn("wait-on-pr", dsh_row)
        # The OpenCode row records ticket 498's observations and keeps its machine-rule
        # and generator notes; its waiting route is the unified paragraph above.
        opencode_row = rows["OpenCode"]
        self.assertIn("`@name` 1-paste supported (documented + habit)", opencode_row)
        self.assertIn("level-1 subagents only", opencode_row)
        self.assertIn("Machine rules block `ghm`/Actions-secret writes; generator runs.", opencode_row)
        self.assertNotIn("wait-on-pr", opencode_row)

    def test_claude_code_translates_waiting_to_the_skill(self):
        claude = self.text(".claude/CLAUDE.md")
        self.assertIn("**Waiting** on a PR: run the installed `wait-on-pr` skill with `--harness claude`, "
                      "its arm line as one background Bash command (`AGENTS.md`, How to start).", claude)
        self.assertNotIn("run a background command that wakes the session", claude)

    def test_builder_writes_evidence_last_and_the_helper_reads_it_as_the_round_finish(self):
        builder = self.text("docs/agents/builder.md")
        evidence = flat(Section("docs/agents/builder.md", "## Evidence comment").read(builder))
        self.assertIn("One Builder PR comment, first line `Head: <40-char SHA>`, updated on every pushed head "
                      "and every answered round, naming the round:", evidence)
        waiting = flat(Section("docs/agents/builder.md", "## Syncing and waiting").read(builder))
        self.assertIn("**Round handoff**: after the Reviewer handoff and each Reviewer round, write in this order: push any repair, "
                      "reply to and resolve threads, update the evidence comment last (same-head rebuttals too), "
                      "then arm `wait-on-pr` `role --direction review` (`AGENTS.md`, How to start); at the round cap escalate instead.", waiting)
        # The documented first line, filled in, is what wakes a Reviewer waiting for the Builder.
        opening = re.search(r"first line `([^`]+)`", evidence).group(1)
        helper = self.helper()
        head = "a" * 40
        body = opening.replace("<40-char SHA>", head) + "\nRound 2 answered."
        base = self.snapshot(head)
        self.assertEqual(helper["event"](base, self.snapshot(head, comment=(helper["MACHINE_ACCOUNT"], body)),
                                         "builder"), "change")
        self.assertIsNone(helper["event"](base, self.snapshot(head, comment=(helper["MACHINE_ACCOUNT"], "Fixed.")),
                                          "builder"))
        stale = body.replace(head, "b" * 40)
        self.assertIsNone(helper["event"](base, self.snapshot(head, comment=(helper["MACHINE_ACCOUNT"], stale)),
                                          "builder"))

    def snapshot(self, head, comment=None, status=None):
        comments = {}
        if comment is not None:
            author, body = comment
            comments["c1"] = {"edited": None, "author": author, "first": body.splitlines()[0], "body": body}
        return {"state": "OPEN", "head": head, "owner": "habit", "reviews": {}, "threads": {},
                "statuses": {} if status is None else {"Reviewer": status}, "comments": comments}

    def test_reviewer_posts_the_status_after_the_comment_review(self):
        reviewer = self.text("docs/agents/reviewer.md")
        outputs = flat(Section("docs/agents/reviewer.md", "## Outputs").read(reviewer))
        self.assertIn("On exact head, as agent account, in this order:", outputs)
        self.assertLess(outputs.index("**Comment review**"), outputs.index("**`Reviewer` commit status**"))
        self.assertIn("- **Final handoff**, immediately after a `success` status. First read", outputs)
        # Each Reviewer finish wakes a Builder waiting for the Reviewer: the status, then the summary header.
        summary = self.text("docs/agents/merge-summary.md")
        header = re.search(r"(?m)^## Merge summary: <tier> at <full head sha>$", summary).group(0)
        helper = self.helper()
        head = "a" * 40
        base = self.snapshot(head)
        self.assertEqual(helper["event"](base, self.snapshot(head, status=("s1", "FAILURE")), "review"), "change")
        filled = header.replace("<tier>", "medium").replace("<full head sha>", head)
        self.assertEqual(helper["event"](base, self.snapshot(head, comment=(helper["MACHINE_ACCOUNT"], filled)),
                                         "review"), "change")
        self.assertIsNone(helper["event"](base, self.snapshot(head, comment=(helper["MACHINE_ACCOUNT"], "Fixed.")),
                                          "review"))

    def test_reviewer_keeps_its_worktree_and_waits_quietly_for_the_builder(self):
        reviewer = self.text("docs/agents/reviewer.md")
        steps = flat(Section("docs/agents/reviewer.md", "## Steps").read(reviewer))
        self.assertIn("9. **Keep or remove your worktree.** Keep it while an Important finding is open "
                      "([Waiting for the Builder](#waiting-for-the-builder)). Remove it after the Merge summary and "
                      "merge handoff, or after an escalation that ends the session.", steps)
        waiting = flat(Section("docs/agents/reviewer.md", "## Waiting for the Builder").read(reviewer))
        for clause in (
            "Below the round cap, after a `failure` status at medium or high, print one terminal line saying you wait for the Builder "
            "(no final handoff, nothing asked of habit) and arm `wait-on-pr` `role --direction builder` "
            "(`AGENTS.md`, How to start).",
            "On wake, reread the PR. For a new head or a same-head answer, refresh the kept worktree "
            "(`git fetch origin pull/<n>/head`, then `git checkout --detach FETCH_HEAD`) and restart at step 1 in that worktree, "
            "reviewing under `AGENTS.md`, From round 2.",
            "Post a new Comment review and `Reviewer` status on that head.",
            "At the cap, arm nothing and follow Escalations.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, waiting)
        escalations = flat(Section("docs/agents/reviewer.md", "## Escalations").read(reviewer))
        self.assertIn("- The round cap (`review.md`, Rounds) with an Important finding still open.", escalations)
        self.assertNotIn("## A new head", reviewer)
        self.assertNotIn("Remove your worktree** once outputs are posted", reviewer)

    def test_builder_keeps_the_reviewed_head_and_waits_for_the_merge(self):
        builder = flat(Section("docs/agents/builder.md", "## Syncing and waiting").read(
            self.text("docs/agents/builder.md")))
        self.assertIn("After a clear review, push nothing for Nits and follow [After merge](after-merge.md), "
                      "Wait.", builder)
        after = flat(self.text("docs/agents/after-merge.md"))
        self.assertIn("- **Wait**: a clear review at medium or high is `Important: 0` with a `Reviewer` `success` "
                      "status or a Merge summary on the head. Then the Builder pushes no commit for Nits, "
                      "since the pinned merge names that head (a needed repair is a new head under `review.md`, Rounds), "
                      "and arms a 50-minute `merge` wait "
                      "(`AGENTS.md`, How to start).", after)
        self.assertIn("A Builder unable to wait keeps its worktree and stops; nobody nudges it.", after)
        self.assertIn("- **In-session return** (medium and high):", after)
        handoff = flat(Section("docs/agents/merge-summary.md", "## The merge handoff").read(
            self.text("docs/agents/merge-summary.md")))
        self.assertIn("2. **At medium and high**, use the original Builder's wait state", handoff)
        self.assertIn("If it stopped at its deadline or under the wait fallback, habit may say", handoff)
