"""Rendered fixed Markdown and role startup budgets, set from the version 7 tally render."""

import re
import unittest

import support
from draft_counterparts import draft_version
from govlib import store
from materialized_version_support import VersionThreeRendered, flat
from policy_text import Section
from test_materialized_version_six_antigravity import budgeted_bytes


TRACKER_PATH = "docs/agents/issue-tracker.md"
TICKET_RULES = Section(TRACKER_PATH, "## Ticket and spec rules")
CLOSING_A_SPEC = Section(TRACKER_PATH, "### Closing a spec")
TRACKER = "[Ticket and spec rules](issue-tracker.md#ticket-and-spec-rules)"
REVIEW = "all of `review.md`"
BUILD = "`docs/agents/build.md`"
TICKET = "the ticket and its spec if it has one"

# The main Read list is checked verbatim and measured. The later Reviewer scope instruction
# adds one fixed tracker subsection below. A list edit must change the measurement too.
LISTS = {
    "Planner": (("`AGENTS.md`", "this file", TRACKER), " and "),
    "Builder": (("`AGENTS.md`", "this file", REVIEW, TRACKER, BUILD, TICKET), ", "),
    "Reviewer": (("`AGENTS.md`", "this file", REVIEW), " and "),
}
# PR data in these later steps adds no fixed bytes. The following ticket-scope pointer does.
REVIEWER_ORDER = (
    "Before reading the diff, check the PR's declared tier and evidence comment as step 1 says. "
    "After that check, read the diff, ticket and spec, and the review bots' findings with the Builder's answers."
)
# Literal caps allow 5% growth over the landed tally render.
LIMITS = {"Planner": 20687, "Builder": 34618, "Reviewer": 27586}
FIXED_MARKDOWN_LIMIT = 88008


LATER_READING = ("Before exploring the project, read `domain.md`. "
                 "Before a mid-session request or final handoff, read `handoff.md`.")
REVIEWER_SCOPE = ("For the set of tickets this PR covers, follow "
                  "[Closing a spec](issue-tracker.md#closing-a-spec).")
START_END = {"Planner": "## Entry points", "Builder": "2. **Claim**", "Reviewer": "2. **Pin the head.**"}


COMMON_ROUTES = (
    "Then read `docs/agents/planner.md`, `docs/agents/builder.md` or `docs/agents/reviewer.md`.",
    "No role: read-only; habit's change request makes it a Builder (`builder.md`, A direct request).",
    "only a fresh first-message paste is verified (`.claude/CLAUDE.md`, Claude Code).",
    "PR waiting: `.claude/CLAUDE.md`, Waiting.",
    "With habit's whole-spec approval, use [`implement-spec`](docs/agents/builder.md#whole-spec-delivery).",
)


def check_start_scope(role, body, listed, agents):
    region = flat(body.split("\n" + START_END[role], 1)[0])
    if LATER_READING not in region:
        raise AssertionError(f"{role} start list changed: later reading must be conditional")
    remaining = region.replace(listed, "", 1).replace(LATER_READING, "", 1)
    if role == "Reviewer":
        if remaining.count(REVIEWER_SCOPE) != 1:
            raise AssertionError("Reviewer start list changed: expected one Closing a spec instruction")
        remaining = remaining.replace(REVIEWER_SCOPE, "", 1)
        # Step 1 reads the PR comment itself. Its pointer identifies the format.
        remaining = remaining.replace("Read the Builder marks in the [evidence comment](builder.md#evidence-comment)", "", 1)
    common = flat(agents.split("\n## Flow at a glance", 1)[0])
    for route in COMMON_ROUTES:
        common = common.replace(route, "", 1)
    remaining += " " + common
    # Navigation to a whole file already read costs no additional bytes. A reference
    # to the partially read tracker outside its declared scope still needs accounting.
    whole_files = {"AGENTS.md", role.lower() + ".md"}
    if REVIEW in LISTS[role][0]:
        whole_files.add("review.md")
    references = set(re.findall(r"[\w./-]+\.md", remaining))
    unmeasured = references - whole_files
    if unmeasured:
        raise AssertionError(f"{role} start list changed: unmeasured startup references {sorted(unmeasured)}")


def start_list(role, body):
    if role == "Builder":
        return flat(Section("builder.md", "## Steps").read(body).split("1. **Read** ", 1)[1].split("\n2. ", 1)[0])
    if role == "Planner":
        return flat(body.split("\n# Planner\n", 1)[1].split("Before exploring", 1)[0]).removeprefix("Read ")
    start = Section("reviewer.md", "## Start").read(body)
    reading = flat(start.split("follow Escalations.", 1)[1].split("For the set", 1)[0])
    if not reading.endswith(" " + REVIEWER_ORDER):
        raise AssertionError(f"Reviewer start list changed: {reading!r}")
    return reading.removesuffix(" " + REVIEWER_ORDER).removeprefix("Read ")


def section_bytes(section, read):
    return len((section.read(read(section.path)) + "\n").encode("utf-8"))


def start_size(role, read):
    parts, conjunction = LISTS[role]
    body = read("docs/agents/" + role.lower() + ".md")
    actual = start_list(role, body)
    expected = ", ".join(parts[:-1]) + conjunction + parts[-1] + "."
    if actual != expected:
        raise AssertionError(f"{role} start list changed: {actual!r}; measured list: {expected!r}")
    agents = read("AGENTS.md")
    check_start_scope(role, body, expected, agents)
    size = section_bytes(CLOSING_A_SPEC, read) if role == "Reviewer" else 0
    for part in parts:
        if part == "`AGENTS.md`":
            size += budgeted_bytes(agents)
        elif part == "this file":
            size += len(body.encode("utf-8"))
        elif part == REVIEW:
            size += len(read("docs/agents/review.md").encode("utf-8"))
        elif part == TRACKER:
            size += section_bytes(TICKET_RULES, read)
        elif part not in (BUILD, TICKET):
            raise AssertionError(f"{role}: unmeasured start-list item {part!r}")
    return size


def fixed_markdown_size(templates, read):
    """Count generated Markdown, including the build skeleton. Exclude repository-owned tails."""
    total = 0
    for entry in templates:
        path = entry["path"]
        if path.endswith(".md"):
            body = read(path)
            total += budgeted_bytes(body) if entry["class"] == "fixed part" else len(body.encode("utf-8"))
    return total


def check_size(name, size, limit):
    if size > limit:
        raise AssertionError(f"{name}: {size} bytes exceeds the {limit}-byte limit. Delete as much as was added, "
                             "or raise the limit in this PR with habit's approval quoted. "
                             "Never drop a necessary condition.")


def check_limit(role, read):
    check_size(role, start_size(role, read), LIMITS[role])


class VersionSevenBudgetChecks:
    """Run the v7 ceilings on both its permanent render and the current draft."""

    def test_required_reading_fits(self):
        for role in LISTS:
            with self.subTest(role=role):
                check_limit(role, self.text)

    def test_one_byte_over_each_limit(self):
        for role, limit in LIMITS.items():
            path = "docs/agents/" + role.lower() + ".md"
            padding = "x" * (limit - start_size(role, self.text))

            def padded(name):
                return self.text(name) + (padding if name == path else "")

            with self.subTest(role=role):
                check_limit(role, padded)
                padding += "x"
                with self.assertRaises(AssertionError) as caught:
                    check_limit(role, padded)
                self.assertEqual(str(caught.exception),
                                 f"{role}: {limit + 1} bytes exceeds the {limit}-byte limit. Delete as much as was "
                                 "added, or raise the limit in this PR with habit's approval quoted. "
                                 "Never drop a necessary condition.")

    def test_fixed_markdown_fits_and_one_extra_byte_fails(self):
        templates = store.Store(support.REAL_STORE).manifest(self.VERSION)["templates"]
        size = fixed_markdown_size(templates, self.text)
        check_size("Fixed Markdown", size, FIXED_MARKDOWN_LIMIT)
        padding = "x" * (FIXED_MARKDOWN_LIMIT - size)

        def padded(path):
            text = self.text(path)
            return text + padding if path == "docs/agents/handoff.md" else text

        self.assertEqual(fixed_markdown_size(templates, padded), FIXED_MARKDOWN_LIMIT)
        padding += "x"
        with self.assertRaisesRegex(AssertionError, f"Fixed Markdown: {FIXED_MARKDOWN_LIMIT + 1} bytes exceeds"):
            check_size("Fixed Markdown", fixed_markdown_size(templates, padded), FIXED_MARKDOWN_LIMIT)

    def test_total_counts_new_topics_skeleton_and_only_fixed_parts_of_mixed_files(self):
        templates = store.Store(support.REAL_STORE).manifest(self.VERSION)["templates"]
        actual = fixed_markdown_size(templates, self.text)

        def planted(path):
            if path == "docs/agents/new-topic.md":
                return "é"
            text = self.text(path)
            if path in ("AGENTS.md", ".claude/CLAUDE.md"):
                return text.replace("<!-- governance:end -->", "é<!-- governance:end -->") + "owned"
            if path == "docs/agents/build.md":
                return text + "é"
            return text

        extended = templates + [{"path": "docs/agents/new-topic.md", "class": "fixed"}]
        self.assertEqual(fixed_markdown_size(extended, planted) - actual, 8)


@unittest.skipIf(draft_version() is None, "store has no draft")
class StartReadingLimits(VersionSevenBudgetChecks, VersionThreeRendered):
    VERSION = draft_version()

    def test_each_list_rejects_an_uncounted_required_topic(self):
        for role in LISTS:
            def planted(path):
                text = self.text(path)
                if path == "docs/agents/" + role.lower() + ".md":
                    text = text.replace("`AGENTS.md`, this file", "`AGENTS.md`, `merge-summary.md`, this file", 1)
                return text
            with self.subTest(role=role), self.assertRaisesRegex(AssertionError, role + " start list changed"):
                start_size(role, planted)

    def test_reviewer_later_start_reading_cannot_add_an_uncounted_topic(self):
        def planted(path):
            return self.text(path).replace("After that check, read the diff,",
                                           "After that check, read `merge-summary.md`, the diff,")
        with self.assertRaisesRegex(AssertionError, "Reviewer start list changed"):
            start_size("Reviewer", planted)

    def test_additions_elsewhere_in_each_startup_region_cannot_escape_the_measurement(self):
        for role, position in (("Builder", "## Steps"), ("Planner", "Before exploring"),
                               ("Reviewer", "For separate context"), ("Reviewer", "state your own mark")):
            def planted(path):
                return self.text(path).replace(position, "At startup read `merge-summary.md`.\n\n" + position, 1)
            with self.subTest(role=role), self.assertRaisesRegex(AssertionError, role + " start list changed"):
                start_size(role, planted)

    def test_a_new_common_start_reference_reaches_each_role(self):
        def planted(path):
            text = self.text(path)
            if path == "AGENTS.md":
                return text.replace("## How to start\n", "## How to start\nRead `merge-summary.md`.\n")
            return text
        for role in LISTS:
            with self.subTest(role=role), self.assertRaisesRegex(AssertionError, role + " start list changed"):
                start_size(role, planted)

    def test_reviewer_counts_the_referenced_closure_section_once(self):
        path = "docs/agents/issue-tracker.md"
        for marker, expected in (("### Closing a spec", 1), ("### Results-comment delivery", 0)):
            def planted(name):
                text = self.text(name)
                return text.replace(marker + "\n", marker + "\nx", 1) if name == path else text

            with self.subTest(section=marker):
                self.assertEqual(start_size("Reviewer", planted) - start_size("Reviewer", self.text), expected)

    def test_only_required_fixed_bytes_count(self):
        def plant(path):
            text = self.text(path)
            if path.endswith("issue-tracker.md"):
                return text.replace("## Ticket and spec rules\n", "## Ticket and spec rules\né\n", 1) + "outside"
            if path.endswith("/review.md"):
                return text + "12345"
            if path in ("AGENTS.md", "docs/agents/build.md", "docs/agents/merge-summary.md",
                        "docs/agents/after-merge.md", "docs/agents/review-bots.md"):
                return text + "out of scope"
            return text
        for role, delta in (("Planner", 3), ("Builder", 8), ("Reviewer", 5)):
            with self.subTest(role=role):
                self.assertEqual(start_size(role, plant) - start_size(role, self.text), delta)
