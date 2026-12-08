"""Version 9 Initialize review boundaries as read by a governed repository (#469).

When exact comparison proves an Initialize PR's fixed content equal to the released
templates, reviews judge only the variable outputs, fixed content alone triggers no
security review, and an incidental fixed-content finding routes upstream without blocking.
"""

from pathlib import Path
import re

from materialized_version_support import VersionThreeRendered, flat
from policy_text import Section


REVIEW = "docs/agents/review.md"
INITIALIZE = Section(REVIEW, "## Initialize")
SECURITY = Section(REVIEW, "## Security review")
REVIEWER_STEPS = Section("docs/agents/reviewer.md", "## Steps")

CONDITION = ("For an Initialize PR whose evidence comment records exact comparison with no differences "
             "on the head:")
SCOPE = ("Reviews judge confirmed values, repository-owned content, untouched product files, "
         "Verification evidence and revert instructions, not proven-equal fixed content.")
ROUTING = ("For any review's fixed-content finding, Builder opens or links an open `needs-triage` issue in "
           "`Habit130/agent-repo-governance` covering it and answers \"Not fixing:\" citing the comparison.")
ACCEPTANCE = ("Reviewer accepts it as non-blocking only after confirming the comparison and the issue "
              "on the head.")
BLOCKING = ("An immediately exploitable HIGH security defect or a hard failure that breaks this Initialize "
            "stays Important; escalate to habit.")
FALLBACK = "A failing or missing comparison keeps the other rules."
TRIGGER = ("When [Initialize](#initialize) applies, proven-equal fixed content never triggers it; "
           "only repository-owned authentication, privacy or secret-handling changes do.")
GENERAL_TRIGGER = ("At high, when authentication, privacy or secret handling is involved, "
                   "Reviewer runs a security-review subagent")
POINTER = "at Initialize, `review.md`, Initialize."
EXCEPTION = (ROUTING, ACCEPTANCE, BLOCKING, "proven-equal fixed content")


class VersionNineInitializeReview(VersionThreeRendered):
    VERSION = 9

    def read(self, section):
        return flat(section.read(self.text(section.path)))

    def test_scope_names_every_variable_output_under_the_comparison_condition(self):
        rule = self.read(INITIALIZE)
        for clause in (CONDITION, SCOPE, FALLBACK):
            self.assertIn(clause, rule)
        self.assertLess(rule.index(CONDITION), rule.index(SCOPE))
        # The condition opens the section, so every rule in it depends on the comparison.
        self.assertTrue(rule.startswith("## Initialize " + CONDITION), rule)

    def test_fixed_content_findings_route_upstream_and_the_reviewer_verifies_both_facts(self):
        rule = self.read(INITIALIZE)
        positions = [rule.index(clause) for clause in (CONDITION, ROUTING, ACCEPTANCE, BLOCKING, FALLBACK)]
        self.assertEqual(positions, sorted(positions))

    def test_the_rule_is_uniform_for_every_governed_repository(self):
        rule = self.read(INITIALIZE) + " " + self.read(SECURITY)
        self.assertNotRegex(rule.lower(), r"sandbox|@@|tally")
        # The upstream repository is named literally; a bare number would resolve locally.
        self.assertNotRegex(rule, r"(?<![\w/])#\d")

    def test_security_review_applicability_excludes_proven_equal_fixed_content_only(self):
        rule = self.read(SECURITY)
        self.assertIn(TRIGGER, rule)
        # The general trigger stays first and unchanged for every other PR and a failed comparison.
        self.assertLess(rule.index(GENERAL_TRIGGER), rule.index(TRIGGER))
        # The exemption links to the section whose opening condition and fallback bound it.
        initialize = self.read(INITIALIZE)
        self.assertTrue(initialize.startswith("## Initialize " + CONDITION), initialize)
        self.assertTrue(initialize.endswith(FALLBACK), initialize)

    def test_answering_and_reviewer_rules_point_to_the_one_canonical_home(self):
        important, = (line for line in self.text(REVIEW).splitlines() if line.startswith("| Important |"))
        self.assertTrue(important.endswith("At Initialize, see [Initialize](#initialize). |"), important)
        steps = self.read(REVIEWER_STEPS)
        review_in_full = steps.split("5. **Review in full**", 1)[1].split("6. **", 1)[0]
        self.assertIn(POINTER, review_in_full)

    def test_the_exception_is_stated_once(self):
        homes = []
        for path in Path(self.dest).rglob("*"):
            if path.is_file() and path.suffix in (".md", ".py", ".sh", ".yml"):
                text = flat(path.read_text(encoding="utf-8"))
                for clause in EXCEPTION:
                    homes.extend((path.relative_to(self.dest).as_posix(), clause)
                                 for _ in re.finditer(re.escape(clause), text))
        # The Security review trigger names the same proof once more, by link to its home.
        self.assertCountEqual(homes, [(REVIEW, clause) for clause in EXCEPTION] +
                              [(REVIEW, "proven-equal fixed content")])
