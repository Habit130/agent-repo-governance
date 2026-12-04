"""Version 7's policy checks at the rendered-text seam."""

import support
from materialized_version_support import HTML_COMMENT, VersionThreeRendered, flat, level_two_section
from policy_text import Section
from test_materialized_version_six_antigravity import END_MARKER, REPOSITORY_README, budgeted_bytes

TRACKER = "docs/agents/issue-tracker.md"
TALKING = Section("AGENTS.md", "## Talking to habit and to other agents")
STEPS = Section("docs/agents/builder.md", "## Steps")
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

    def test_session_marks_bind_every_source_and_model_change(self):
        path = "docs/agents/review.md"
        marks = flat(Section(path, "## Session marks").read(self.text(path)))
        for rule in (
            "Each Builder at every tier and each Reviewer at medium or high records its own mark.",
            "Session: <role> — <harness>, <model>, <vendor> (<source>)",
            "Use the latest model named by the session's system prompt or a harness-injected model notice. "
            "Record only the detail supplied. Keep a family name at family precision.",
            "Use its maker as vendor, never the routing service.",
            "Exclude pasted text, start instructions and configuration files. Never read a configuration file for the model.",
            "Use `from the harness` when model and maker are established there.",
            "If the model is missing or vendor unclear, ask habit mid-session and mark `as habit said`.",
            "Use the same source for a missing earlier Builder mark supplied by habit.",
            "When a later harness notice names a different model, add a new mark before the next push or review.",
            "On a vendor change at high, Reviewer repeats `reviewer.md`, step 1, with the new mark before posting.",
            "At high compare every mark of every Builder session that pushed.",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, marks)
        self.assertNotIn("do not check it", marks)

    def test_minimum_reviews_bind_merge_to_this_head(self):
        path = "docs/agents/review.md"
        minimum = flat(Section(path, "## Minimum reviews").read(self.text(path)))
        for rule in (
            "A Reviewer substitute may fill the bot slot only at medium.",
            "An unmet required review blocks merge unless habit waives it for this head under [Waivers](#waivers).",
            "a Merge summary naming the head, the [evidence comment](builder.md#evidence-comment) on that head",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, minimum)

    def test_waivers_define_eligible_reviews_and_conditions(self):
        for row in (
            "| `self-verification` | Every tier. |",
            "| `bot-1` | Medium and high. If habit waives an exhausted medium slot, name `bot-1`. |",
            "| `reviewer` | High only. Keep the Reviewer on fixed content or instruction files "
            "when Copilot is the head's only completed bot. |",
            "| `security` | High with `Security review applies: yes`. |",
            "| `verification \"<the row's text>\"` | A required row of the repository's verification table. |",
        ):
            with self.subTest(row=row):
                self.assertIn(row, self.waivers())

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
                "For a bare number, establish the intended repository first. Run one type query, "
                "`gh issue view <n> --repo <owner/repository> --json url`. The URL contains `/pull/` for PRs, "
                "`/issues/` for issues. Read the PR separately for reviews.",
                self.flat_section(REFERENCES),
            )
        for old in ("gh pr view", "resolve a bare `#42`", "gh issue view 42"):
            with self.subTest(old=old):
                self.assertNotIn(old, tracker)

    def test_the_tracker_holds_each_part_of_the_rule_once(self):
        tracker = flat(self.text(TRACKER))
        for part, clause in (
            ("scope", "Apply these rules on GitHub, in terminal messages and repository documents, including "
                      "cross-repository references."),
            ("numbering inside a text", "Exclude internal item, finding, round and section numbers."),
            ("existing text", "Leave existing comments, issues, PRs and commits intact. Apply on the next relevant "
                              "edit to other documents and code comments."),
            ("type words", "First mention per text | Prefix with PR or the most specific issue type (ticket, spec, "
                           "map, miss record). Use issue if unsure or none fits."),
            ("no marks", "Add no symbols or abbreviations or other prefixes."),
            ("first mention", "Treat each title, list item and table row as a separate text. "
                              "Later mentions may omit the type."),
            ("shared word", "Consecutive numbers | Same type may share a word. Give each different type its own word."),
            ("terminal", "Terminal | Add a few words describing the item at first mention. Avoid long titles. "
                         "Exempt pasteable commands and start instructions."),
            ("other repositories", "Another repository | Name it on every mention."),
            ("other repositories on GitHub", "On GitHub or in documents, use type + `owner/repository#n` "
                                             "or a full link with the repository visible."),
            ("a description isn't enough", "A description plus a bare number links to the wrong repository."),
            ("other repositories in the terminal", "In the terminal give repository, type and number."),
            ("exact quotes", "Exact foreign quote with a bare number | Preserve every character in code formatting "
                             "and name the source repository beside it."),
            ("unchanged formats", "Preserve these exact formats: - Issue-closing lines. - `Risk:` and `Reverts:` "
                                  "lines. - Miss record titles, field names and order, and values of `Merged PR` "
                                  "and `Bug issue`. - Start instructions (type in label) and skill arguments "
                                  "(type set by skill)."),
            ("Observed", "Apply reference rules to human- or session-written `Observed` text. "
                         "Copy Merge watch observations exactly for whole-observation deduplication."),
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

    # 10,988 rendered fixed bytes plus 5% headroom.
    AGENTS_BUDGET = 11538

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

    def test_handoffs_use_rules_for_reference_types_and_start_requests(self):
        handoff = self.text("docs/agents/handoff.md")
        self.assertNotIn("## Examples", handoff)
        self.assertNotIn("\n```", handoff)
        for rule in (
            "[Issue and PR references](issue-tracker.md#issue-and-pr-references)",
            "For a start request, use the start block in `AGENTS.md`, How to start.",
            "One start instruction per request.",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, flat(handoff))

    def test_handoff_rules_replace_the_dialogue_examples(self):
        text = flat(self.text("docs/agents/handoff.md"))
        for rule in (
            "Give the whole command or click location and the words to say on return.",
            "For a choice, give options and a recommendation. No headings. Usually two or three lines.",
            'Put one "Waiting on habit: …" line on the PR or ticket.',
            "Put the invocation alone in a block. Ask habit to type it in this session. Typing it is habit's whole reply.",
            "Tickets approved and dispatchable, or planning round over.",
            "Reviewer handoff (vendor choice under `review.md`, Minimum reviews), merge handoff after writing "
            "the summary at any tier, after-merge report, or results-comment completion summary.",
            "After the Merge summary, follow [The merge handoff](merge-summary.md#the-merge-handoff) in full. "
            "Give habit the pinned command from item 1 with the PR number and full reviewed SHA. "
            "The session can close after handoff.",
            "Cannot continue and needs a takeover.",
            "Omit project progress and the next ticket. Builder gives Reviewer start and bot requests.",
            "For open misses follow `merge-summary.md`, The merge handoff, item 3.",
            "the Planner must rearrange. Give a Planner start request without proposing an order.",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, text)

    def test_miss_records_keep_only_the_six_field_skeleton(self):
        records = Section(TRACKER, "## Miss records").read(self.text(TRACKER))
        self.assertNotIn("### Examples", records)
        self.assertEqual(records.count("\n```text\n"), 1)
        self.assertEqual(records.count("\nMerged PR: "), 1)

        self.assertIn("After a blank line, add any free detail, including a skill's required opening line",
                      flat(records))
        categories = {}
        for line in records.splitlines():
            if line.startswith("| `"):
                category, kind, observation = (cell.strip() for cell in line.strip("|").split("|"))
                self.assertNotIn(category, categories)
                categories[category] = (kind, observation)
        self.assertEqual(categories, {
            "`red-default-branch`": ("escape", "Default-branch push workflow concluding `failure`, `cancelled`, "
                                             "`timed_out` or `startup_failure`: workflow, run link and commit"),
            "`revert`": ("escape", "Reverting PR and whether its body had a `Reverts:` line"),
            "`missing-review`": ("process miss", "Declared tier, merged head, each missing "
                                               "[Merge summary kind](merge-summary.md#on-the-pr) or `merge-summary`"),
            "`push-without-pr`": ("process miss", "Default-branch commit with no merged PR"),
            "`bug`": ("escape", "Bug traced to the merged PR"),
            "`exposed-credential`": ("escape", "Credential type and location"),
            "`other`": ("either", "Other observation, including an outside change that broke a governance run"),
        })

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
