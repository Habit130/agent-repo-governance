"""Version 8 handoff and review rules as read by a governed repository."""

import ast
from itertools import product
import json
from pathlib import Path
import re
import runpy
import unittest

import materialized
from draft_counterparts import draft_version
from merge_watch_companion import _load_watch_template
import support
from govlib import render, store
from materialized_version_support import (
    ROLE_FILES, TRIAGE_LABELS, VersionThreeRendered, comment_line_failures, flat, label_mismatches,
    skill_mismatches, triage_role_failures,
)
from policy_text import Section
from target_state import target_ruleset


class VersionEightPolicy(VersionThreeRendered):
    VERSION = 8

    def test_confirmed_pure_reverts_take_the_low_path(self):
        section = Section("docs/agents/builder.md", "## Pure reverts")
        rule = section.read(self.text(section.path))
        self.assertIn("Use low for a confirmed pure revert, including on sensitive paths.", rule)
        self.assertIn("[gate contract](../../.github/governance/gate.py)", rule)

    def test_broken_gate_escalation_names_history_bypass_actors(self):
        case = json.loads(Path(support.FIXTURES, "escalations", "history-bypass.json").read_text())
        self.assertEqual(target_ruleset("History")["bypass_actors"], case["bypass_actors"])
        section = Section("docs/agents/builder.md", "## Escalations")
        broken_gate, = (line for line in section.read(self.text(section.path)).splitlines()
                        if line.startswith("- **A broken gate or CI**"))
        self.assertIn(case["escalation"], broken_gate)

    def test_each_pinned_command_names_the_rendered_repository_pr_and_full_head(self):
        repository = "example/another-project"
        dest = self.path("other-repository")
        templates = store.Store(support.REAL_STORE)
        confirmed = dict(materialized.tally_fixture()["confirmed"], review_bots=["codex", "copilot"])
        render.render(templates, dest, repository, "main", confirmed, self.VERSION, allow_unreleased=True)
        seen = []
        for entry in templates.manifest(self.VERSION)["templates"]:
            body = Path(dest, entry["path"]).read_text()
            for command in re.findall(r"\bghm\s+pr\s+merge\b[^`\n]*", body):
                with self.subTest(path=entry["path"]):
                    self.assertEqual(command, f"ghm pr merge <n> --repo {repository} --admin --squash "
                                     "--match-head-commit <sha>")
                seen.append(entry["path"])
        self.assertIn("docs/agents/merge-summary.md", seen)
        self.assertIn("with the full head SHA", self.text("docs/agents/merge-summary.md"))

    def test_merge_handoff_records_then_confirms_before_releasing_the_command(self):
        section = Section("docs/agents/merge-summary.md", "## The merge handoff")
        handoff = flat(section.read(self.text(section.path)))
        steps = (
            "git ls-remote --exit-code origin HEAD",
            "handoff_recheck.py judge '<pr-number>' '<reviewed-head>'",
            "Record line 2 (JSON receipt) verbatim in the English PR Merge summary",
            "Immediately before handoff",
            "handoff_recheck.py confirm '<pr-number>' '<reviewed-head>'",
            "Hand over only on successful confirmation matching the recorded receipt.",
            "**The pinned merge command**",
        )
        positions = [handoff.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        self.assertIn("If the gate evidence predates this policy or its log expired, "
                      "obtain a fresh gate run on the current PR.", handoff)

    def test_security_findings_use_the_governance_threat_model(self):
        section = Section("docs/agents/review.md", "## Security review")
        rule = flat(section.read(self.text(section.path)))
        for clause in ("Judge findings against plausible mistakes by sessions using habit's account or the agent account.",
                       "Deliberate misuse by either trusted account is outside the threat model.",
                       "Outside authors, outside PRs and untrusted user, PR and network input are in scope."):
            self.assertIn(clause, rule)


def table_rows(section):
    """Data cells in the Markdown tables, omitting their headings and separators."""
    rows = []
    in_table = False
    for line in section.splitlines():
        if not line.startswith("|"):
            in_table = False
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            in_table = True
        elif in_table:
            rows.append(cells)
    return rows


@unittest.skipIf(draft_version() is None, "store has no draft")
class DraftPolicyParity(VersionThreeRendered):
    VERSION = draft_version()

    def setUp(self):
        super().setUp()
        self.templates = store.Store(support.REAL_STORE)
        self.manifest = self.templates.manifest(self.VERSION)

    def section(self, path, heading):
        return Section(path, heading).read(self.text(path))

    def test_label_descriptions_and_triage_roles_match_the_manifest(self):
        labels = self.manifest["labels"]
        text = self.text(TRIAGE_LABELS)
        self.assertCountEqual([row[-2] for row in table_rows(text)],
                              ["`" + label["name"] + "`" for label in labels])
        self.assertEqual(label_mismatches(text, labels) + triage_role_failures(text, labels), [])

    def test_manifest_skills_are_the_union_of_the_three_roles(self):
        self.assertEqual(skill_mismatches(self.dest, self.manifest["relied_on_skills"]), [])

    def test_review_bot_names_and_waits_match_the_gate_watch_and_helper(self):
        watch = _load_watch_template(self.templates, self.VERSION)
        helper = Path(support.REPO, "machine/skills/wait-on-pr/wait_on_pr.py")
        durations = runpy.run_path(str(helper))["DURATIONS"]
        names_and_minutes = re.findall(r"(?m)^- \*\*Name\*\*: `([^`]+)`\. \*\*Wait\*\*: (\d+) minutes\.",
                                       self.text("docs/agents/review-bots.md"))
        names = [name for name, minutes in names_and_minutes]
        for providers in (self.manifest["review_bots"], watch.gate.REVIEW_BOTS, watch.PROVIDERS,
                          durations.keys() - {"role", "merge"}):
            self.assertCountEqual(names, providers)
        for name, minutes in names_and_minutes:
            self.assertEqual(int(minutes) * 60, durations[name], name)

    def test_common_entry_indexes_every_topic_and_the_record(self):
        index = self.section("AGENTS.md", "## Where to find more")
        indexed = [destination for _, destination in table_rows(index)]
        entries = [entry["path"] for entry in self.manifest["templates"]
                   if entry["class"] == "record" or
                   (entry["path"].endswith(".md") and entry["path"] not in ("AGENTS.md", ".claude/CLAUDE.md"))]
        self.assertCountEqual(indexed, ["`" + path + "`" for path in entries])

    def test_pr_template_keeps_gate_fields_outside_comments(self):
        text = self.text(".github/PULL_REQUEST_TEMPLATE.md")
        self.assertEqual(comment_line_failures(text, "PR template"), [])
        self.assertEqual(re.findall(r"(?m)^(?:Closes #|Risk:|Reverts:).*$", text),
                         ["Closes #<ticket>", "Risk: <low|medium|high> — <reason>"])

    def test_summary_declares_the_live_kinds_states_and_provider_domains(self):
        watch = _load_watch_template(self.templates, self.VERSION)
        section = self.section("docs/agents/merge-summary.md", "## On the PR")
        kinds, = [line for line in section.splitlines() if "(review.md#minimum-reviews)" in line]
        self.assertEqual(re.findall(r"(?<!\[)`([^`]+)`", kinds), list(watch.KINDS))
        states, = [line for line in section.splitlines() if "(review.md#waivers)" in line]
        self.assertEqual(set(re.findall(r"`([a-z-]+)`", states)), set(watch.OTHER_STATES))

        documented = set()
        for _, declaration in table_rows(section):
            for state, provider in re.findall(r"`([a-z-]+)\(([^)]+)\)`", declaration):
                documented.add((state, "provider" if provider.startswith("<") else provider))
        if self.VERSION >= 9:
            # Version 9 summaries declare only optional-bot completions; the historical
            # waived/unavailable/no-provider states stay parseable for older bases.
            expected = {("clear", "provider"), ("fallback", "provider")}
        else:
            expected = {(state, provider) for state, domain in watch.SLOT_STATES.items()
                        for provider in domain.split(" or ")}
        self.assertEqual(documented, expected)
        if self.VERSION < 9:
            self.assertIn(("no-provider", watch.NO_PROVIDER), documented)

    def test_waiver_examples_parse_for_each_listed_item(self):
        watch = _load_watch_template(self.templates, self.VERSION)
        section = self.section("docs/agents/review.md", "## Waivers")
        example, = re.findall(r"(?m)^\s*(Waiver: [^\n]+)$", section)
        items = [(item.strip("`"), rule.partition(".")[0]) for item, rule in table_rows(section)]
        verification = 'verification "<the row\'s text>"'
        waiver_kinds = [kind for kind in watch.KINDS if self.VERSION < 9 or kind != "bot-1"]
        self.assertCountEqual([item for item, _ in items], [*waiver_kinds, verification])
        head = "a" * 40
        for item, rule in items:
            with self.subTest(item=item):
                if item in watch.KINDS:
                    tiers = set(watch.REQUIRED) if rule == "Every tier" else set(
                        re.findall(r"\b(low|medium|high)\b", rule.lower()))
                    for tier in watch.REQUIRED:
                        for security_applies in (False, True):
                            conditional = "`Security review applies: yes`" in rule
                            documented = tier in tiers and (not conditional or security_applies)
                            self.assertEqual(documented, watch._waiver_eligible(tier, item, security_applies),
                                             (tier, item, security_applies))
                item = item.replace("<the row's text>", "Local checks")
                line = example.replace("<item>", item).replace("<full head sha>", head).replace("<reason>", "Test")
                match = watch.WAIVER.fullmatch(line)
                self.assertIsNotNone(match, line)
                self.assertEqual(match.groups(), (item, head, "Test"))
                self.assertIsNone(watch.WAIVER.fullmatch(line.replace(head, head[:7])))

    def test_six_field_opening_accepts_each_documented_automatic_record(self):
        watch = _load_watch_template(self.templates, self.VERSION)
        section = self.section("docs/agents/issue-tracker.md", "## Miss records")
        opening, = re.findall(r"```text\n(.*?)\n```", section, re.S)
        fields = [line.split(": ", 1) for line in opening.splitlines()]
        options = {key: value.removeprefix("<").removesuffix(">").split(" | ") for key, value in fields}
        self.assertCountEqual(options["Merged PR"], ["#n", "none"])
        self.assertCountEqual(options["Found by"], [watch.FOUND_BY, "habit", *(role.title() for role in ROLE_FILES)])
        kinds = {kind for _, kind, _ in table_rows(section)} - {"either"}
        self.assertCountEqual(options["Kind"], kinds)
        # Tracker bug records may link an issue. Automatic records use the documented "none" branch.
        self.assertCountEqual(options["Bug issue"], ["#n", "none"])
        emitted = watch.record(None, "escape", "revert", "Revert observed")["body"].rstrip("\n")
        self.assertIsNotNone(watch.RECORD_OPENING.fullmatch(emitted))
        self.assertEqual(dict(line.split(": ", 1) for line in emitted.splitlines())["Found by"], watch.FOUND_BY)
        for old, invalid in (("Found by: " + watch.FOUND_BY, "Found by: automation"),
                             ("Kind: escape", "Kind: unknown"), ("Merged PR: none", "Merged PR: 0"),
                             ("Bug issue: none", "Bug issue: #7")):
            with self.subTest(invalid=invalid):
                self.assertIsNone(watch.RECORD_OPENING.fullmatch(emitted.replace(old, invalid)))
        for merged, kind, finder in product(options["Merged PR"], options["Kind"], options["Found by"]):
            with self.subTest(merged=merged, kind=kind, finder=finder):
                number = 7 if merged == "#n" else None
                record = watch.record(number, kind, "example", "Observed example")["body"]
                values = dict(line.split(": ", 1) for line in record.splitlines())
                self.assertEqual(list(values), [key for key, _ in fields])
                values["Found by"] = finder
                lines = [f"{key}: {value}" for key, value in values.items()]
                match = watch.RECORD_OPENING.fullmatch("\n".join(lines))
                self.assertIsNotNone(match)
                self.assertEqual(match.groups(), (merged.replace("#n", "#7"), kind, "example", "Observed example"))
                for i in range(len(lines)):
                    self.assertIsNone(watch.RECORD_OPENING.fullmatch("\n".join(lines[:i] + lines[i + 1:])))

    def test_red_conclusions_and_automatic_categories_match_the_tracker(self):
        watch = _load_watch_template(self.templates, self.VERSION)
        section = self.section("docs/agents/issue-tracker.md", "## Miss records")
        categories = {name.strip("`"): (kind, description) for name, kind, description in table_rows(section)}
        red = re.findall(r"`([a-z_]+)`", categories["red-default-branch"][1])
        self.assertCountEqual(red, watch.RED)
        # The audit supplies the kind and category at each record() call; manual categories
        # belong to the tracker alone. Read the calls until the audit has a shared registry.
        calls = (node for node in ast.walk(ast.parse(self.text(".github/governance/merge_watch.py")))
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "record")
        automatic = {(ast.literal_eval(call.args[2]), ast.literal_eval(call.args[1])) for call in calls}
        manual = {"bug", "exposed-credential", "other"}
        self.assertEqual(automatic, {(name, kind) for name, (kind, _) in categories.items() if name not in manual})
