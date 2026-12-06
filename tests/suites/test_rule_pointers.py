"""Exercise the pointer check on the two independent bodies of governance text."""

from pathlib import Path
import unittest

import support
from materialized_version_support import VersionThreeRendered
from draft_counterparts import draft_version
from rule_pointers import (ADOPTED_CONTRACTS, overview_link_failures, rendered_paths,
                           repository_paths, section_failures)


class RepositorySectionPointers(support.TempDirCase):
    def test_current_documents(self):
        root = Path(support.REPO)
        failures = section_failures(root, repository_paths(root), ADOPTED_CONTRACTS)
        self.assertEqual(failures, [], "\n".join(failures))

    def test_overview_and_glossary_links(self):
        failures = overview_link_failures(Path(support.REPO))
        self.assertEqual(failures, [], "\n".join(failures))

    def test_overview_and_glossary_reject_broken_local_links(self):
        root = Path(self.path("repo"))
        root.mkdir()
        (root / "README.md").write_text(
            "# Overview\n[Glossary](GLOSSARY.md#terms) and [absent](missing.md).\n"
            "Follow Missing procedure. [External](https://example.org/gone.md#absent)\n")
        (root / "GLOSSARY.md").write_text("# Terms\n[bad section](README.md#absent)\n")
        self.assertEqual(sorted(overview_link_failures(root)), [
            "GLOSSARY.md:2: [bad section](README.md#absent) → README.md: missing #absent",
            "README.md:2: [absent](missing.md) → missing.md: missing file",
        ])

    def test_overview_markdown_destinations(self):
        root = Path(self.path("repo"))
        root.mkdir()
        (root / "README.md").write_text(
            "# Overview\n[Terms](/GLOSSARY.md#terms) and [top](#overview).\n"
            "Example: `[example](gone.md)`.\n"
            '[split\nlabel](GLOSSARY.md#absent "glossary")\n')
        (root / "GLOSSARY.md").write_text("# Terms\n")
        failures = overview_link_failures(root)
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("README.md:4:", failures[0])
        self.assertIn("GLOSSARY.md: missing #absent", failures[0])

    def test_markdown_labels_and_literal_text(self):
        root = Path(self.path("repo"))
        root.mkdir()
        (root / "README.md").write_text(
            "[See [build]](missing(v2).md)\n"
            "[Terms](GLOSSARY.md#see-terms)\n"
            "<!-- [retired](gone.md) -->\n")
        (root / "GLOSSARY.md").write_text("## See [Terms](README.md)\n")
        self.assertEqual(overview_link_failures(root), [
            "README.md:1: [See [build]](missing(v2).md) → missing(v2).md: missing file",
        ])

    def test_only_rendered_heading_text_supplies_anchors(self):
        root = Path(self.path("repo"))
        root.mkdir()
        (root / "README.md").write_text(
            "[gone](GLOSSARY.md#retired) [live](GLOSSARY.md#see-terms)\n"
            "[code](GLOSSARY.md#use_a_b) [literal](GLOSSARY.md#snake_case)\n")
        (root / "GLOSSARY.md").write_text(
            "<!--\n## Retired\n-->\n## See _Terms_ <!-- old name -->\n"
            "## `use_a_b`\n## snake_case\n")
        self.assertEqual(overview_link_failures(root), [
            "README.md:1: [gone](GLOSSARY.md#retired) → GLOSSARY.md: missing #retired",
        ])

    def test_broken_pointer_in_repository_copy(self):
        root = Path(self.path("repo"))
        for path in repository_paths(Path(support.REPO)):
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes((Path(support.REPO) / path).read_bytes())
        source = root / ".claude/CLAUDE.md"
        with source.open("a") as f:
            f.write("\nSee [missing](../AGENTS.md#gone).\n")
        number = len(source.read_text().splitlines())
        self.assertIn(f".claude/CLAUDE.md:{number}: [missing](../AGENTS.md#gone) → AGENTS.md: missing #gone",
                      section_failures(root, repository_paths(root), ADOPTED_CONTRACTS))


@unittest.skipIf(draft_version() is None, "store has no draft")
class DraftSectionPointers(VersionThreeRendered):
    VERSION = draft_version()

    def test_rendered_draft(self):
        root = Path(self.dest)
        failures = section_failures(root, rendered_paths(root))
        self.assertEqual(failures, [], "\n".join(failures))

    def test_prose_pointers_in_pr_template_and_script_comments(self):
        root = Path(self.dest)
        for path, prefix, pointer, target, missing in (
            (".github/PULL_REQUEST_TEMPLATE.md", "<!-- ", "builder.md, Closing a nonexistent spec.",
             "docs/agents/builder.md", "Closing a nonexistent spec"),
            (".github/governance/merge_watch.py", "# ", "docs/agents/review.md, Merge summary, item 99.",
             "docs/agents/review.md", "item 99"),
            ("docs/agents/handoff.md", "", "[Planner](planner.md#tickets), No such label.",
             "docs/agents/planner.md", "No such label"),
        ):
            with (root / path).open("a") as f:
                f.write("\n" + prefix + pointer + (" -->" if "<!--" in prefix else "") + "\n")
            failures = section_failures(root, rendered_paths(root))
            with self.subTest(path=path):
                self.assertTrue(any(path + ":" in msg and target in msg and "missing " + missing in msg
                                    for msg in failures), failures)

    def test_named_and_numbered_destinations_in_context(self):
        root = Path(self.dest)
        path = root / "docs/agents/builder.md"
        with path.open("a") as f:
            f.write("\nFollow Missing handoff.\n\nSee step 99 of `class-retro.md`, Running retro.\n")
        messages = "\n".join(section_failures(root, rendered_paths(root)))
        self.assertIn("builder.md: missing Missing handoff", messages)
        self.assertIn("class-retro.md: missing step 99", messages)

    def test_table_rejects_a_restatement_and_an_unstated_change(self):
        from condition_table import condition_failures
        root = Path(self.dest)
        tested = root / "docs/agents/planner.md"
        body = tested.read_text()
        tested.write_text(body.replace("## The docs PR\n", "## The docs PR\nThe low path applies.\n", 1))
        failures = condition_failures(self.VERSION, self.text)
        self.assertTrue(any("row 05, red, docs/agents/planner.md, ## The docs PR" in f for f in failures), failures)
        tested.write_text(body)
        # Identical rendered text fails without the stated #383 difference.
        failures = condition_failures(6, self.text)
        self.assertTrue(any("row 45, a one-way door needs its own PR" in f for f in failures), failures)
        self.assertEqual(condition_failures(self.VERSION, self.text), [])

    def test_an_item_elsewhere_and_a_fenced_example_cannot_supply_the_target(self):
        root = Path(self.dest)
        path = root / "docs/agents/planner.md"
        with path.open("a") as f:
            f.write("\n## Planted\n\n~~~text\n9. example\nSee [example](#absent).\n~~~\n"
                    "\n## Other\n\n9. eligible only here\n\nFollow [Planted](#planted), item 9.\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertEqual(len(failures), 1, failures)
        self.assertIn("[Planted](#planted), item 9", failures[0])

    def test_local_step_and_cross_file_continuation(self):
        root = Path(self.dest)
        path = root / "docs/agents/builder.md"
        with path.open("a") as f:
            f.write("\nRepeat step 99.\n\nFollow `review.md`, Rounds and Missing sibling.\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertTrue(any("builder.md: missing step 99" in f for f in failures), failures)
        self.assertTrue(any("review.md: missing Missing sibling" in f for f in failures), failures)

    def test_workflow_comments_and_indented_code_examples(self):
        root = Path(self.dest)
        workflow = root / ".github/workflows/merge-watch.yml"
        with workflow.open("a") as f:
            f.write("\n# `review.md`, Missing workflow section.\n"
                    "name: Probe # `review.md`, Missing inline section.\n"
                    "description: 'example # `review.md`, Not a pointer.'\n")
        with (root / "AGENTS.md").open("a") as f:
            f.write("\nExample\n\n    Follow [missing](#code-only).\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertEqual(len(failures), 2, failures)
        self.assertTrue(any("missing Missing inline section" in f for f in failures), failures)

    def test_missing_file_with_a_section_pointer(self):
        root = Path(self.dest)
        with (root / "docs/agents/builder.md").open("a") as f:
            f.write("\nSee [heading](moved.md#heading).\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertTrue(any("moved.md#heading" in f and "missing file" in f for f in failures), failures)

    def test_step_range_and_item_under_bold_label(self):
        root = Path(self.dest)
        with (root / "docs/agents/planner.md").open("a") as f:
            f.write("\n## Appendix\n\n**First list.**\n\n1. First item.\n\n**Second list.**\n\n2. Second item.\n")
        with (root / "docs/agents/builder.md").open("a") as f:
            f.write("\nSee `planner.md`, Appendix, First list, item 1.\n"
                    "See `planner.md`, Appendix, First list, item 2.\n"
                    "See `builder.md`, steps 1 and 7 to 10.\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertEqual(len(failures), 2, failures)
        self.assertTrue(any("missing item 2" in f for f in failures), failures)
        self.assertTrue(any("steps 1 and 7 to 10" in f for f in failures), failures)

    def test_unqualified_step_in_a_named_procedure(self):
        root = Path(self.dest)
        with (root / "docs/agents/builder.md").open("a") as f:
            f.write("\n## First procedure\n\n1. Do it. Repeat step 2.\n\n"
                    "## Second procedure\n\n1. Start.\n2. Finish.\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertTrue(any("builder.md: missing step 2" in f for f in failures), failures)

    def test_coordinated_items_keep_link_scope_and_emphasis_is_not_a_label(self):
        root = Path(self.dest)
        with (root / "docs/agents/planner.md").open("a") as f:
            f.write("\n## Planted checklist\n\n1. Start.\n\n## Elsewhere\n\n2. Finish.\n"
                    "Use **greeting** in the intro.\n\n"
                    "Follow [Checklist](#planted-checklist), item 1 and item 2.\n"
                    "See `planner.md`, Greeting.\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertTrue(any("missing item 2" in f for f in failures), failures)
        self.assertTrue(any("missing Greeting" in f for f in failures), failures)

    def test_parenthetical_title_and_step_after_a_clause(self):
        root = Path(self.dest)
        path = root / "AGENTS.md"
        with path.open("a") as f:
            f.write("\n- Fixed content (Missing governance section);\nTo finish, step 99 applies.\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertTrue(any("missing Missing governance section" in f for f in failures), failures)
        self.assertTrue(any("missing step 99" in f for f in failures), failures)

    def test_alternate_markdown_link_destinations(self):
        root = Path(self.dest)
        with (root / "docs/agents/builder.md").open("a") as f:
            f.write("\n[Example](<planner.md#missing-angle>).\n"
                    "See [the plan][dispatch] and [checklist][].\n\n"
                    "[dispatch]: <planner.md#missing-reference>\n"
                    "[checklist]: #missing-checklist\n")
        failures = section_failures(root, rendered_paths(root))
        for fragment in ("#missing-angle", "#missing-reference", "#missing-checklist"):
            self.assertTrue(any("missing " + fragment in f for f in failures), failures)

    def test_local_procedure_without_any_remaining_numbered_steps(self):
        root = Path(self.dest)
        with (root / "docs/agents/builder.md").open("a") as f:
            f.write("\n## First procedure\n\nRepeat step 2.\n"
                    "\n## Second procedure\n\n1. Start.\n2. Finish.\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertTrue(any("builder.md: missing step 2" in f for f in failures), failures)

    def test_removed_rendered_contract_and_prose_aside(self):
        root = Path(self.dest)
        path = root / "docs/agents/review.md"
        path.write_text(path.read_text().replace("governance/gate.py), steps 3", "governance/gone.py), steps 3") +
                        "\nContinuous integration (CI). Follow the rule (Missing local heading)\n")
        failures = section_failures(root, rendered_paths(root))
        self.assertTrue(any("gone.py" in f and "missing file" in f for f in failures), failures)
        self.assertTrue(any("missing Missing local heading" in f for f in failures), failures)
        self.assertFalse(any("missing CI" in f for f in failures), failures)
