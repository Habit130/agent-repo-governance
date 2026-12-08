"""Version 9 rules as read by a governed repository, kept for every later version."""

import os
import re

import materialized
import support
from govlib import render, store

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
