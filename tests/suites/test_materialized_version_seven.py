"""Version 7's policy checks at the rendered-text seam."""

import support
from materialized_version_support import HTML_COMMENT, VersionThreeRendered, flat, level_two_section
from policy_text import Section
from test_materialized_version_six_antigravity import END_MARKER, REPOSITORY_README, budgeted_bytes

TRACKER = "docs/agents/issue-tracker.md"
TALKING = Section("AGENTS.md", "## Talking to habit and to other agents")
STEPS = Section("docs/agents/builder.md", "## Steps")
EXAMPLES = Section("docs/agents/handoff.md", "## Examples")
REFERENCES = Section(TRACKER, "## Issue and PR references")


class VersionSevenProductSmoke(VersionThreeRendered):
    VERSION = 7

    def assert_clauses(self, role, heading, clauses):
        path = "docs/agents/" + role + ".md"
        section = flat(Section(path, heading).read(self.text(path)))
        for clause in clauses:
            with self.subTest(role=role, clause=clause):
                self.assertIn(clause, section)

    def test_ticket_selects_product_verification_before_merge(self):
        self.assert_clauses("after-merge", "# After merge", (
            "Every tier: use default-branch product build/test CI when present (else state absence).",
            "Below high, run ticket-required smoke.",
            "High: ticket writer (Builder for direct request) records choice upfront:",
            "choose executable local smoke in advance for any runnable product without product CI,",
            'document `"not applicable"` only if no runnable product existed or is added',
            "(list contents by category and explain why none can run).",
            "First PR adding runnable product at any tier records working run/check commands in build doc "
            "(replacing any no-product line); CI optional",
            "(high without CI predetermines local smoke).",
            "If product discovered before merge, follow `builder.md`, Escalations, The ticket must change, "
            "before continuing.",
            "every smoke (habit-named included) must build, run, or test product and obey repo command prohibitions.",
            "Without existing check command, propose command, prerequisites, success criterion; explain in "
            "Chinese what it proves and leaves untested, get habit confirmation",
            "(if none can be proposed, stop and name what's missing).",
            "Document/governance comparisons run separately and are not product smoke.",
        ))
        self.assertNotIn("a high-risk ticket must have predetermined an executable local smoke",
                         flat(self.text("docs/agents/builder.md")))

    def test_squash_commit_controls_smoke_handover_and_one_way_doors(self):
        path = "docs/agents/after-merge.md"
        after_merge = Section(path, "# After merge").read(self.text(path))
        general, heading, smoke = after_merge.partition("\n## Product smoke\n")
        cleanup = "After confirmed merge and required product checks, remove worktree."
        with self.subTest("cleanup applies to every PR delivery"):
            self.assertTrue(heading, "Missing Product smoke subsection under After merge")
            self.assertIn(cleanup, general)
            self.assertNotIn(cleanup, smoke)
        self.assert_clauses("after-merge", "# After merge", (
            "Merged | Confirm habit merged into intended default branch, the full PR head SHA at merge matches "
            "pinned reviewed head, GitHub names squash commit; only then begin verification",
            "check actual squash commit and run additional ticket-required smoke:",
            '`"not applicable"` | Re-inspect squash commit:',
            'if still no runnable product, record `"not applicable"` (never `"passed"`).',
            "If product arrived, require passing default-branch product CI on it;",
            "without that CI, propose local smoke, confirm with habit, and run it on that commit.",
            "Require qualifying product CI pass on the squash commit; in its absence, run predetermined local smoke there.",
            "Failing product CI = failed smoke;",
            "governance audits (gate, Merge watch), PR CI, and Release dispatches never verify product.",
            "If required smoke fails or cannot run, record result, escalate, leave delivery incomplete;",
            "red default-branch run also gets a miss record",
            "**High handover**: hand over owner script when called for, or ask habit for the go-ahead for each "
            "one-way-door step, one at a time, saying what it does and whether it can be undone, only after "
            "required smoke passes or squash check confirms "
            '`"not applicable"` (if no product smoke ran, say so in the request).',
        ))

    def test_ticket_writer_reviewer_and_build_document_point_to_the_after_merge_topic(self):
        self.assert_clauses("builder", "## A direct request", (
            "(high product smoke: [Product smoke](after-merge.md#product-smoke));",
        ))
        self.assert_clauses("planner", "## Tickets", (
            'High: record product smoke choice or `"not applicable"` basis '
            "([Product smoke](after-merge.md#product-smoke)).",
        ))
        self.assert_clauses("reviewer", "## Steps", (
            'If ticket records product smoke as `"not applicable"`, independently check its basis against the pinned '
            "PR head using [Product smoke](after-merge.md#product-smoke).",
        ))
        self.assert_clauses("build", "## Commands", (
            "For product smoke and the first runnable product, follow "
            "[Product smoke](after-merge.md#product-smoke).",
            "There is no runnable product yet.",
        ))
        commands = Section("docs/agents/build.md", "## Commands").read(self.text("docs/agents/build.md"))
        self.assertNotIn("There is no runnable product yet.", HTML_COMMENT.sub("", commands))
        self.assertNotIn("when none exists, predetermine an executable local smoke",
                         flat(self.text("docs/agents/planner.md")))

    def test_first_initialize_explains_the_version_boundary_for_owner_handover(self):
        steps = Section("README.md", "### 第一次 Initialize").read(support.read_text(REPOSITORY_README))
        released, _, v7 = steps.partition("从 version 7 起")
        self.assertIn("Install 带来已发布的 version", released)
        self.assertIn("合并后的 product smoke 通过后", released)
        self.assertIn("在实际的 squash commit 上复查", v7)
        self.assertIn("product smoke 通过，或复查确认仍然不适用，Builder 才交给 habit 运行 owner script 的命令", v7)

    def test_runnable_product_is_judged_from_repository_contents(self):
        self.assert_clauses("after-merge", "# After merge", (
            "anything repo can build, run, test, publish, or deploy",
            "(direct-open pages, helper scripts, empty project skeleton, build/deploy config, submodules, "
            "unclear/unreadable content).",
            "Excludes harness config and generator-written governance scripts/workflows.",
            "README, agent instructions, Git config alone lack runnable products;",
            "standalone docs/images/notes stay non-runnable without build/publish steps.",
            "Missing CI, run instructions, or test commands never prove non-runnability.",
        ))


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
        path = "docs/agents/merge-summary.md"
        summary = Section(path, "## On the PR").read(self.text(path))
        self.assertIn(
            "Use `waived` only for a required review that habit may waive under [Waivers](review.md#waivers).",
            flat(summary),
        )


class VersionSevenReferences(VersionThreeRendered):
    """The issue and PR reference rule of spec #374."""

    VERSION = 7

    def flat_section(self, section):
        return flat(section.read(self.text(section.path)))

    def test_the_lookup_establishes_the_repository_then_takes_one_query(self):
        tracker = flat(self.text(TRACKER))
        with self.subTest("lookup"):
            self.assertIn(
                "First establish which repository the text means. Then run one query, "
                "`gh issue view <n> --repo <owner/repository> --json url`: the URL contains `/pull/` for a PR "
                "and `/issues/` for an issue. This finds only the type; reading a PR's reviews still needs a "
                "PR read.",
                self.flat_section(REFERENCES),
            )
        for old in ("gh pr view", "resolve a bare `#42`", "gh issue view 42"):
            with self.subTest(old=old):
                self.assertNotIn(old, tracker)

    def test_the_tracker_holds_each_part_of_the_rule_once(self):
        tracker = flat(self.text(TRACKER))
        for part, clause in (
            ("scope", "This section covers GitHub issue and PR numbers, including those in other repositories, "
                      "in terminal messages, on GitHub and in repository documents."),
            ("numbering inside a text", "Numbering inside a text isn't covered, such as items, finding labels, "
                                        "rounds and section numbers."),
            ("existing text", "Existing comments, issues, PRs and commits aren't rewritten. Other documents and "
                              "code comments follow this section when the relevant text is next edited."),
            ("type words", "Write \"PR\" for a PR. For an issue, write the most specific of \"ticket\", \"spec\", "
                           "\"map\" and \"miss record\". If none fits or you aren't sure, write \"issue\"."),
            ("no marks", "Add no symbols, prefixes or abbreviations."),
            ("first mention", "Put the type word before a number's first mention in each text. A title, list item "
                              "or table row counts as a separate text. Later mentions may omit the word."),
            ("shared word", "Consecutive numbers of one type may share a word, as in `ticket #41, #42`. "
                            "Different types each need their own."),
            ("terminal", "In terminal messages to habit, the first mention also says what the item is in a "
                         "few words, without copying a long title. Commands and start instructions meant for "
                         "pasting are exempt."),
            ("other repositories", "Every mention names the repository, later ones included."),
            ("other repositories on GitHub", "On GitHub and in repository documents, put the type word before the "
                                             "full `owner/repository#n` form, or use a full link whose visible "
                                             "text names the repository."),
            ("a description isn't enough", "On GitHub, a description with a bare number isn't enough: the number "
                                           "still links to the repository it is posted in."),
            ("other repositories in the terminal", "In the terminal, give the repository name, type and number."),
            ("exact quotes", "A quote from another repository with a bare number keeps its exact characters, goes "
                             "in code formatting, which GitHub doesn't link, and has its source repository named "
                             "beside it."),
            ("unchanged formats", "These formats stay exactly as they are: "
                                  "- issue-closing lines; "
                                  "- the `Risk:` and `Reverts:` lines; "
                                  "- miss record titles, field names and field order, and the values of their "
                                  "`Merged PR` and `Bug issue` fields; "
                                  "- start instructions, whose labels already give the type; "
                                  "- skill arguments, where the skill determines the type."),
            ("Observed", "`Observed` text that a person or session writes follows this section. Text copied from "
                         "Merge watch stays exact, because Merge watch compares whole observations to avoid "
                         "duplicate records."),
        ):
            with self.subTest(part=part):
                self.assertEqual(tracker.count(clause), 1)
                self.assertIn(clause, self.flat_section(REFERENCES))

    def test_agents_file_states_the_main_requirement_and_points_to_the_rule(self):
        agents = flat(self.text("AGENTS.md"))
        with self.subTest("pointer"):
            self.assertIn(
                "- **References**: give an issue or PR number's type at first mention; if it's another "
                "repository's, name that repository every time (`issue-tracker.md`, Issue and PR references).",
                self.flat_section(TALKING),
            )
        with self.subTest("one pointer"):
            self.assertEqual(agents.count("Issue and PR references"), 1)
        for detail in ("miss record\"", "owner/repository#n", "code formatting", "separate text", "gh issue view"):
            with self.subTest(detail=detail):
                self.assertNotIn(detail, agents)

    # habit raised this limit from 12288 until #407 compresses the file and #408 locks it:
    # "临时放宽上限 (Recommended)" (https://github.com/Habit130/agent-repo-governance/issues/406#issuecomment-7369955285).
    AGENTS_BUDGET = 12352

    def test_agents_file_fits_its_budget_and_one_more_byte_fails(self):
        text = self.text("AGENTS.md")
        self.assertLessEqual(budgeted_bytes(text), self.AGENTS_BUDGET)
        before, after = text.split(END_MARKER, 1)
        padding = "x" * (self.AGENTS_BUDGET - budgeted_bytes(text))
        self.assertEqual(budgeted_bytes(before + padding + END_MARKER + after), self.AGENTS_BUDGET)
        with self.assertRaises(AssertionError):
            self.assertLessEqual(budgeted_bytes(before + padding + "x" + END_MARKER + after), self.AGENTS_BUDGET)

    def test_the_builder_steps_hold_the_title_rule(self):
        steps = self.flat_section(STEPS)
        for part, clause in (
            ("no ticket number at the end", "Never end commit/PR title with a ticket number; "
                                            "GitHub adds PR number on squash."),
            ("the body", "Close ticket in PR body (or name spec/map for Planner's docs PR)."),
            ("other items", "Title references follow `issue-tracker.md`, Issue and PR references;"),
            ("revert titles", "keep quoted revert titles unchanged."),
            ("the PR title", "**Open the PR**: push, title per step 5, fill "
                             "`.github/PULL_REQUEST_TEMPLATE.md`"),
        ):
            with self.subTest(part=part):
                self.assertEqual(steps.count(clause), 1)
        self.assertIn("Follow `builder.md`, steps 3 to 9", flat(self.text("docs/agents/planner.md")))

    def test_waiting_conditions_name_what_must_happen(self):
        planner = flat(self.text("docs/agents/planner.md"))
        for condition, clause in (
            ("dispatch", 'and condition (`"after ticket #n\'s PR merges"`, `"beside ticket #n"`, '
                         'or for a results-comment ticket, `"after ticket #n is complete"`).'),
            ("blocker", "schedule tester from updated default branch after blocker's PR merges."),
            ("release", "if any ticket Risk notes name a release, place class retro last "
                        "(after that ticket's PR merges);"),
        ):
            with self.subTest(condition=condition):
                self.assertEqual(planner.count(clause), 1)
        for old in ("after #n merges", "beside #n", "the blocker merges", "that release merges"):
            with self.subTest(old=old):
                self.assertNotIn(old, planner)

    def test_handoff_examples_give_types_and_short_descriptions(self):
        examples = self.flat_section(EXAMPLES)
        for mention in (
            "A start request for a retro on miss record #51,",
            "Builder → habit：miss record #51（导出漏掉午夜后的记录）已记录",
            "Builder → habit：PR #57（修正导出的日期范围）已开",
            "Builder → habit：PR #58（更改导出规则）已开",
            "Reviewer → habit：PR #57（修正导出的日期范围）clear",
            "Planner → habit：spec #40（改进导出功能）的三张 ticket 已批准，派发计划也已写在 #40 上。",
            "1. ticket #41（按日期导出），现在即可派发。",
            "2. ticket #42（按标签筛选），按派发计划与 ticket #41（按日期导出）并行。",
            "3. ticket #43（导出说明文档），在 ticket #41（按日期导出）的 PR merge 之后。",
        ):
            with self.subTest(mention=mention):
                self.assertEqual(examples.count(mention), 1)
        for old in ("miss #51", "1. #41", "2. #42", "3. #43", "与 #41", "#41 merge"):
            with self.subTest(old=old):
                self.assertNotIn(old, examples)
        for kept in (
            "retro #51 Role: Planner. Issue: #51.",
            "Role: Builder. Ticket: #41. Skills: tdd.",
            "Role: Builder. Ticket: #42. Skills: tdd.",
            "Role: Builder. Ticket: #43. Skills: tdd, pr.",
            "Role: Reviewer. PR: #57. Skills: code-review.",
            "Role: Reviewer. PR: #58. Skills: code-review.",
        ):
            with self.subTest(kept=kept):
                self.assertEqual(examples.count(kept), 1)

    def test_miss_record_examples_type_session_text_and_keep_merge_watch_records(self):
        examples = Section(TRACKER, "### Examples").read(self.text(TRACKER))
        with self.subTest("session text"):
            self.assertIn("Observed: issue #51 reports exports dropping entries logged after midnight; triage "
                          "traced it to PR #37's date handling.\n", examples)
        for old in ("Observed: #51", "traced it to #37"):
            with self.subTest(old=old):
                self.assertNotIn(old, examples)
        for kept in (
            "in a review comment on the open PR #58.\n",
            "titled `Miss: process miss, missing-review in #42`",
            "Merged PR: #42\nKind: process miss\nCategory: missing-review\nObserved: Merged head "
            "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b, declared medium, lacks: bot-1, merge-summary.\n"
            "Found by: Merge watch\nBug issue: none\n",
            "titled `Miss: escape, bug in #37`",
            "Merged PR: #37\nKind: escape\nCategory: bug\nObserved: ",
            "Found by: Planner\nBug issue: #51\n",
        ):
            with self.subTest(kept=kept):
                self.assertIn(kept, examples)

    def test_exact_formats_are_unchanged(self):
        for path, kept in (
            ("AGENTS.md", "Role: Builder. Ticket: #<n>. Skills: tdd.\n"),
            ("AGENTS.md", "implement-spec\n  Role: Builder. Spec: #322. Skills: tdd, research, writing-for-agents.\n"),
            ("docs/agents/reviewer.md", "\nRole: Reviewer. PR: #<n>. Skills: code-review. Post on the PR: "),
            ("docs/agents/planner.md", "\nretro #<miss>\nRole: Planner. Issue: #<miss>.\n"),
            (".github/PULL_REQUEST_TEMPLATE.md", "\nCloses #<ticket>\n\nRisk: <low|medium|high> — <reason>\n"),
            (TRACKER, "The title is `Miss: <kind>, <category>`, followed by ` in #<n>` when the record names a\n"
                      "merged PR.\n"),
            (TRACKER, "\nMerged PR: <#n | none>\nKind: <escape | process miss>\nCategory: <category>\n"
                      "Observed: <one line: what was seen, with links and full commit SHAs>\n"
                      "Found by: <Merge watch | Planner | Builder | Reviewer | habit>\nBug issue: <#n | none>\n"),
        ):
            with self.subTest(path=path, kept=kept):
                self.assertEqual(self.text(path).count(kept), 1)
