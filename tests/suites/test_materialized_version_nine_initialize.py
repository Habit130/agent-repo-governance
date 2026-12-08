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

CONDITION = ("For an Initialize PR whose head's evidence comment records a passing exact comparison "
             "with no differences:")
SCOPE = ("Reviews judge only confirmed values, repository-owned content, untouched product files, "
         "Verification evidence and revert instructions.")
ROUTING = ("For a bot's or Reviewer's fixed-content finding, Builder opens or links an open `needs-triage` "
           "issue in `Habit130/agent-repo-governance` covering it in public-safe terms and answers "
           "\"Not fixing:\" citing the comparison.")
ACCEPTANCE = "Reviewer accepts that answer only after confirming both."
BLOCKING = ("An immediately exploitable HIGH security defect, a hard failure that breaks Initialize or "
            "a finding no public issue can cover stays Important; escalate to habit.")
FALLBACK = "A failing or missing comparison keeps the other rules."
TRIGGER = ("Under [Initialize](#initialize), only changed repository-owned authentication, privacy or "
           "secret-handling code triggers it; its task skips proven-equal fixed content.")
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
        # The condition opens the section and the fallback closes it, bounding every rule between.
        self.assertTrue(rule.startswith("## Initialize " + CONDITION), rule)
        self.assertTrue(rule.endswith(FALLBACK), rule)
        # Fail closed: an aborted comparison records no differences either, so the exception needs a pass.
        self.assertIn("records a passing exact comparison with no differences:", rule)
        self.assertIn("A failing or missing comparison keeps", rule)

    def test_fixed_content_findings_route_upstream_and_the_reviewer_verifies_both_facts(self):
        rule = self.read(INITIALIZE)
        positions = [rule.index(clause) for clause in (CONDITION, ROUTING, ACCEPTANCE, BLOCKING, FALLBACK)]
        self.assertEqual(positions, sorted(positions))

    def test_the_rule_is_uniform_for_every_governed_repository(self):
        rule = self.read(INITIALIZE) + " " + self.read(SECURITY)
        self.assertNotRegex(rule.lower(), r"sandbox|@@|tally")
        # The upstream repository is named literally; a bare number would resolve locally.
        self.assertNotRegex(rule, r"(?<![\w/])#\d")

    def test_upstream_routing_is_limited_to_bot_and_reviewer_findings_in_public_safe_terms(self):
        rule = self.read(INITIALIZE)
        self.assertIn(ROUTING, rule)
        # Security-review and self-verification findings keep the ordinary disposition.
        self.assertNotRegex(rule, r"any review|security review's|self-verification")
        # Private Initialize evidence stays on the PR; an issue that cannot be public blocks.
        self.assertIn("in public-safe terms", rule)
        self.assertIn("or a finding no public issue can cover stays Important", rule)

    def test_security_review_applicability_excludes_proven_equal_fixed_content_only(self):
        rule = self.read(SECURITY)
        self.assertIn(TRIGGER, rule)
        # The general trigger stays first and unchanged for every other PR and a failed comparison.
        self.assertLess(rule.index(GENERAL_TRIGGER), rule.index(TRIGGER))
        # The exemption links to the section whose opening condition and fallback bound it.
        self.assertIn("[Initialize](#initialize), only changed repository-owned", rule)
        # Only changed repository-owned code triggers it, and the subagent's task carries the scope.
        self.assertNotIn("secret-handling changes", rule)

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
        self.assertCountEqual(homes, [(REVIEW, clause) for clause in EXCEPTION])
