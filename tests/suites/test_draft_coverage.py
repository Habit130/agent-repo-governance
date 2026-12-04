"""Guard ensuring every newest-released behavior test case has a draft counterpart (#358)."""

import importlib.util
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import draft_counterparts
import support
from govlib import store


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _copy_store_with_cut(dest):
    root = Path(shutil.copytree(support.REAL_STORE, dest))
    templates = store.Store(str(root))
    previous = max(templates.versions())
    source = root / str(previous)
    if not (source / "change-note.md").exists():
        (source / "change-note.md").write_text(
            "urgency: when convenient\nmust-act: no\n\n测试发布的版本。\n",
            encoding="utf-8",
        )
    next_version = previous + 1
    draft = root / str(next_version)
    shutil.copytree(source, draft, ignore=shutil.ignore_patterns("change-note.md"))
    manifest_path = draft / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["version"] = next_version
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return root, previous, next_version


def _run_draft_rule_checks(store_root):
    # Selection happens when the suite is imported. Boot it with the test store
    # in a fresh interpreter, as the real suite runner does.
    script = """\
import sys, unittest
import support
support.REAL_STORE = sys.argv.pop(1)
unittest.main(module=None, verbosity=2)
"""
    return subprocess.run(
        [sys.executable, "-c", script, str(store_root),
         "test_materialized_version.DraftConditionTable.test_consolidated_conditions",
         "test_materialized_version.DraftSectionPointers.test_rendered_draft"],
        cwd=str(Path(__file__).resolve().parent), env=support.isolated_env(),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )


class DraftBehaviorCoverage(support.TempDirCase):
    def test_every_newest_released_behavior_case_has_a_draft_counterpart(self):
        missing = draft_counterparts.missing_draft_counterparts()
        self.assertEqual(missing, [], "Missing draft counterparts:\n" + "\n".join(missing))

    def test_guard_fails_naming_planted_cases_for_each_pinning_style(self):
        newest, draft = draft_counterparts.store_versions()
        self.assertIsNotNone(newest)
        self.assertIsNotNone(draft)
        older = newest - 1

        source = (
            "import unittest\n"
            "import draft_counterparts\n"
            "import parsers\n"
            "from govlib import render\n"
            "class PlantedAttributeCase(unittest.TestCase):\n"
            f"    VERSION = {newest}\n"
            "    def test_attr_pinned(self):\n"
            "        return parsers.load_gate(self.VERSION).verdict\n"
            "class PlantedArgumentCase(unittest.TestCase):\n"
            "    def test_arg_pinned(self):\n"
            f"        render.render(parsers.TEMPLATES, '/tmp/x', 'o/r', 'main', {{}}, version={newest})\n"
            f"        return parsers.load_gate({newest}).verdict\n"
            "class PlantedLoopCase(unittest.TestCase):\n"
            "    def test_loop_pinned(self):\n"
            f"        for version in ({older}, {newest}):\n"
            "            parsers.load_gate(version).verdict\n"
            f"GATES_COMP = {{v: parsers.load_gate(v) for v in ({older}, {newest})}}\n"
            "class PlantedCompMappingCase(unittest.TestCase):\n"
            "    def test_comp_mapping_pinned(self):\n"
            "        for version, gate in GATES_COMP.items():\n"
            "            gate.verdict()\n"
            "class PlantedPartial(unittest.TestCase):\n"
            f"    VERSION = {newest}\n"
            "    def test_covered(self):\n"
            "        return parsers.load_gate(self.VERSION).verdict\n"
            "    def test_uncovered(self):\n"
            "        return parsers.load_gate(self.VERSION).verdict\n"
            "DraftPlantedPartial = draft_counterparts.draft_class(\n"
            "    PlantedPartial, name='DraftPlantedPartial', methods=('test_covered',)\n"
            ")\n"
            "class PolicyOnlyNewest(unittest.TestCase):\n"
            f"    VERSION = {newest}\n"
            "    def test_policy_only(self):\n"
            "        return 'AGENTS.md'\n"
            "class OlderBehaviorCase(unittest.TestCase):\n"
            f"    VERSION = {older}\n"
            "    def test_older(self):\n"
            "        def items(seq): return seq\n"
            "        for _ in items([1]): pass\n"
            "        return parsers.load_gate(self.VERSION).verdict\n"
            "class SyntheticSeamD(unittest.TestCase):\n"
            "    DRAFT_CASE_VERSIONS = {}\n"
            "    def test_noop(self):\n"
            "        pass\n"
        )
        planted_path = Path(self.path("planted_suite.py"))
        planted_path.write_text(source, encoding="utf-8")
        planted_mod = _load_module("planted_suite", str(planted_path))

        missing = draft_counterparts.missing_draft_counterparts(
            suite_modules=[("planted_suite", planted_mod)],
            owner_cases=[("planted-v%d-owner" % newest, {"version": newest})],
            owner_seam_cls=planted_mod.SyntheticSeamD,
        )
        expected = [
            "planted_suite.PlantedArgumentCase.test_arg_pinned",
            "planted_suite.PlantedAttributeCase.test_attr_pinned",
            "planted_suite.PlantedCompMappingCase.test_comp_mapping_pinned",
            "planted_suite.PlantedLoopCase.test_loop_pinned",
            "planted_suite.PlantedPartial.test_uncovered",
            "test_owner.SeamD owner fixture 'planted-v%d-owner'" % newest,
        ]
        self.assertEqual(len(missing), len(expected), missing)
        for prefix, item in zip(expected, missing):
            self.assertTrue(item.startswith(prefix), (prefix, item))
        joined = "\n".join(missing)
        for excluded in ("test_covered", "PolicyOnlyNewest", "OlderBehaviorCase"):
            self.assertNotIn(excluded, joined)

        released_only = Path(shutil.copytree(support.REAL_STORE, self.path("released_only")))
        (released_only / str(draft) / "change-note.md").write_text(
            "urgency: when convenient\nmust-act: no\n\n已发布。\n",
            encoding="utf-8",
        )
        self.assertEqual(
            draft_counterparts.missing_draft_counterparts(
                suite_modules=[("planted_suite", planted_mod)],
                store_root=str(released_only),
                owner_cases=[("planted-v%d-owner" % newest, {"version": newest})],
                owner_seam_cls=planted_mod.SyntheticSeamD,
            ),
            [],
        )

    def test_counterparts_carry_forward_to_a_later_cut_without_editing_versions(self):
        copied_store, promoted_released, next_draft = _copy_store_with_cut(self.path("store"))
        planted_path = Path(self.path("planted_promoted.py"))
        planted_path.write_text(
            "import unittest\n"
            "import parsers\n"
            "class PlantedPromoted(unittest.TestCase):\n"
            f"    VERSION = {promoted_released}\n"
            "    def test_promoted(self):\n"
            "        return parsers.load_gate(self.VERSION).verdict\n",
            encoding="utf-8",
        )
        script = (
            "import importlib.util, io, sys, unittest\n"
            "import support\n"
            "support.REAL_STORE = sys.argv[1]\n"
            "planted_file = sys.argv[2]\n"
            "import draft_counterparts, parsers, test_gate, test_materialized_version, test_merge_watch, test_owner\n"
            "versions = draft_counterparts.store_versions()\n"
            "assert versions == (%d, %d), versions\n"
            "counterparts = [\n"
            "    test_gate.DraftRenderedRecord,\n"
            "    test_materialized_version.DraftConditionTable,\n"
            "    test_materialized_version.DraftSectionPointers,\n"
            "    test_materialized_version.StartReadingLimits,\n"
            "    test_materialized_version.DraftPolicyGate,\n"
            "    test_materialized_version.DraftProtectionAudit,\n"
            "    test_materialized_version.DraftHandoffRecheck,\n"
            "    test_merge_watch.DraftHistoricalPolicy,\n"
            "    test_merge_watch.DraftConsolidatedDeclarations,\n"
            "    test_merge_watch.DraftCompanionInventory,\n"
            "]\n"
            "for cls in counterparts:\n"
            "    assert cls.VERSION == %d, (cls.__name__, cls.VERSION)\n"
            "owner_targets = list(test_owner.SeamD.DRAFT_CASE_VERSIONS.values())\n"
            "assert owner_targets and all(v == %d for _, v in owner_targets), owner_targets\n"
            "assert test_materialized_version.VersionSevenRuleHomes.VERSION == 7\n"
            "suite = unittest.TestSuite()\n"
            "for item in [\n"
            "    (test_gate.DraftRenderedRecord, 'test_each_path_fails_low_and_passes_medium'),\n"
            "    (test_materialized_version.DraftConditionTable, 'test_consolidated_conditions'),\n"
            "    (test_materialized_version.DraftSectionPointers, 'test_rendered_draft'),\n"
            "    (test_materialized_version.StartReadingLimits, 'test_required_reading_fits'),\n"
            "    (test_materialized_version.VersionSevenRuleHomes, 'test_one_byte_over_each_limit'),\n"
            "    (test_materialized_version.VersionSevenRuleHomes, 'test_fixed_markdown_fits_and_one_extra_byte_fails'),\n"
            "    (test_materialized_version.DraftPolicyGate, 'test_planner_docs_pr_uses_the_confirmed_floor'),\n"
            "    (test_materialized_version.DraftProtectionAudit, 'test_gate_has_every_confirmed_check_from_the_default_branch'),\n"
            "    (test_materialized_version.DraftHandoffRecheck, 'test_gate_success_counts_only_from_the_default_branch_gate_workflow'),\n"
            "    (test_merge_watch.DraftHistoricalPolicy, 'test_inherited_evidence_on_v5_and_v6_bases_and_unknown_future_base'),\n"
            "    (test_merge_watch.DraftConsolidatedDeclarations, 'test_codex_completion_counts_without_a_request_comment_on_the_head'),\n"
            "    (test_merge_watch.DraftCompanionInventory, 'test_qualified_files_follow_the_v6_manifest'),\n"
            "    (test_owner.SeamD, owner_targets[0][0]),\n"
            "]:\n"
            "    suite.addTest(item[0](item[1]))\n"
            "result = unittest.TextTestRunner(verbosity=2, stream=io.StringIO()).run(suite)\n"
            "assert result.wasSuccessful(), result\n"
            "spec = importlib.util.spec_from_file_location('planted_promoted', planted_file)\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "missing = draft_counterparts.missing_draft_counterparts(\n"
            "    suite_modules=[('planted_promoted', mod)],\n"
            "    owner_cases=[],\n"
            "    owner_seam_cls=test_owner.SeamD,\n"
            ")\n"
            "assert len(missing) == 1 and 'planted_promoted.PlantedPromoted.test_promoted' in missing[0], missing\n"
        ) % (promoted_released, next_draft, next_draft, next_draft)
        result = subprocess.run(
            [sys.executable, "-c", script, str(copied_store), str(planted_path)],
            cwd=str(Path(__file__).resolve().parent),
            env=support.isolated_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_both_checks_detect_problems_only_in_the_copied_next_draft(self):
        root, _, draft = _copy_store_with_cut(self.path("store"))
        templates = root / str(draft) / "templates"
        planner = templates / "docs/agents/planner.md"
        text = planner.read_text()
        self.assertIn("## The docs PR\n", text)
        planner.write_text(text.replace("## The docs PR\n", "## The docs PR\nThe low path applies.\n"))
        with (templates / "dot-github/PULL_REQUEST_TEMPLATE.md").open("a") as f:
            f.write("\nSee [missing](../docs/agents/review.md#planted).\n")

        result = _run_draft_rule_checks(root)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("FAILED (failures=2)", result.stdout)
        self.assertIn("row 05, red, docs/agents/planner.md, ## The docs PR", result.stdout)
        self.assertIn("missing #planted", result.stdout)

    def test_all_released_store_skips_both_draft_rule_checks(self):
        root, _, draft = _copy_store_with_cut(self.path("store"))
        (root / str(draft) / "change-note.md").write_text(
            "urgency: when convenient\nmust-act: no\n\n测试发布的版本。\n", encoding="utf-8")
        result = _run_draft_rule_checks(root)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("OK (skipped=2)", result.stdout)

    def test_intended_draft_change_override_updates_only_the_counterpart(self):
        draft = draft_counterparts.draft_version()
        self.assertIsNotNone(draft)

        class Base(unittest.TestCase):
            VERSION = draft - 1

            def test_behavior(self):
                self.assertEqual(self.VERSION, draft - 1)

        def draft_behavior(self):
            self.assertEqual(self.VERSION, draft)

        Counterpart = draft_counterparts.draft_class(
            Base,
            name="Counterpart",
            overrides={"test_behavior": draft_behavior},
        )
        suite = unittest.TestSuite([Base("test_behavior"), Counterpart("test_behavior")])
        result = unittest.TextTestRunner(verbosity=0, stream=io.StringIO()).run(suite)
        self.assertTrue(result.wasSuccessful(), result)


if __name__ == "__main__":
    unittest.main()
