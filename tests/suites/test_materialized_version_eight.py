"""Version 8 handoff and review rules as read by a governed repository."""

import json
from pathlib import Path
import re

import materialized
import support
from govlib import render, store
from materialized_version_support import VersionThreeRendered, flat
from policy_text import Section
from target_state import target_ruleset


class VersionEightPolicy(VersionThreeRendered):
    VERSION = 8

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

    def test_security_findings_use_the_governance_threat_model(self):
        section = Section("docs/agents/review.md", "## Security review")
        rule = flat(section.read(self.text(section.path)))
        for clause in ("Judge findings against plausible mistakes by sessions using habit's account or the agent account.",
                       "Deliberate misuse by either trusted account is outside the threat model.",
                       "Outside authors, outside PRs and untrusted user, PR and network input are in scope."):
            self.assertIn(clause, rule)
