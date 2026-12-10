"""Tickets #262 and #356: the conditional medium Reviewer and its manifest-pinned inventory."""

import json
import os
from pathlib import Path
import shutil
import sys
import types
from unittest import mock

import draft_counterparts
import support
from govlib import render, store, storedform
import materialized
from merge_watch_history import EARLY, LATE, RecordedMerge, load_v4_case_for_v5
from merge_watch_push import case_file


class CompanionReviewer(RecordedMerge):
    def setUp(self):
        super().setUp()
        self.change = case_file("v5/companion-change.json")["comparison"]
        self.api[self.change_path] = self.change
        self.declare("medium", "bot-1=clear(copilot)")

    def test_each_missing_witness_is_named(self):
        self.replay(missing=("merge-summary",))
        self.declare("medium", "bot-1=clear(copilot)", "reviewer=clear")
        self.replay()
        self.statuses[0]["created_at"] = LATE
        self.replay(missing=("reviewer",))
        self.statuses.clear()
        self.replay(missing=("reviewer",))
        self.declare("medium", "bot-1=clear(copilot)")
        self.replay(missing=("reviewer", "merge-summary"))
        self.declare("medium", "bot-1=clear(copilot)", "reviewer=waived")
        self.comments.append(self.waiver("reviewer"))
        self.replay(missing=("reviewer", "merge-summary"))

    def test_qualified_files_follow_the_v5_manifest(self):
        manifest = json.loads(Path(support.REAL_STORE, "5", "manifest.json").read_text())
        for entry in manifest["templates"]:
            with self.subTest(path=entry["path"]):
                status = "removed" if entry["class"] == "record" else "added"
                self.change["files"] = [{"status": status, "filename": entry["path"]}]
                self.replay(missing=() if entry["class"] == "skeleton" else ("merge-summary",))

    def test_removed_fixed_file_and_either_side_of_instruction_rename(self):
        for row in (
            {"status": "removed", "filename": "docs/agents/review.md"},
            {"status": "renamed", "previous_filename": ".claude/CLAUDE.md", "filename": "guide.md"},
            {"status": "renamed", "previous_filename": "guide.md", "filename": "AGENTS.md"},
            {"status": "modified", "filename": "AGENTS.md",
             "patch": "@@ -100 +100 @@\n-old repository-owned note\n+new repository-owned note"},
        ):
            with self.subTest(row=row):
                self.change["files"] = [row]
                self.replay(missing=("merge-summary",))

    def test_sensitive_repository_owned_files_and_confirmed_values(self):
        self.change["files"] = [{"status": "modified", "filename": ".github/workflows/ci.yml"},
                                {"status": "modified", "filename": ".github/governance/record.yml"}]
        merged = self.record_path.replace(self.parent, self.squash)
        self.api[merged] = self.record.replace('    - "codex"\n', "")
        self.replay()
        self.api[merged] = self.record.replace("HistoricalAgent", "NewAgent")
        self.replay(missing=("merge-summary",))
        self.api[merged] = self.record.replace("confirmed:\n", "")
        self.replay(missing=("merge-summary",))
        self.errors[merged] = '{"message":"could not read file"}'
        self.declare("medium", "bot-1=fallback(codex)")
        self.replay(missing=("bot-1",), incomplete="merged change")

    def test_only_historical_enabled_completions_count_regardless_of_slot_claim(self):
        marker = {"code_review": {"commit_sha": self.head, "status": "completed"}}
        codex = {"user": {"login": "chatgpt-codex-connector[bot]"}, "created_at": EARLY,
                 "updated_at": EARLY, "body": f"<!-- codex-review-state:v1 {json.dumps(marker)} -->"}
        self.comments.append(codex)
        self.statuses.clear()
        self.replay()
        self.api[self.record_path] = self.record.replace('    - "codex"\n', "")
        self.replay(missing=("reviewer", "merge-summary"))
        self.api[self.record_path] = self.record
        codex.update(created_at=LATE, updated_at=LATE)
        self.declare("medium", "bot-1=fallback(codex)")
        self.replay(missing=("bot-1", "reviewer", "merge-summary"))
        self.review["submitted_at"] = LATE
        self.replay(missing=("bot-1",))

    def test_upgrade_and_following_merge_use_their_respective_parent_policies(self):
        self.statuses.clear()
        # Place the published v4 Copilot fallback immediately before the qualified v5 merge.
        upgrade = load_v4_case_for_v5("medium-fallback.json")
        before = upgrade["event"]["before"]
        answers = json.dumps(upgrade["github"]).replace(upgrade["event"]["after"], self.parent)
        self.api.update(json.loads(answers.replace("Habit130/tally", self.repo)))
        self.api[f"{self.prefix}/commits/{self.parent}/pulls"][0]["merged_at"] = EARLY
        self.api[f"{self.prefix}/compare/{before}...{self.parent}"] = {
            "base_commit": {"sha": before}, "total_commits": 1, "commits": [{"sha": self.parent}],
            "files": [{"status": "modified", "filename": "AGENTS.md"}],
        }
        self.event["before"] = before
        self.event["commits"].insert(0, {"id": self.parent})
        self.replay(missing=("reviewer", "merge-summary"))

    def test_incomplete_change_keeps_the_proven_slot_miss(self):
        self.declare("medium", "bot-1=fallback(codex)")
        self.statuses.clear()
        for files in (None, [{"status": "renamed", "filename": "ordinary.md"}],
                      [{"status": "modified", "filename": f"src/{n}"} for n in range(300)]):
            with self.subTest(size=len(files) if files else None):
                self.change["files"] = files
                self.replay(missing=("bot-1",), incomplete="merged change")
        self.change["files"][-1]["filename"] = "AGENTS.md"
        self.replay(missing=("bot-1", "reviewer", "merge-summary"))
        self.change["commits"][0]["sha"] = self.head
        self.replay(missing=("bot-1",), incomplete="merged change")

    def test_incomplete_provider_or_status_keeps_independent_misses(self):
        self.declare("medium", "bot-1=fallback(codex)")
        self.review.pop("submitted_at")
        self.replay(missing=("bot-1",), incomplete="submitted_at")
        self.review["submitted_at"] = EARLY
        self.statuses[0].pop("state")
        self.replay(missing=("bot-1", "merge-summary"), incomplete="status state")
        codex = {"user": {"login": "chatgpt-codex-connector[bot]"}, "created_at": EARLY,
                 "updated_at": LATE, "body": "edited after merge"}
        self.comments.append(codex)
        self.declare("medium", "bot-1=clear(copilot)", "reviewer=clear")
        self.statuses.clear()
        self.replay(missing=("reviewer",))
        self.declare("medium", "bot-1=clear(copilot)")
        self.summary["body"] = self.summary["body"].replace("self-verification=clear", "self-verification=waived")
        self.replay(missing=("self-verification",), incomplete="pre-edit content")

    def test_known_nonqualifying_change_supersedes_uncertain_optional_bot(self):
        self.change["files"] = [{"filename": "README.md", "status": "modified"}]
        self.comments.append({"user": {"login": "chatgpt-codex-connector[bot]"}, "created_at": EARLY,
                              "updated_at": LATE, "body": "edited after merge"})
        self.replay()
        self.change["files"][0]["filename"] = "AGENTS.md"
        self.review["state"] = "PENDING"
        self.declare("medium", "bot-1=no-provider(none)", "reviewer=clear")
        self.replay()

    def test_unknown_change_does_not_affect_proven_substitution(self):
        self.declare("medium", "bot-1=no-provider(none)", "reviewer=clear")
        self.errors[self.change_path] = '{"message":"comparison unavailable"}'
        self.review["state"] = "PENDING"
        self.replay()
        self.declare("medium", "bot-1=waived(copilot)")
        self.comments.append(self.waiver("bot-1"))
        self.replay()

    def test_optional_provider_is_complete_despite_an_uncertain_sibling(self):
        self.declare("medium", "bot-1=waived(copilot)")
        self.comments.append(self.waiver("bot-1"))
        malformed = dict(self.review)
        del malformed["submitted_at"]
        self.api[f"{self.prefix}/pulls/54/reviews"].append(malformed)
        self.replay(missing=("merge-summary",))
        # Once the qualified check has proved completion, another job lookup is unnecessary.
        checks = next(rows for path, rows in self.api.items() if "/check-runs?" in path)
        checks.append(dict(self.check, id=91, details_url=f"https://github.com/{self.repo}/actions/runs/90/job/91"))
        job = f"{self.prefix}/actions/jobs/91"
        self.api[job] = {"id": 91}
        self.replay(missing=("merge-summary",), rate_limit=job)

    def test_qualified_files_on_a_v5_base_omit_files_v6_added(self):
        for path in (".github/governance/handoff_recheck.py", "docs/agents/class-retro.md"):
            with self.subTest(path=path):
                self.change["files"] = [{"status": "added", "filename": path}]
                self.replay()

    def test_quota_stop_preserves_already_established_misses_on_this_merge(self):
        self.declare("medium", "bot-1=clear(copilot)")
        self.summary["body"] = self.summary["body"].replace("self-verification=clear", "self-verification=waived")
        self.comments.append({"user": {"login": "chatgpt-codex-connector[bot]"}, "created_at": EARLY,
                              "updated_at": LATE, "body": "edited after merge"})
        self.replay(missing=("self-verification",), rate_limit=self.change_path, incomplete="rate limited")
        self.comments.pop()
        self.replay(missing=("self-verification", "merge-summary"),
                    rate_limit=f"{self.prefix}/commits/{self.head}/statuses", incomplete="rate limited")


class VersionSixCompanionInventory(RecordedMerge):
    """#349: a v6 base's companion audit covers every fixed path in the v6 manifest."""

    VERSION = 6

    def setUp(self):
        super().setUp()
        self.record = self.record.replace("version: 5", f"version: {self.VERSION}")
        self.api[self.record_path] = self.record
        self.change = case_file("v5/companion-change.json")["comparison"]
        self.api[self.change_path] = self.change
        reviews = ("bot-1=clear(copilot)", "reviewer=clear") if self.VERSION >= 9 else ("bot-1=clear(copilot)",)
        self.declare("medium", *reviews)

    def test_qualified_files_follow_the_v6_manifest(self):
        manifest = json.loads(Path(support.REAL_STORE, str(self.VERSION), "manifest.json").read_text())
        for entry in manifest["templates"]:
            with self.subTest(path=entry["path"]):
                status = "removed" if entry["class"] == "record" else "added"
                self.change["files"] = [{"status": status, "filename": entry["path"]}]
                # From version 9 there is no companion rule to qualify a file.
                missing = () if self.VERSION >= 9 or entry["class"] == "skeleton" else ("merge-summary",)
                self.replay(missing=missing)

    def test_v6_rendered_audit_keeps_the_v5_inventory_on_a_v5_base(self):
        self.api[self.record_path] = self.record.replace(f"version: {self.VERSION}", "version: 5")
        if self.VERSION >= 9:
            # The v5 base is judged under its own declaration shape, without a reviewer row.
            self.declare("medium", "bot-1=clear(copilot)")
        for path, missing in ((".github/governance/handoff_recheck.py", ()),
                              ("docs/agents/class-retro.md", ()),
                              ("docs/agents/review.md", ("merge-summary",))):
            with self.subTest(path=path):
                self.change["files"] = [{"status": "modified", "filename": path}]
                self.replay(missing=missing)


DraftCompanionInventory = draft_counterparts.draft_class(
    VersionSixCompanionInventory,
    name="DraftCompanionInventory",
)


def _load_watch_template(template_store, version):
    fixture = materialized.tally_fixture()
    values = {
        "version": str(version),
        "repository": fixture["repository"],
        "default_branch": fixture["default_branch"],
    }
    gate_path = template_store.template_path(version, ".github/governance/gate.py")
    watch_path = template_store.template_path(version, ".github/governance/merge_watch.py")
    gate_source = render.substitute(Path(gate_path).read_text(encoding="utf-8"), values, gate_path)
    watch_source = render.substitute(Path(watch_path).read_text(encoding="utf-8"), values, watch_path)
    gate_module = types.ModuleType(f"companion_gate_v{version}")
    gate_module.__file__ = gate_path
    exec(compile(gate_source, gate_path, "exec"), gate_module.__dict__)
    watch_module = types.ModuleType(f"companion_merge_watch_v{version}")
    watch_module.__file__ = watch_path
    with mock.patch.dict(sys.modules, {"gate": gate_module}):
        exec(compile(watch_source, watch_path, "exec"), watch_module.__dict__)
    return watch_module


def _manifest_companion_paths(template_store, version):
    return {
        entry["path"]
        for entry in template_store.manifest(version)["templates"]
        if entry["class"] in ("fixed", "fixed part")
    }


def _template_companion_paths(watch, version):
    lookup = getattr(watch, "companion_paths", None)
    if callable(lookup):
        raw = lookup(version)
    elif hasattr(watch, "V5_COMPANION_PATHS"):
        # Pre-companion_paths templates (v5, and pre-#351 v6 such as ce0657f6) hold a single set.
        raw = watch.V5_COMPANION_PATHS
    else:
        return None
    if not isinstance(raw, (set, frozenset, list, tuple)) or not all(isinstance(item, str) for item in raw):
        return None
    return set(raw)


def companion_inventory_mismatches(store_root):
    """Compare each v6+ Merge watch template's companion_paths(base) against every manifest from v5 on.

    v5's own template predates companion_paths, so v5's manifest is checked via v6+'s
    companion_paths(5) (falling back to v5 only if the store holds no v6+).
    """
    template_store = store.Store(store_root)
    versions = [version for version in template_store.versions() if version >= 5]
    if not versions:
        return ["store holds no versions from v5 on"]
    manifests = {version: _manifest_companion_paths(template_store, version) for version in versions}
    template_versions = [version for version in versions if version >= 6]
    if not template_versions:
        template_versions = [5]
    watches = {version: _load_watch_template(template_store, version) for version in template_versions}
    mismatches = []
    for template_version in template_versions:
        watch = watches[template_version]
        for base_version in versions:
            if base_version > template_version:
                continue
            label = (
                f"v{base_version}"
                if template_version == base_version
                else f"v{base_version} (from v{template_version} Merge watch)"
            )
            actual = _template_companion_paths(watch, base_version)
            if actual is None:
                mismatches.append(f"{label}: Merge watch template has no readable companion inventory")
                continue
            expected = manifests[base_version]
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            if missing or extra:
                parts = []
                if missing:
                    parts.append("missing: " + ", ".join(missing))
                if extra:
                    parts.append("extra: " + ", ".join(extra))
                mismatches.append(f"{label}: {'; '.join(parts)}")
    return mismatches


class CompanionInventory(support.TempDirCase):
    """#356: v6+ Merge watch templates' companion_paths(version) match every manifest from v5 on."""

    def _add_draft(self):
        root = Path(shutil.copytree(support.REAL_STORE, self.path("store")))
        previous = max(store.Store(str(root)).versions())
        source = root / str(previous)
        draft_version = previous + 1
        draft = root / str(draft_version)
        shutil.copytree(source, draft, ignore=shutil.ignore_patterns("change-note.md"))
        if not (source / "change-note.md").exists():
            (source / "change-note.md").write_text(
                "urgency: when convenient\nmust-act: no\n\n测试版本。\n", encoding="utf-8"
            )
        manifest_path = draft / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["version"] = draft_version
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        return root, draft, draft_version

    def _write_template(self, draft, rel_path, template_class, content):
        target = draft / "templates" / storedform.encode(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        os.chmod(target, 0o644)
        manifest_path = draft / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["templates"].append({"path": rel_path, "class": template_class, "mode": "100644"})
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    def test_every_store_version_from_v5_matches_its_manifest(self):
        mismatches = companion_inventory_mismatches(support.REAL_STORE)
        self.assertEqual(mismatches, [], "\n".join(mismatches))

    def test_draft_added_fixed_and_fixed_part_fail_until_inventory_matches_while_skeleton_is_ignored(self):
        root, draft, version = self._add_draft()
        self._write_template(draft, "docs/agents/planted-skeleton.md", "skeleton", "# Skeleton\n")
        added_fixed = "docs/agents/planted-fixed.md"
        added_part = "docs/agents/planted-fixed-part.md"
        self._write_template(
            draft,
            added_fixed,
            "fixed",
            "<!-- Generated by governance model version @@version@@. -->\n",
        )
        self._write_template(
            draft,
            added_part,
            "fixed part",
            "<!-- governance:begin v@@version@@ -->\n"
            "<!-- Generated by governance model version @@version@@. -->\n"
            "<!-- governance:end -->\n",
        )
        mismatches = companion_inventory_mismatches(str(root))
        self.assertEqual(
            mismatches,
            [f"v{version}: missing: {added_part}, {added_fixed}"],
        )

        watch_path = draft / "templates" / storedform.encode(".github/governance/merge_watch.py")
        watch_text = watch_path.read_text(encoding="utf-8")
        watch_path.write_text(
            watch_text
            + "\n_orig_companion_paths = companion_paths\n"
            "def companion_paths(version):\n"
            "    paths = set(_orig_companion_paths(version))\n"
            f"    if version >= {version}:\n"
            f"        paths.update({{{added_fixed!r}, {added_part!r}}})\n"
            "    return paths\n",
            encoding="utf-8",
        )
        self.assertEqual(companion_inventory_mismatches(str(root)), [])

    def test_draft_extra_path_and_broken_historical_lookup_fail_naming_version_and_paths(self):
        root, draft, version = self._add_draft()
        manifest_path = draft / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        removed = next(
            entry["path"]
            for entry in manifest["templates"]
            if entry["class"] == "fixed" and entry["path"].startswith("docs/agents/")
        )
        manifest["templates"] = [entry for entry in manifest["templates"] if entry["path"] != removed]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        (draft / "templates" / storedform.encode(removed)).unlink()

        mismatches = companion_inventory_mismatches(str(root))
        self.assertEqual(mismatches, [f"v{version}: extra: {removed}"])

        watch_path = draft / "templates" / storedform.encode(".github/governance/merge_watch.py")
        watch_text = watch_path.read_text(encoding="utf-8")
        watch_path.write_text(
            watch_text
            + "\n_orig_companion_paths = companion_paths\n"
            "def companion_paths(version):\n"
            "    return _orig_companion_paths(6) if version == 5 else _orig_companion_paths(version)\n",
            encoding="utf-8",
        )
        template_store = store.Store(str(root))
        v5_paths = _manifest_companion_paths(template_store, 5)
        v6_paths = _manifest_companion_paths(template_store, 6)
        v5_extras = ", ".join(sorted(v6_paths - v5_paths))
        mismatches = companion_inventory_mismatches(str(root))
        self.assertIn(f"v5 (from v{version} Merge watch): extra: {v5_extras}", mismatches)
        self.assertIn(f"v{version}: extra: {removed}", mismatches)
