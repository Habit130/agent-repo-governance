"""The generator's mechanical core (#44 §6.1 to §6.3): Seam A, against the stand-in GitHub and fixture homes.

Each case under `tests/fixtures/generator/cases/` builds a fixture repository, serves the
case's GitHub state through the stand-in `gh`, and runs the preconditions, the mode and drift,
and the inspection through the one entry (`generator_support.py` gives the case format). Every
case also checks CRIT-5: no stand-in call is a write, except accepting habit's invitation in
the case that runs it, and the worktree and the machine home are byte-for-byte unchanged.
"""

import argparse
import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import generator_support as gs
import machine_support as ms
import support
import fixture_maintenance
from target_state import (EVENT_POLICY, RULESET_NAMES, TARGET_SECURITY, TARGET_SETTINGS, TARGET_WORKFLOW,
                          target_ruleset)


class SeamA(support.TempDirCase):
    """Filled below: one test per case file."""

    def assert_case(self, name):
        case = gs.load_case(name)
        run = gs.run_case(self.tmp, case)
        from credential_support import assert_no_values

        for _, _, out, err in run["results"].values():
            assert_no_values(self, out, err)
        printed = "\n".join(out for _, _, out, _ in run["results"].values())
        for command, (code, facts, out, err) in run["results"].items():
            self.assertEqual(err, "", "%s wrote to stderr: %s" % (command, err))
            expected = case["expect"].get(command, {})
            self.assertEqual(code, expected.get("exit", 0), "%s exited %d: %s" % (command, code, out))
            if command == "preconditions" and "items" in expected:
                self.assertEqual(dict((i["item"], i["status"]) for i in facts["items"]), expected["items"], out)
                self.assertEqual([step["step"] for step in facts["checklist"]], expected["checklist"], out)
            want = dict((k, v) for k, v in expected.items() if k not in ("exit", "items", "checklist"))
            self.assertEqual(gs.subset(want, facts), [], out)
        # CRIT-5: no write but the invitation's acceptance, and nothing changed locally.
        allowed = [["api", "--method", "PATCH", "user/repository_invitations/%d" % i["id"]]
                   for i in case.get("github", {}).get("invitations", [])] if "accept-invitation" in case.get("run", []) else []
        self.assertEqual(gs.writes(run["log"]), allowed, printed)
        self.assertEqual([e["args"] for e in run["log"] if not e["recorded"]], [], printed)
        self.assertEqual(run["after"][0], run["before"][0], "a run changed the worktree")
        self.assertEqual(run["after"][1], run["before"][1], "a run changed the machine home")
        self.assertFalse(ms.ghm_called(run["scratch"]), "a run called ghm")
        if case.get("expect_no_calls"):
            self.assertEqual(run["log"], [], "a refused harness reached GitHub")
        return run

    def test_inspect_reports_each_pr_jobs_checkout_ref(self):
        """Spec #467: each PR job says whether CI tests the merge commit, the PR head or neither for sure."""
        checkout = "      - uses: actions/checkout@v4\n"
        head = checkout + "        with:\n          ref: ${{github.event.pull_request.head.sha }}\n"
        unsafe = head + "          allow-unsafe-pr-checkout: true\n"
        files = {
            ".github/workflows/both.yml": "on: [pull_request, pull_request_target]\njobs:\n  test:\n    runs-on: x\n"
                                          "    steps:\n" + head,
            ".github/workflows/ci.yml": "on:\n  pull_request:\n  push:\n    branches: [main]\njobs:\n"
                                        "  test:\n    runs-on: ubuntu-24.04\n    steps:\n" + checkout
                                        + "      - run: npm test\n",
            ".github/workflows/filtered-merge.yml": "on:\n  pull_request:\n    paths: ['docs/**']\njobs:\n  test:\n    runs-on: x\n    steps:\n" + checkout,
            ".github/workflows/filtered.yml": "on:\n  pull_request:\n    paths: ['docs/**']\njobs:\n  test:\n    runs-on: x\n    steps:\n" + head,
            ".github/workflows/head.yml": "on: pull_request_target\njobs:\n  test:\n    name: Head\n"
                                          "    runs-on: ubuntu-24.04\n    steps:\n" + head + head
                                          + "      - run: npm test\n        env:\n"
                                          "          TOKEN: ${{ secrets.NPM_TOKEN }}\n",
            ".github/workflows/negated.yml": "on:\n  pull_request:\n    branches: ['**', '!main']\njobs:\n"
                                             "  test:\n    runs-on: x\n    steps:\n" + checkout,
            ".github/workflows/odd.yml": (
                "on: [pull_request]\njobs:\n"
                "  blank:\n    runs-on: x\n    steps:\n" + checkout + "        with:\n          ref:\n"
                "  branch:\n    runs-on: x\n    steps:\n" + checkout
                + "        with:\n          ref: ${{ github.head_ref }}\n"
                "  fixed:\n    runs-on: x\n    steps:\n" + checkout + "        with:\n          ref: zz-marker-ref\n"
                "  exact:\n    runs-on: x\n    steps:\n" + head
                + "  conditional:\n    runs-on: x\n    steps:\n"
                "      - uses: actions/checkout@v4\n        if: github.event_name == 'push'\n"
                "        with:\n          ref: ${{ github.event.pull_request.head.sha }}\n"
                "  continuing:\n    runs-on: x\n    steps:\n" + checkout + "        continue-on-error: true\n"
                "  gated:\n    if: github.event_name == 'push'\n    runs-on: x\n    steps:\n" + checkout
                + "  jobcoe:\n    continue-on-error: true\n    runs-on: x\n    steps:\n" + checkout
                + "  mixed:\n    runs-on: x\n    steps:\n" + checkout + head
                + "  none:\n    runs-on: x\n    steps:\n      - run: make test\n"
                "  runcoe:\n    runs-on: x\n    steps:\n" + checkout
                + "      - run: make test\n        continue-on-error: true\n"
                "  runif:\n    runs-on: x\n    steps:\n" + checkout
                + "      - run: make test\n        if: github.event_name == 'push'\n"
                "  other:\n    runs-on: x\n    steps:\n" + checkout
                + "        with:\n          repository: example/other\n"
                "  shared:\n    uses: ./.github/workflows/shared.yml\n"),
            ".github/workflows/optin.yml": (
                "on: [pull_request_target]\njobs:\n"
                "  all:\n    runs-on: x\n    steps:\n" + unsafe + unsafe
                + "  partial:\n    runs-on: x\n    steps:\n" + unsafe + head),
            ".github/workflows/release.yml": "on:\n  push:\n    tags: ['v*']\njobs:\n  publish:\n"
                                             "    runs-on: x\n    steps:\n" + checkout,
            ".github/workflows/target.yml": "on:\n  pull_request_target:\njobs:\n  label:\n    runs-on: x\n"
                                            "    steps:\n" + checkout,
            ".github/workflows/unreadable.yml": "on: &events [pull_request]\njobs:\n  test:\n    runs-on: x\n"
                                                "    steps:\n" + checkout,
            ".github/workflows/unparsed.yml": "on: [pull_request]\nzz-marker-line\n",
        }
        case = {"harness": "claude-code", "run": ["inspect"], "repository": {"files": files}}
        code, facts, out, err = gs.run_case(self.tmp, case)["results"]["inspect"]
        self.assertEqual((code, err), (0, ""), out)

        def job(job_id, every, reasons, ref, why, name=None, uncertain=False):
            return {"id": job_id, "name": name or job_id, "every_pr": every, "reasons": reasons,
                    "uncertain": uncertain, "checkout": ref and {"ref": ref, "reasons": [why]}}

        pr = ["pull_request, with no filter that leaves a PR out"]
        target = ["pull_request_target, with no filter that leaves a PR out"]
        refused = ("under pull_request_target actions/checkout refuses a fork PR's head unless the step sets "
                   "`allow-unsafe-pr-checkout: true`")
        merge = "actions/checkout with no ref tests GitHub's synthetic merge commit, not the PR head"
        odd = [job("blank", True, pr, "merge_commit", merge),
               job("branch", True, pr, "uncertain", "a checkout ref is neither the default nor the PR head SHA"),
               job("conditional", True, pr, "uncertain",
                   "a checkout step has an `if:` or `continue-on-error`, so it may not take effect"),
               job("continuing", True, pr, "uncertain",
                   "a checkout step has an `if:` or `continue-on-error`, so it may not take effect"),
               job("exact", True, pr, "pr_head", "actions/checkout sets ref to the PR head SHA"),
               job("fixed", True, pr, "uncertain", "a checkout ref is neither the default nor the PR head SHA"),
               job("gated", True, pr + ["its `if:` reports skipped when false, which counts"], "uncertain",
                   "the job has an `if:`, so it may not run on a PR"),
               job("jobcoe", True, pr, "merge_commit", merge),
               job("mixed", True, pr, "uncertain", "its checkout steps disagree on the ref"),
               job("none", True, pr, "uncertain", "no actions/checkout step the reader recognizes"),
               job("other", True, pr, "uncertain", "a checkout step names another repository"),
               job("runcoe", True, pr, "merge_commit", merge),
               job("runif", True, pr, "merge_commit", merge),
               job("shared", True, pr + ["the check's name is uncertain: a reusable workflow names its checks "
                                         "after the called jobs"], "uncertain",
                   "a reusable workflow checks out in the called workflow", uncertain=True)]
        expected = [
            {"path": ".github/workflows/both.yml", "secrets": [], "secrets_inherit": False, "readable": True,
             "triggers": {"pull_request": None, "pull_request_target": None}, "uncertain": [],
             "jobs": [job("test", True, pr, "uncertain", refused)]},
            {"path": ".github/workflows/ci.yml", "secrets": [], "secrets_inherit": False, "readable": True,
             "triggers": {"pull_request": None, "push": {"branches": ["main"]}}, "uncertain": [],
             "jobs": [job("test", True, pr, "merge_commit", merge)]},
            {"path": ".github/workflows/filtered-merge.yml", "secrets": [], "secrets_inherit": False,
             "readable": True, "triggers": {"pull_request": {"paths": ["docs/**"]}}, "uncertain": [],
             "jobs": [job("test", False,
                          ["pull_request has a paths filter, so it doesn't run when no path matches"],
                          "merge_commit", merge)]},
            {"path": ".github/workflows/filtered.yml", "secrets": [], "secrets_inherit": False, "readable": True,
             "triggers": {"pull_request": {"paths": ["docs/**"]}}, "uncertain": [],
             "jobs": [job("test", False,
                          ["pull_request has a paths filter, so it doesn't run when no path matches"],
                          "pr_head", "actions/checkout sets ref to the PR head SHA")]},
            {"path": ".github/workflows/head.yml", "secrets": ["NPM_TOKEN"], "secrets_inherit": False,
             "readable": True, "triggers": {"pull_request_target": None}, "uncertain": [],
             "jobs": [job("test", True, target, "uncertain", refused, name="Head")]},
            {"path": ".github/workflows/negated.yml", "secrets": [], "secrets_inherit": False, "readable": True,
             "triggers": {"pull_request": {"branches": ["**", "!main"]}}, "uncertain": ["test"],
             "jobs": [job("test", None,
                          ["pull_request's branch filter ['**', '!main'] holds a negation, which may leave out main"],
                          "merge_commit", merge, uncertain=True)]},
            {"path": ".github/workflows/odd.yml", "secrets": [], "secrets_inherit": False, "readable": True,
             "triggers": {"pull_request": None}, "uncertain": ["shared"], "jobs": odd},
            {"path": ".github/workflows/optin.yml", "secrets": [], "secrets_inherit": False, "readable": True,
             "triggers": {"pull_request_target": None}, "uncertain": [],
             "jobs": [job("all", True, target, "pr_head", "actions/checkout sets ref to the PR head SHA"),
                      job("partial", True, target, "uncertain", refused)]},
            {"path": ".github/workflows/release.yml", "secrets": [], "secrets_inherit": False, "readable": True,
             "triggers": {"push": {"tags": ["v*"]}}, "uncertain": [],
             "jobs": [job("publish", False, ["not triggered by pull_request or pull_request_target"], None, None)]},
            {"path": ".github/workflows/target.yml", "secrets": [], "secrets_inherit": False, "readable": True,
             "triggers": {"pull_request_target": None}, "uncertain": [],
             "jobs": [job("label", True, target, "uncertain",
                          "under pull_request_target a checkout with no ref takes the base branch, not the PR")]},
            {"path": ".github/workflows/unparsed.yml", "secrets": [], "secrets_inherit": False,
             "readable": False, "reason": "a line that is neither a key nor an item",
             "triggers": None, "jobs": [],
             "uncertain": ["the generator's reader can't read this workflow: a line that is neither a key nor an "
                           "item"]},
            {"path": ".github/workflows/unreadable.yml", "secrets": [], "secrets_inherit": False,
             "readable": False, "reason": "an anchor, alias or tag", "triggers": None, "jobs": [],
             "uncertain": ["the generator's reader can't read this workflow: an anchor, alias or tag"]},
        ]
        self.assertEqual(facts["ci"]["workflows"], expected)
        checkouts = json.dumps([job["checkout"] for workflow in facts["ci"]["workflows"] for job in workflow["jobs"]])
        self.assertNotIn("zz-marker-ref", out)
        self.assertNotIn("head_ref", checkouts)
        self.assertEqual(facts["ci"]["secrets"], ["NPM_TOKEN"])

    def test_inspect_never_echoes_workflow_text_it_cannot_place(self):
        """#478: inspection names what it can't place in fixed words, so a redaction miss never leaks it."""
        sys.path.insert(0, os.path.dirname(support.GOVERN))
        from govlib import secrets
        markers = {"ref": "zq-opaque-ref-7f3a", "line": "zq-opaque-line-7f3a", "key": "zq-opaque-key-7f3a"}
        for marker in markers.values():
            self.assertEqual(secrets.redact(marker), marker, "the marker must be outside every redacted shape")
        files = {
            ".github/workflows/ref.yml": "on: [pull_request]\njobs:\n  test:\n    runs-on: x\n    steps:\n"
                                         "      - uses: actions/checkout@v4\n        with:\n"
                                         "          ref: %s\n" % markers["ref"],
            ".github/workflows/line.yml": "on: [pull_request]\n%s\n" % markers["line"],
            ".github/workflows/key.yml": "on: [pull_request]\n%s: 1\n%s: 2\n" % (markers["key"], markers["key"]),
        }
        case = {"harness": "claude-code", "run": ["inspect"], "repository": {"files": files}}
        code, facts, out, err = gs.run_case(self.tmp, case)["results"]["inspect"]
        for place, marker in markers.items():
            with self.subTest(place=place):
                self.assertFalse(marker in out, "inspect printed the %s marker" % place)
                self.assertFalse(marker in err, "inspect wrote the %s marker to stderr" % place)
        self.assertEqual(code, 0, out)
        found = dict((workflow["path"].rsplit("/", 1)[1], workflow) for workflow in facts["ci"]["workflows"])
        self.assertEqual(found["ref.yml"]["jobs"][0]["checkout"]["ref"], "uncertain")
        self.assertEqual((found["line.yml"]["readable"], found["key.yml"]["readable"]), (False, False))


class CommittedReads(support.TempDirCase):
    def setUp(self):
        super().setUp()
        self.store = gs.build_store("released")
        self.home = gs.build_home("ready")
        self.root = gs.build_repository(self.tmp, {"repository": {"governed_at": 3}}, self.store)
        scratch = self.path("scratch")
        os.mkdir(scratch)
        self.env = gs.case_env({}, self.home, scratch, gs.recording({}, self.path("gh.json")))

    def entry(self, name, *args):
        return support.run_cli(support.GOVERN, [name, "--worktree", self.root, *args], self.env)

    def test_only_identical_committed_files_supply_text(self):
        with open(os.path.join(support.FIXTURES, "generator", "committed-reads.json")) as handle:
            case = json.load(handle)
        def git(*args):
            return support.git(self.root, *args)
        original = "```sh\necho original-example\n```\n"
        draft = original.replace("original-example", "draft-example")
        unchanged = "```sh\necho verified-example\n```"
        git("config", "filter.example.clean", "sed s/draft-example/original-example/g")
        git("config", "filter.example.smudge", "sed s/original-example/draft-example/g")
        changed = [case[k] for k in ("working_edit", "document", "staged")]
        files = dict.fromkeys(changed, original)
        files[case["working_edit"]] += gs.PLANTED["github-token"]
        files.update({case["unchanged"]: unchanged, case["filtered"]: draft,
                      ".gitattributes": case["filtered"] + " filter=example\n"})
        support.write_tree(self.root, files)
        link = os.path.join(self.root, case["link"])
        os.makedirs(os.path.dirname(link))
        os.symlink("../" + case["unchanged"], link)
        git("add", "-A")
        git("commit", "-qm", "inspection samples")
        self.assertEqual(git("status", "--porcelain"), "")
        drafts = dict.fromkeys(changed, draft)
        drafts[case["working_edit"]] += gs.PLANTED["aws-key"]
        support.write_tree(self.root, drafts)
        git("add", "--", case["staged"])
        code, out, err = self.entry("inspect", "--home", self.home)
        self.assertEqual((code, err), (0, ""))
        facts = json.loads(out)
        for path in changed + [case["link"], case["filtered"]]:
            with self.subTest(path=path, command="inspect"):
                self.assertIs(facts.get("byte_identity", {}).get("files", {}).get(path), False)
            with self.subTest(path=path, command="read"):
                code, out_read, err = self.entry("read", "--", path)
                self.assertEqual((code, json.loads(out_read), err), (1, {"path": path}, ""))
        self.assertNotIn(case["working_edit"], [item["path"] for item in facts["credentials"]])
        self.assertNotIn("draft-example", out)
        self.assertNotIn("original-example", out)
        self.assertEqual(facts["byte_identity"]["head"], git("rev-parse", "HEAD").strip())
        self.assertIs(facts["byte_identity"]["files"][case["unchanged"]], True)
        self.assertIn({"path": case["unchanged"], "line": 2, "command": "echo verified-example"},
                      facts["commands"]["documents"])
        code, out, err = self.entry("read", "--", case["unchanged"])
        self.assertEqual((code, json.loads(out)["text"], err), (0, unchanged, ""))

    def test_reader_and_inspect_emit_literal_unicode_and_escape_undecodable_bytes(self):
        path = "指南/TESTING.md"
        command = "echo 验证 café 🧪"
        text = "```sh\n" + command + "\n```\n"
        support.write_tree(self.root, {path: text})
        mixed = "AGENTS.md"
        with open(os.path.join(self.root, mixed), "wb") as handle:
            handle.write(text.encode("utf-8") + b"\xff")
        support.git(self.root, "add", "--", path, mixed)
        support.git(self.root, "commit", "-qm", "Unicode examples")
        for name, args in (("read", ["--", mixed]), ("inspect", ["--home", self.home])):
            with self.subTest(command=name):
                code, out, err = self.entry(name, *args)
                self.assertEqual((code, err), (0, ""))
                self.assertIn(command, out)
                facts = json.loads(out)
                if name == "read":
                    self.assertIn(r"\udcff", out)
                    self.assertEqual(facts["text"], text + "\udcff")
                else:
                    self.assertIn(path, out)
                    self.assertIn({"path": path, "line": 2, "command": command}, facts["commands"]["documents"])

    def test_overlapping_credential_shapes_are_redacted_through_their_last_byte(self):
        path = "指南/AGENTS.md"
        # Two existing, nonfunctional fixture shapes share a boundary inside the first match.
        example = "AI" + "za" + "X" * 20 + "-" + gs.PLANTED["aws-key"]
        support.write_tree(self.root, {path: "before\n" + example + "\nafter"})
        support.git(self.root, "add", "--", path)
        support.git(self.root, "commit", "-qm", "overlapping examples")
        code, out, err = self.entry("read", "--", path)
        self.assertEqual((code, err), (0, ""))
        expected = ("before\n<redacted Google API key at 指南/AGENTS.md:2>"
                    "<redacted AWS access key ID at 指南/AGENTS.md:2>\nafter")
        self.assertTrue(json.loads(out)["text"] == expected, "incomplete located redaction")

    def test_located_redaction_reports_a_shape_contained_in_a_multiline_key(self):
        path = "AGENTS.md"
        lines = [gs.PLANTED["private-key"], gs.PLANTED["github-token"], gs.PLANTED["private-key-end"], "after"]
        support.write_tree(self.root, {path: "\n".join(lines)})
        support.git(self.root, "commit", "-qam", "nested fixture shapes")
        code, out, err = self.entry("read", "--", path)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(json.loads(out)["text"].splitlines() == [
            "<redacted private key at AGENTS.md:1>", "<redacted GitHub token at AGENTS.md:2>", "", "after"
        ], "a contained credential must have its own original location")

    def credential_lines(self):
        lines, expected = ["keep"], {2: "private key"}
        lines.extend(gs.PLANTED[k] for k in ("private-key", "private-key-body", "private-key-end"))
        for kind, name in gs.SHAPE_PLANTS.items():
            if kind != "private key":
                lines.append("example " + gs.PLANTED[name])
                expected[len(lines)] = kind
        return lines + ["end"], expected

    def test_reader_reports_credentials_at_their_original_lines(self):
        from credential_plants import assert_no_values

        path = "AGENTS.md"
        lines, expected = self.credential_lines()
        support.write_tree(self.root, {path: "\n".join(lines)})
        support.git(self.root, "commit", "-qam", "credential examples")
        code, out, err = self.entry("read", "--", path)
        assert_no_values(self, out, err)
        self.assertEqual((code, err), (0, ""))
        safe = json.loads(out)["text"].splitlines()
        self.assertEqual((safe[0], safe[-1]), ("keep", "end"))
        for line, kind in expected.items():
            self.assertIn("<redacted %s at AGENTS.md:%d>" % (kind, line), safe[line - 1])

    def test_mend_redacts_multiline_credentials_before_selecting_dropped_lines(self):
        from credential_plants import assert_no_values

        path = "AGENTS.md"
        text = support.read_text(os.path.join(self.root, path))
        lines, expected = self.credential_lines()
        offset = text[:text.index("# AGENTS.md")].count("\n")
        text = text.replace("# AGENTS.md", "\n".join(lines)).replace("<!-- governance:end -->", "")
        support.write_tree(self.root, {path: text})
        support.git(self.root, "commit", "-qam", "damaged markers")
        code, out, err = self.entry("mend-markers", "--store", self.store)
        assert_no_values(self, out, err)
        self.assertEqual((code, err), (0, ""))
        dropped = "\n".join(json.loads(out)["mended"][0]["dropped"])
        for line, kind in expected.items():
            self.assertIn("<redacted %s at AGENTS.md:%d>" % (kind, line + offset), dropped)

    def test_reader_returns_only_location_when_the_index_is_unreadable(self):
        path = "AGENTS.md"
        self.env["GIT_INDEX_FILE"] = self.path("invalid-index")
        support.write_tree(self.tmp, {"invalid-index": "unreadable index"})
        code, out, err = self.entry("read", "--", path)
        self.assertEqual((code, json.loads(out), err), (1, {"path": path}, ""))

    def test_other_outputs_keep_a_failed_source_by_location(self):
        record = ".github/governance/record.yml"
        workflow = ".github/workflows/ci.yml"
        skill = ".agents/skills/example/SKILL.md"
        support.write_tree(self.root, {skill: "---\nname: original-skill\n---\n"})
        support.git(self.root, "add", "--", skill)
        support.git(self.root, "commit", "-qm", "example skill")
        support.write_tree(self.root, {record: "example-record", workflow: "jobs: example-workflow",
                                      skill: "---\nname: draft-skill\n---\n",
                                      "package.json": '{"scripts":{"test":"example-manifest"}}'})
        code, out, err = self.entry("inspect", "--home", self.home)
        self.assertEqual((code, err), (0, ""))
        for marker in ("example-record", "example-workflow", "draft-skill", "original-skill", "example-manifest"):
            self.assertFalse(marker in out, marker)
        facts = json.loads(out)
        self.assertEqual(facts["record"], {"path": record})
        for path in (record, workflow, skill, "package.json"):
            self.assertIs(facts["byte_identity"]["files"][path], False)
        for command in ("preconditions", "mode", "mend-markers"):
            with self.subTest(command=command):
                code, out, err = self.entry(command, "--store", self.store)
                self.assertEqual((code, json.loads(out).get("error"), err), (2, record, ""))

    def test_inspect_names_workflows_removed_from_the_index(self):
        workflows = support.git(self.root, "ls-files", ".github/workflows").splitlines()
        support.git(self.root, "rm", "-q", "--cached", "--", *workflows)
        code, out, err = self.entry("inspect", "--home", self.home)
        self.assertEqual((code, err), (0, ""))
        facts = json.loads(out)
        self.assertFalse(facts["ci"]["none"])
        self.assertEqual(facts["ci"]["workflows"], [])
        for path in workflows:
            self.assertIs(facts["byte_identity"]["files"].get(path), False)

    def test_mode_keeps_unverified_files_out_of_repair_diagnostics(self):
        path = "AGENTS.md"
        workflow = ".github/workflows/governance-gate.yml"
        before = support.read_text(os.path.join(self.root, path))
        support.write_tree(self.root, {path: before.replace("<!-- governance:end -->", ""),
                                      workflow: "example workflow"})
        code, out, err = self.entry("mode", "--store", self.store)
        self.assertEqual((code, err), (0, ""))
        drift = json.loads(out)["drift"]
        self.assertEqual(drift.get("unverified_files"), sorted([path, workflow]))
        self.assertEqual(drift["markers"], [])
        self.assertEqual(drift["differences"], [])
        self.assertFalse(drift["in_files"])

    def test_mend_keeps_uncommitted_rules_and_omits_their_text(self):
        path = "AGENTS.md"
        before = support.read_text(os.path.join(self.root, path)).replace("# AGENTS.md", "# local-example")
        before = before.replace("<!-- governance:end -->", "")
        support.write_tree(self.root, {path: before})
        code, out, err = self.entry("mend-markers", "--store", self.store)
        self.assertEqual((code, json.loads(out).get("error"), err), (2, path, ""))
        self.assertEqual(support.read_text(os.path.join(self.root, path)), before)


class CredentialCoverage(support.TempDirCase):
    def test_every_supported_shape_has_a_runtime_plant(self):
        from govlib import secrets

        self.assertEqual(set(gs.SHAPE_PLANTS), {kind for kind, _ in secrets.SHAPES})
        for kind, name in gs.SHAPE_PLANTS.items():
            self.assertIn(kind, secrets.kinds(gs.PLANTED[name]), kind)

    def test_echoed_sources_reach_output_without_disclosing_plants(self):
        import credential_support as cs

        run = gs.run_case(self.tmp, cs.case())
        cs.assert_output(self, run)

    def test_caught_errors_redact_every_shape(self):
        import credential_support as cs

        case = {"run": ["inspect"], "github": {"refused_reads": {"": cs.bundle()}}}
        code, facts, out, err = gs.run_case(self.tmp, case)["results"]["inspect"]
        cs.assert_no_values(self, out, err)
        self.assertEqual(code, 2)
        self.assertEqual(err, "")
        self.assertTrue(cs.bundle(redacted=True) in facts["error"], "caught error not echoed")

    def test_bypassing_redaction_is_detected_for_sources_and_errors(self):
        import credential_support as cs

        scripts = self.path("scripts")
        shutil.copytree(os.path.dirname(support.GOVERN), scripts)
        entry = os.path.join(scripts, "govern.py")
        text = support.read_text(entry)
        self.assertEqual(text.count("secrets.redact(facts)"), 1)
        with open(entry, "w") as handle:
            handle.write(text.replace("secrets.redact(facts)", "facts"))
        cases = [cs.case(), {"run": ["inspect"], "github": {"refused_reads": {"": cs.bundle()}}}]
        for index, case in enumerate(cases):
            root = self.path("control-%d" % index)
            os.makedirs(root)
            run = gs.run_case(root, case, entry=entry)
            _, _, out, err = run["results"]["inspect"]
            with self.assertRaisesRegex(AssertionError, "plant disclosed"):
                cs.assert_no_values(self, out, err)
            for kind, name in gs.SHAPE_PLANTS.items():
                self.assertTrue(gs.PLANTED[name] in out, "negative control not reached: " + kind)

    def test_source_inventory_matches_supported_manifest_and_document_classes(self):
        import credential_support as cs
        from govlib import inspection

        self.assertEqual(set(cs.MANIFEST_NAMES), {name for name, tool in inspection.MANIFESTS.items()
                                                if name == "package.json" or tool in ("make", "just")})
        self.assertEqual(inspection.COMMAND_DOCS.pattern,
                         r"(^|/)(readme|contributing|development|hacking|building|testing)[^/]*\.(md|rst|txt)$|^docs/agents/build\.md$")
        self.assertTrue(all(inspection.COMMAND_DOCS.search(path) for path in cs.DOCUMENTS))


class SingleWriter(unittest.TestCase):
    """A narrow structural guard, not a general Python information-flow analyzer."""

    def test_entry_and_library_keep_one_output_writer(self):
        import credential_support as cs

        scripts = os.path.dirname(support.GOVERN)
        self.assertEqual(cs.output_writers(support.read_text(support.GOVERN), entry=True), [])
        for name in sorted(os.listdir(os.path.join(scripts, "govlib"))):
            if name.endswith(".py"):
                self.assertEqual(cs.output_writers(support.read_text(os.path.join(scripts, "govlib", name))), [], name)

    def test_guard_rejects_added_writers_but_not_captured_subprocess_output(self):
        import credential_support as cs

        for text in ("print('extra')", "sys.stdout.write('extra')", "sys.stderr.write('extra')",
                     "stream = sys.stdout\nstream.write('extra')", "from sys import stderr as stream",
                     "os.write(1, b'extra')", "sys.__stdout__.write('extra')"):
            self.assertTrue(cs.output_writers(text), "writer guard missed a planted writer")
            self.assertTrue(cs.output_writers(support.read_text(support.GOVERN) + "\n" + text, entry=True))
        self.assertEqual(cs.output_writers("result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)\ntext = result.stdout"), [])


def _add_case(name):
    def test(self):
        self.assert_case(name)

    test.__doc__ = "Seam A case %s" % name
    setattr(SeamA, "test_" + re.sub(r"[^A-Za-z0-9]+", "_", name), test)


for _name in gs.case_names():
    _add_case(_name)


class FixtureSetup(support.TempDirCase):
    """#115's actual construction/baseline seam; provenance: #99 and PR #114."""

    def test_neither_setup_commit_can_leave_maintenance_across_baseline(self):
        for index, selected in enumerate(("tally before Initialize", "the fixture's state")):
            with self.subTest(commit=selected):
                root = self.path(str(index))
                os.makedirs(root)
                bindir, server = fixture_maintenance.install(root, shutil.which("git"), selected)
                original = gs.tree_snapshot
                captured = []

                def snapshot(worktree):
                    before = original(worktree)
                    if not captured:
                        captured.append(before)
                        # Every dispatched worker has acknowledged readiness before
                        # commit returned. No connection can arrive late here.
                        log = os.path.join(root, "maintenance.sock.dispatch")
                        if os.path.exists(log):
                            rows = [json.loads(line) for line in support.read_text(log).splitlines()]
                            if any(row["commit"] == selected for row in rows):
                                channel, _ = server.accept()
                                with channel:
                                    channel.settimeout(10)
                                    channel.sendall(b"G")
                                    result = json.loads(channel.recv(65536))
                                    self.assertEqual(result, {"exit": 0, "stderr": ""})
                    return before

                try:
                    with patch.dict(os.environ, {"GIT_EXEC_PATH": bindir}), patch.object(gs, "tree_snapshot", snapshot):
                        run = gs.run_case(root, gs.load_case("older-record"))
                finally:
                    server.close()
                self.assertEqual(run["after"][0], run["before"][0],
                                 "setup maintenance crossed the complete baseline: " + selected)
                self.assertEqual(support.git(run["worktree"], "log", "--format=%s").splitlines(),
                                 ["the fixture's state", "tally before Initialize"])
                self.assertFalse(os.path.exists(os.path.join(root, "maintenance.sock.dispatch")),
                                 "a setup commit still dispatched maintenance")

    def test_the_default_tally_caller_still_dispatches_maintenance(self):
        bindir, server = fixture_maintenance.install(self.tmp, shutil.which("git"), "not selected")
        try:
            with patch.dict(os.environ, {"GIT_EXEC_PATH": bindir}):
                gs.materialized.tally_worktree(self.tmp)
        finally:
            server.close()
        rows = [json.loads(line) for line in support.read_text(self.path("maintenance.sock.dispatch")).splitlines()]
        self.assertEqual([row["commit"] for row in rows], ["tally before Initialize"])

    def test_a_commit_in_the_exact_product_environment_still_runs_maintenance(self):
        bindir, server = fixture_maintenance.install(self.tmp, shutil.which("git"), "not selected")
        real_run = subprocess.run
        commits = []

        def execute(args, **kwargs):
            if (not commits and args[:2] == [sys.executable, support.GOVERN] and "--worktree" in args):
                commits.append("product-environment control")
                result = real_run(["git", "commit", "--allow-empty", "-qm", commits[0]],
                                  cwd=kwargs["cwd"], env=kwargs["env"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                self.assertEqual((result.returncode, result.stderr), (0, b""))
            return real_run(args, **kwargs)

        try:
            with patch.dict(os.environ, {"GIT_EXEC_PATH": bindir}), patch.object(subprocess, "run", execute):
                run = gs.run_case(self.tmp, gs.load_case("older-record"))
        finally:
            server.close()
        rows = [json.loads(line) for line in support.read_text(self.path("maintenance.sock.dispatch")).splitlines()]
        self.assertEqual([row["commit"] for row in rows], commits)
        self.assertEqual(commits, ["product-environment control"])
        with self.assertRaises(AssertionError):
            self.assertEqual(run["after"][0], run["before"][0], "a run changed the worktree")

    def test_real_writes_during_the_measured_interval_are_still_rejected(self):
        for index, kind in enumerate(("ordinary-file", "loose-object")):
            with self.subTest(write=kind):
                root = self.path(str(index))
                os.makedirs(root)
                real_run = subprocess.run
                product_envs = []

                def execute(args, **kwargs):
                    if args[:2] == [sys.executable, support.GOVERN] and "--worktree" in args:
                        product_envs.append(dict(kwargs["env"]))
                        if len(product_envs) == 1:
                            worktree = kwargs["cwd"]
                            if kind == "ordinary-file":
                                with open(os.path.join(worktree, "independent-write.txt"), "w") as handle:
                                    handle.write("real independent write during measurement\n")
                            else:
                                result = real_run(["git", "-C", worktree, "hash-object", "-w", "--stdin"],
                                                  input=b"real independent object during measurement\n",
                                                  env=kwargs["env"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                                self.assertEqual(result.returncode, 0, result.stderr)
                    return real_run(args, **kwargs)

                with patch.object(subprocess, "run", execute):
                    run = gs.run_case(root, gs.load_case("older-record"))
                self.assertEqual(len(product_envs), 3)
                for env in product_envs:
                    # Ask real Git with each exact product environment, rather than
                    # assuming a particular environment-variable encoding of config.
                    config = real_run(["git", "-C", run["worktree"], "config", "--get-regexp", "^maintenance\\."],
                                      env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    self.assertEqual((config.returncode, config.stdout, config.stderr), (1, b"", b""))
                for command, (code, facts, out, err) in run["results"].items():
                    self.assertEqual((code, err), (0, ""), out)
                    want = gs.load_case("older-record")["expect"].get(command, {})
                    self.assertEqual(gs.subset({k: v for k, v in want.items()
                                               if k not in ("exit", "items", "checklist")}, facts), [])
                changed = {path for path in set(run["before"][0]) | set(run["after"][0])
                           if run["before"][0].get(path) != run["after"][0].get(path)}
                if kind == "ordinary-file":
                    self.assertEqual(changed, {"independent-write.txt"})
                else:
                    self.assertTrue(any(path.startswith(".git/objects/") for path in changed), changed)
                with self.assertRaises(AssertionError):
                    self.assertEqual(run["after"][0], run["before"][0], "a run changed the worktree")


class Handover(support.TempDirCase):
    """CRIT-6 and CRIT-10's deterministic handover rule, through the one entry."""

    def run_rule(self, row):
        name = os.path.join(self.tmp, "mode.json")
        with open(name, "w") as handle:
            json.dump({"mode": row["mode"], "drift": {
                "owner_script_changed": row["owner_script_changed"], "in_github": row["in_github"],
                "github": {"unreadable": ["ruleset Gate: Not Found"] if row["failed_reads"] else [],
                           "rulesets_unread": row["rulesets_unread"]}}}, handle)
        args = ["handover", "--mode-facts", name]
        return support.govern(args + (["--required-checks-changed"] if row["required_checks_changed"] else []))

    def test_each_row_of_the_rule(self):
        with open(os.path.join(support.FIXTURES, "generator", "handover.json")) as handle:
            rows = json.load(handle)
        for row in rows:
            with self.subTest(row["case"]):
                code, facts = self.run_rule(row)
                self.assertEqual(code, 0, facts)
                self.assertEqual(facts["owner_command"], row["owner_command"], facts)

    def test_a_file_that_isnt_a_mode_report_is_a_refusal(self):
        name = os.path.join(self.tmp, "bad.json")
        for text in ("[]", '{"drift": []}', '{"drift": {"github": 1}}'):
            with open(name, "w") as handle:
                handle.write(text)
            code, facts = support.govern(["handover", "--mode-facts", name])
            self.assertEqual(code, 2, facts)
            self.assertIn("isn't a `mode` report", facts["error"])

    def test_the_line_says_what_the_command_does(self):
        row = {"mode": "Repair", "owner_script_changed": False, "required_checks_changed": False,
               "in_github": False, "failed_reads": True, "rulesets_unread": False}
        code, facts = self.run_rule(row)
        self.assertEqual(facts["lines"], [gs_line("at target")], facts)
        code, facts = self.run_rule(dict(row, rulesets_unread=True))
        self.assertEqual(facts["lines"], [gs_line("at target"), gs_line("list unread")], facts)


def gs_line(which):
    return {"at target": "这条命令在 GitHub 已是目标状态时不写入任何内容，否则把 GitHub 恢复到目标状态。",
            "list unread": "规则集列表没有读到，所以脚本可能删除作用于默认分支、但本次运行没有事先列出的规则集；它的报告会写明删除了哪些。"}[which]


class SkillFiles(unittest.TestCase):
    """CRIT-1: #41 §11's four conditions on the real skill files, the identity hash, and ticket #480's
    Initialize rollback parity with `tests/target_state.py` and the latest draft owner script."""

    SKILL = os.path.dirname(os.path.dirname(support.GOVERN))

    def test_public_subcommands_have_help(self):
        import govern

        commands, = (a for a in govern.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
        descriptions = {a.dest: a.help for a in commands._choices_actions}
        for name in commands.choices:
            with self.subTest(command=name):
                self.assertTrue((descriptions.get(name) or "").strip())
                self.assertNotEqual(descriptions[name], argparse.SUPPRESS)

    def test_skill_commands_parse_with_the_documented_flags(self):
        import govern

        parser = govern.build_parser()
        commands, = (a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        seen = set()
        flags = {option for sub in commands.choices.values() for option in sub._option_string_actions}
        for path in Path(self.SKILL).glob("*.md"):
            doc = path.read_text()
            # Inline examples can wrap. Shell-block commands occupy their own line.
            for inline, line in re.findall(r"`<entry>\s+([^`]+)`|^\s*<entry>[ \t]+([^\n]+)", doc, re.M):
                argv = re.sub(r"<[^>]+>", "VALUE", inline or line).split()
                with self.subTest(file=path.name, argv=argv):
                    choices = commands.choices[argv[0]]
                    for arg in argv[1:]:
                        if arg.startswith("--") and arg != "--":
                            self.assertIn(arg.partition("=")[0], choices._option_string_actions)
                    parser.parse_args(argv)
                seen.add(argv[0])
            for option in re.findall(r"`(--[\w-]+)", doc):
                self.assertIn(option, flags, path.name)
        self.assertIn("render", seen)

    def test_skill_json_examples_match_confirmed_and_issue_fact_keys(self):
        from govlib import record, render
        from test_scenario_runner import FACTS, runner

        docs = "\n".join(path.read_text() for path in Path(self.SKILL).glob("*.md"))
        confirmed = re.findall(r"Confirmed JSON shape:\s*`([^\n`]+)`", docs)
        self.assertTrue(confirmed, "missing confirmed JSON example")
        legacy = json.loads(Path(support.REAL_STORE, "1", "manifest.json").read_text())
        with_bots = json.loads(Path(support.REAL_STORE, "3", "manifest.json").read_text())
        for example in confirmed:
            values = json.loads(example)
            self.assertEqual(set(values), set(record.CONFIRMED_KEYS_V3))
            render.check_confirmed(values, with_bots)
            del values["review_bots"]
            render.check_confirmed(values, legacy)

        blocks = runner.BLOCK.findall(docs)
        self.assertTrue(blocks, "missing govern-facts example")
        for example in blocks:
            data = runner.parse_issue("```govern-facts\n%s\n```" % example)
            self.assertIsNotNone(data, "govern-facts keys differ from the issue parser")
            for key in ("rules", "sensitive_paths", "actions_secrets"):
                self.assertTrue(data[key], key)
                for item in data[key]:
                    expected = record.PATH_KEYS if key == "sensitive_paths" else FACTS[key][0]
                    self.assertEqual(set(item), set(expected), key)

    def smoke_section(self, heading):
        text = support.read_text(os.path.join(self.SKILL, "SKILL.md"))
        body = text.split("\n## " + heading + "\n", 1)[1].split("\n## ", 1)[0]
        return " ".join(body.split())

    def test_smoke_uses_the_installed_template_for_the_policy_governing_the_run(self):
        facts = self.smoke_section("1. Facts")
        for clause in (
            "Initialize uses the version it will render, including when the record does not parse.",
            "Upgrade and Repair use the version already adopted on the default branch.",
            "Before rendering under version 7 or later, apply Product smoke in "
            "`store/<version>/templates/docs/agents/after-merge.md`",
            "[Policies before version 7](conditional.md#policies-before-version-7)",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, facts)
        self.assertNotIn("If no executable smoke can be determined, stop before creating the ticket", facts)
        legacy = " ".join(Path(self.SKILL, "conditional.md").read_text().split())
        self.assertIn("After merge in `store/<version>/templates/docs/agents/builder.md`", legacy)
        self.assertIn("Only version 7 or later permits “not applicable”", legacy)
        self.assertIn("product CI or a local smoke chosen in advance", legacy)
        self.assertIn("In version 1, count only a default-branch product build or test on the exact squash commit.",
                      legacy)

    def test_local_smoke_selection_and_trial_respect_the_mode_and_tier(self):
        facts = self.smoke_section("1. Facts")
        for clause in (
            "Under every policy, prepare the smoke item for a high run or an Upgrade that could become high. "
            "If neither a smoke nor “not applicable” is available, say what is missing in the confirmation.",
            "Only Initialize may try a proposed smoke before habit answers, in a temporary worktree.",
            "Try it only if local, permitted, credential-free, and free of publishing, deployment and "
            "production-resource access. If untried, say so.",
            "At Upgrade and Repair, propose it using only the reader and run it after merge.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, facts)
        self.assertIn("If a listed command is the proposed product smoke, use only the optional trial "
                      "in Facts.", self.smoke_section("2. Judgment"))
        confirmation = self.smoke_section("3. The confirmation")
        self.assertIn("Once habit’s answer settles the tier, a high run with unresolved smoke stops before "
                      "creating its ticket.", confirmation)
        self.assertIn("If an Upgrade settles below high, close the high-only smoke item even if habit left it "
                      "unanswered. Continue without waiting for a local smoke choice.", confirmation)

    def test_smoke_decision_reaches_confirmation_issue_build_document_and_handover(self):
        confirmation = self.smoke_section("3. The confirmation")
        for clause in (
            "plus the smoke item from Facts; (3)",
            "the Upgrade’s smoke item from Facts",
            "how it is restored, the smoke item from Facts,",
            "When the policy permits “not applicable” and the contents support it, give that finding and its "
            "basis in place of a smoke in Initialize item 2 (including a rebuilt record), at Repair, "
            "and at any Upgrade that is or could become high.",
            "Offer no choice between adding a product and naming a command. "
            "Resolve disagreement with habit before continuing.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, confirmation)
        for heading, clause in (
            ("4. The issue", "For “not applicable”, record the basis and habit’s answer."),
            ("4. The issue", "selecting a smoke is not passing it"),
            ("5. Writing", "Only at Initialize with confirmed “not applicable”, put the skeleton’s "
                           "no-product line in the visible build document. With a runnable product, omit "
                           "the line and record the commands. Upgrade leaves an existing build document "
                           "alone on this account."),
            ("6. After merge", "If the ticket says “not applicable”, recheck the actual squash commit "
                               "under the same Builder rule before handing over the owner-script command."),
            ("6. After merge", "Continue to step 2 when required smoke passes or the recheck confirms "
                               "“not applicable”."),
        ):
            with self.subTest(heading=heading, clause=clause):
                self.assertIn(clause, self.smoke_section(heading))

    def test_version_nine_review_bots_are_optional_extras_with_an_empty_default(self):
        judgment = self.smoke_section("2. Judgment")
        for clause in (
            "from version 9, present the supported bots as optional extras and propose an empty enabled "
            "list by default; name what each needs from habit (the `preconditions` checklist) only for a "
            "bot habit enables.",
            "habit may opt into any supported bots in preference order, including none, one or more.",
            "Before version 9, propose those bots, enabled in the manifest's order, and name what each "
            "needs from habit (the `preconditions` checklist); a shorter list is allowed.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, judgment)
        confirmation = self.smoke_section("3. The confirmation")
        for clause in (
            "when the version's manifest lists `review_bots`, the enabled review bots in preference "
            "order — from version 9, the optional extras, with an empty list proposed by default.",
            "From version 9, an empty enabled list is a valid confirmed value and needs no connection step.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, confirmation)
        writing = self.smoke_section("5. Writing")
        self.assertIn("Never invent the review bot list. From version 9, habit's empty list renders as "
                      "an empty `review_bots`, and no enabled bot fills it.", writing)

    def test_build_document_ci_coverage_follows_the_inspected_checkout_ref(self):
        """Spec #467: Initialize states CI coverage from each PR job's checkout fact, never from a guess."""
        step = self.smoke_section("5. Writing").split(" 4. ", 1)[1].split(" 5. ", 1)[0]
        for clause in ("Write its CI section from each PR job's inspection under one condition:",
                       "a job covers a command only when `every_pr` is `true`, the job is not `uncertain`, its "
                       "`checkout.ref` is `merge_commit` or `pr_head`, and neither the job nor the command's "
                       "step has an `if:` or `continue-on-error`.",
                       "`merge_commit` means PR CI tests GitHub's synthetic merge commit and covers the unit "
                       "and integration commands that job runs on that commit, but no exact-head or "
                       "merge-base-sensitive command (such checks stay local);",
                       "`pr_head` covers only the commands that job runs on the head.",
                       "Everything else claims no coverage and gives its reason: `checkout.ref: uncertain`, "
                       "`every_pr` not `true` (path-, branch- or type-filtered, or not known), a conditional "
                       "job or step, or a workflow with `readable: false` (say only that the generator could "
                       "not read it)."):
            with self.subTest(clause=clause):
                self.assertIn(clause, step)
        self.assertNotIn("so say that it covers no exact-head Verification command", step)
        sys.path.insert(0, os.path.join(self.SKILL, "scripts"))
        from govlib import render, store
        templates = store.Store(support.REAL_STORE)
        for version in [v for v in templates.versions() if v >= 9]:
            holder = tempfile.TemporaryDirectory()
            self.addCleanup(holder.cleanup)
            dest = holder.name
            render.render(templates, dest, "example/rendered", "main", dict(gs.TALLY_CONFIRMED, review_bots=["codex"]),
                          version, allow_unreleased=True)
            rendered = Path(dest, "docs", "agents", "build.md").read_text()
            ci = " ".join(rendered.split("## CI", 1)[1].split("## ", 1)[0].split())
            # Version 10 follows the calibrated coverage rule in §5 (test above); its
            # skeleton also names which commands a declared-covered check may skip locally.
            merge_clause = ("`merge_commit` means PR CI tests GitHub's synthetic merge commit and covers no "
                            "exact-head Verification command;" if version == 9 else
                            "`merge_commit` means PR CI tests GitHub's synthetic merge commit and covers the "
                            "unit and integration commands that job runs on that commit, but no exact-head or "
                            "merge-base-sensitive command (such checks stay local);")
            for clause in ("State each PR job's `checkout.ref` from the inspection:",
                           merge_clause,
                           "`pr_head` covers only the commands that job runs on the head;",
                           "`uncertain` claims no coverage and says why.",
                           "A workflow the generator could not read claims no coverage."):
                with self.subTest(version=version, clause=clause):
                    self.assertIn(clause, ci)
            if version >= 10:
                with self.subTest(version=version, clause="declared-covered pre-push skip"):
                    self.assertIn("only commands so declared covered may skip a local pre-push rerun", ci)
                    self.assertNotIn("covers no exact-head Verification command", ci)

    def test_initialize_revert_lists_owner_script_targets_and_their_prior_record(self):
        """Spec #467: habit records what the owner script replaces, then restores it after disabling Gate."""
        step = self.smoke_section("5. Writing").split(" 6. ", 1)[1]
        initialize = step.split("At Initialize, ", 1)[1]
        for clause in (
            "the PR's Revert field and the high-risk report's revert note list every change the owner script "
            "makes, and whether each item existed before:",
            "the Gate, Merge and History rulesets with their bypass lists;",
            "each other ruleset that applies to the default branch, and the default branch's classic branch "
            "protection, which it removes;",
            "the repository settings for merge commits, squash merging, rebase merging, auto-merge and "
            "automatic deletion of head branches;",
            "the Actions setting that lets workflows approve pull requests;",
            "and, on a public repository, secret scanning, push protection and the `governance-gate` Actions "
            "event policy.",
            "They tell habit to record, before running the owner script, each existing ruleset's bypass list "
            "and body, the branch protection, each setting above, and any existing `governance-gate` event "
            "policy's enforcement, workflow paths and allowed events, which only an admin can read in full.",
            "After a revert, without the owner script, habit disables the Gate ruleset first, since it would "
            "otherwise require a gate the revert removes, then restores from that record each ruleset, bypass "
            "list, branch protection, setting and event policy that existed before, and deletes each ruleset "
            "and event policy the owner script created.",
        ):
            with self.subTest(clause=clause):
                self.assertIn(clause, initialize)

    # ticket #480: the target keys the latest draft owner.sh writes, and the Initialize rollback prose
    # SKILL.md must carry for each. target_state.py and owner.sh supply the keys; these tables
    # only say how SKILL.md names them, so a new key fails here until its prose exists.
    SETTING_ROLLBACK_PROSE = {
        "allow_squash_merge": "squash merging",
        "allow_merge_commit": "merge commits",
        "allow_rebase_merge": "rebase merging",
        "allow_auto_merge": "auto-merge",
        "delete_branch_on_merge": "automatic deletion of head branches",
    }
    SECURITY_ROLLBACK_PROSE = {
        "secret_scanning": "secret scanning",
        "secret_scanning_push_protection": "push protection",
    }
    WORKFLOW_APPROVAL_KEY = "can_approve_pull_request_reviews"
    WORKFLOW_ROLLBACK_PROSE = {
        WORKFLOW_APPROVAL_KEY: "the Actions setting that lets workflows approve pull requests",
    }
    EVENT_POLICY_ROLLBACK_PROSE = {
        ("name",): "`governance-gate` Actions event policy",
        ("enforcement",): "event policy's enforcement",
        ("conditions", "workflow_path", "include"): "workflow paths",
        ("conditions", "workflow_path", "exclude"): "workflow paths",
        ("rules", "restrict_action_events", "parameters", "allowed_events"): "allowed events",
    }
    ROLLBACK_ITEMS = (
        ("the rulesets' bypass lists", "with their bypass lists"),
        ("each other ruleset on the default branch, which it removes",
         "each other ruleset that applies to the default branch"),
        ("the default branch's classic branch protection, which it removes",
         "classic branch protection, which it removes"),
        ("the existing event policy recorded before the owner script runs", "before running the owner script"),
        ("the record restored after a revert",
         "restores from that record each ruleset, bypass list, branch protection, setting and event policy "
         "that existed before"),
        ("the rulesets and event policy the owner script created",
         "deletes each ruleset and event policy the owner script created"),
    )

    def initialize_rollback_paragraph(self):
        """SKILL.md's Initialize rollback checklist, whitespace normalized."""
        step = self.smoke_section("5. Writing").split(" 6. ", 1)[1]
        return step.split("At Initialize, ", 1)[1]

    def latest_draft_owner_program(self):
        """The latest draft's owner program, and the gate constants its event policy names."""
        sys.path.insert(0, os.path.join(self.SKILL, "scripts"))
        from govlib import store
        from test_owner import embedded_program

        templates = store.Store(support.REAL_STORE)
        drafts = [version for version in templates.versions() if not templates.is_released(version)]
        version = (drafts or templates.versions())[-1]
        governance = os.path.join(support.REAL_STORE, str(version), "templates", "dot-github", "governance")
        constants = {}
        for node in ast.parse(support.read_text(os.path.join(governance, "gate.py"))).body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if getattr(target, "id", None) in ("CHECK", "GATE_WORKFLOW", "GATE_EVENT"):
                        constants[target.id] = ast.literal_eval(node.value)
        self.assertEqual(set(constants), {"CHECK", "GATE_WORKFLOW", "GATE_EVENT"}, governance)
        return (embedded_program(support.read_text(os.path.join(governance, "owner.sh"))),
                argparse.Namespace(**constants))

    @staticmethod
    def owner_program_values(program, names, extra=None):
        """The owner program's named top-level assignments and functions, run in a bare namespace."""
        nodes = []
        for node in ast.parse(program).body:
            if isinstance(node, ast.FunctionDef):
                bound = {node.name}
            elif isinstance(node, ast.Assign):
                bound = set(getattr(target, "id", "") for target in node.targets)
            else:
                continue
            if bound & names:
                nodes.append(node)
        namespace = dict(extra or {})
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "owner.sh's program", "exec"), namespace)
        missing = names - set(namespace)
        if missing:
            raise AssertionError("owner.sh's program binds no %s" % ", ".join(sorted(missing)))
        return namespace

    def owner_workflow_setting_body(self, program):
        """The body actions_cannot_approve PUTs, captured by running it against a stand-in gh and report."""
        written = []

        def gh_api(path, method="GET", body=None, timeout=None):
            if method == "GET":
                return {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": not written}
            written.append(body)
            return dict(body)

        namespace = self.owner_program_values(
            program,
            {"actions_cannot_approve"},
            {"gh_api": gh_api, "time": argparse.Namespace(sleep=lambda seconds: None)},
        )
        report = argparse.Namespace(line=lambda *args: None, wrote=lambda *args: None)
        namespace["actions_cannot_approve"](report, "example/repository")
        self.assertEqual(len(written), 1, "actions_cannot_approve made %d writes" % len(written))
        return written[0]

    def owner_target_keys(self):
        """The target keys the latest draft owner.sh writes, and the workflow key it changes."""
        program, gate = self.latest_draft_owner_program()
        namespace = self.owner_program_values(
            program,
            {"ADMIN_ROLE", "RULESET_NAMES", "SECRET_PROTECTION", "SETTINGS", "event_policy", "target_rulesets"},
            {"gate": gate},
        )
        settings = set(path[0] for _, fields in namespace["SETTINGS"] for path in fields)
        security = set()
        for _, fields in namespace["SECRET_PROTECTION"]:
            for path in fields:
                self.assertEqual((path[0], path[-1]), ("security_and_analysis", "status"), path)
                security.add(path[1])
        current = {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": True}
        body = self.owner_workflow_setting_body(program)
        return {
            "settings": settings,
            "security": security,
            "rulesets": set(namespace["RULESET_NAMES"]) | set(
                ruleset["name"] for ruleset in namespace["target_rulesets"]([])),
            "workflow": set(body),
            "workflow_changed": set(key for key, value in body.items() if value != current[key]),
            "event_policy": self.declared_paths(namespace["event_policy"]()[0]),
        }

    @staticmethod
    def declared_paths(value, prefix=()):
        """Every field path a declared object holds: dicts recurse, a typed rules list by each rule's type,
        and any other list ends at its field."""
        paths = set()
        if isinstance(value, dict):
            for key in sorted(value):
                paths.update(SkillFiles.declared_paths(value[key], prefix + (key,)))
        elif isinstance(value, list):
            if not value or not any(isinstance(item, dict) for item in value):
                paths.add(prefix)
            for item in value:
                if isinstance(item, dict):
                    kind = (item["type"],) if "type" in item else ()
                    paths.update(SkillFiles.declared_paths(
                        dict((key, item[key]) for key in item if key != "type"), prefix + kind))
        else:
            paths.add(prefix)
        return paths

    @staticmethod
    def path_label(path):
        return ".".join(path)

    def initialize_rollback_problems(self, settings=None, security=None, ruleset_names=None):
        """Every mismatch between target_state.py, the latest draft owner.sh and SKILL.md's checklist.

        ticket #480: the key sets are the contract, not their values. A target key with no owner-script
        write, an owner-script write target_state.py lacks, or a checklist that stops naming a key
        each leaves one problem naming the key or item at fault.
        """
        settings = TARGET_SETTINGS if settings is None else settings
        security = TARGET_SECURITY if security is None else security
        ruleset_names = RULESET_NAMES if ruleset_names is None else ruleset_names
        owner = self.owner_target_keys()
        problems = []
        for family, target_name, target_keys, owner_name, owner_keys in (
            ("setting", "target_state.py's TARGET_SETTINGS", settings, "owner.sh's SETTINGS", owner["settings"]),
            ("security setting", "target_state.py's TARGET_SECURITY", security,
             "owner.sh's SECRET_PROTECTION", owner["security"]),
            ("workflow setting", "target_state.py's TARGET_WORKFLOW", TARGET_WORKFLOW,
             "owner.sh's actions_cannot_approve", owner["workflow"]),
        ):
            for key in sorted(set(target_keys) - owner_keys):
                problems.append("%s declares %s %s, which %s does not write" % (target_name, family, key, owner_name))
            for key in sorted(owner_keys - set(target_keys)):
                problems.append("%s writes %s %s, which %s does not declare" % (owner_name, family, key, target_name))
        for name in sorted(set(ruleset_names) - owner["rulesets"]):
            problems.append("target_state.py's RULESET_NAMES declares ruleset %s, which owner.sh does not write"
                            % name)
        for name in sorted(owner["rulesets"] - set(ruleset_names)):
            problems.append("owner.sh writes ruleset %s, which target_state.py's RULESET_NAMES does not declare"
                            % name)
        if owner["workflow_changed"] != {self.WORKFLOW_APPROVAL_KEY}:
            problems.append("owner.sh's actions_cannot_approve changes the workflow settings %s, not only %s"
                            % (", ".join(sorted(owner["workflow_changed"])) or "nothing", self.WORKFLOW_APPROVAL_KEY))
        event_paths = self.declared_paths(EVENT_POLICY)
        for path in sorted(event_paths - owner["event_policy"]):
            problems.append("target_state.py's EVENT_POLICY declares event policy field %s, "
                            "which owner.sh's event_policy() does not write" % self.path_label(path))
        for path in sorted(owner["event_policy"] - event_paths):
            problems.append("owner.sh's event_policy() writes event policy field %s, "
                            "which target_state.py's EVENT_POLICY does not declare" % self.path_label(path))
        text = self.initialize_rollback_paragraph()
        for family, keys, prose in (
            ("setting", set(settings), self.SETTING_ROLLBACK_PROSE),
            ("security setting", set(security), self.SECURITY_ROLLBACK_PROSE),
            ("workflow setting", {self.WORKFLOW_APPROVAL_KEY}, self.WORKFLOW_ROLLBACK_PROSE),
        ):
            for key in sorted(keys):
                if key not in prose:
                    problems.append("SKILL.md's Initialize rollback checklist has no prose mapped to %s %s"
                                    % (family, key))
                elif prose[key] not in text:
                    problems.append("SKILL.md's Initialize rollback checklist does not name %s %s" % (family, key))
        for name in sorted(set(ruleset_names)):
            if name not in text:
                problems.append("SKILL.md's Initialize rollback checklist does not name ruleset %s" % name)
        for path in sorted(event_paths):
            if path not in self.EVENT_POLICY_ROLLBACK_PROSE:
                problems.append("SKILL.md's Initialize rollback checklist has no prose mapped to event policy "
                                "field %s" % self.path_label(path))
            elif self.EVENT_POLICY_ROLLBACK_PROSE[path] not in text:
                problems.append("SKILL.md's Initialize rollback checklist does not name event policy field %s"
                                % self.path_label(path))
        for item, phrase in self.ROLLBACK_ITEMS:
            if phrase not in text:
                problems.append("SKILL.md's Initialize rollback checklist misses the item %s" % item)
        return problems

    def test_initialize_revert_checklist_parity_reads_target_state_and_the_latest_owner_script(self):
        """ticket #480: the latest draft owner.sh writes exactly target_state.py's target keys, and SKILL.md
        names every one of them in its Initialize rollback checklist."""
        problems = self.initialize_rollback_problems()
        self.assertEqual(problems, [], "Initialize rollback parity:\n" + "\n".join(problems))

    def test_initialize_revert_checklist_parity_rejects_a_synthetic_target_key(self):
        """ticket #480: a target key the other side lacks, or an unprose'd one, fails the parity check naming it."""
        for family, overrides, expected in (
            ("setting", {"settings": dict(TARGET_SETTINGS, allow_squash_merge_synthetic=True)},
             "target_state.py's TARGET_SETTINGS declares setting allow_squash_merge_synthetic, "
             "which owner.sh's SETTINGS does not write"),
            ("security setting", {"security": dict(TARGET_SECURITY, secret_scanning_synthetic="enabled")},
             "target_state.py's TARGET_SECURITY declares security setting secret_scanning_synthetic, "
             "which owner.sh's SECRET_PROTECTION does not write"),
            ("ruleset", {"ruleset_names": tuple(RULESET_NAMES) + ("Synthetic",)},
             "target_state.py's RULESET_NAMES declares ruleset Synthetic, which owner.sh does not write"),
        ):
            with self.subTest(family=family):
                problems = self.initialize_rollback_problems(**overrides)
                self.assertIn(expected, problems)
                self.assertTrue(any("SKILL.md's Initialize rollback checklist" in problem for problem in problems),
                                problems)
        problems = self.initialize_rollback_problems(settings={})
        self.assertIn("owner.sh's SETTINGS writes setting allow_squash_merge, "
                      "which target_state.py's TARGET_SETTINGS does not declare", problems)

    def test_the_frontmatter_has_the_shape_the_entry_check_proved(self):
        text = support.read_text(os.path.join(self.SKILL, "SKILL.md"))
        head = text.split("---\n")[1]
        self.assertIn("name: govern-repository\n", head)
        self.assertIn("disable-model-invocation: true\n", head)
        self.assertIn("metadata:\n  opencode/autoinvoke: false\n", head)
        self.assertEqual(os.path.basename(self.SKILL), "govern-repository")

    def test_every_outcome_begins_with_exactly_one_branch_of_step_3(self):
        sys.path.insert(0, os.path.join(self.SKILL, "scripts"))
        from govlib import drift
        text = support.read_text(os.path.join(self.SKILL, "SKILL.md"))
        step = text.split("3. Follow the report's `outcome`")[1].split("\n4. ")[0]
        heads = [re.match(r"((?:`[^`]+`(?:,\s*|\s+or\s+)?)+)", " ".join(bullet.split()))
                 for bullet in re.split(r"\n   - ", step)[1:]]
        branches = [re.findall(r"`([^`]+)`", head.group(1)) if head else [] for head in heads]
        ends = ["no drift", "unverified files", "inactive", "section 6", "carry on"]
        routes = {}
        for mode, present in (("Initialize", False), ("Initialize", True)):
            routes[drift.outcome(mode, {"present": present}, {})] = "carry on"
        for files in (False, True):
            for in_github in (False, True):
                for unread in ([], ["a read"]):
                    for unplaced in ([], ["a ruleset"]):
                        facts = {"in_files": files, "in_github": in_github,
                                 "github": {"unreadable": unread, "unplaced": unplaced}}
                        routes[drift.outcome("Upgrade", {"present": True}, facts)] = "carry on"
                        want = ("carry on" if files else "section 6" if in_github or unread
                                else "inactive" if unplaced else "no drift")
                        routes[drift.outcome("Repair", {"present": True}, facts)] = want
        routes[drift.outcome("Repair", {}, {"in_files": False, "in_github": False,
                     "github": {}, "unverified_files": ["AGENTS.md"]})] = "unverified files"
        for said, want in routes.items():
            matched = [i for i, prefixes in enumerate(branches) if any(said.startswith(p) for p in prefixes)]
            self.assertEqual(len(matched), 1, (said, branches))
            self.assertIn(want, step.split("\n   - ")[1 + matched[0]], said)
        self.assertEqual(len(branches), len(ends))

    def test_every_repair_exit_inspects_and_names_antigravity_files(self):
        text = " ".join(support.read_text(os.path.join(self.SKILL, "SKILL.md")).split())
        step = text.split("3. Follow the report's `outcome`")[1].split(" 4. ")[0]
        for head in ("`no drift`:", "`not proven: the inactive rulesets`:", "`not proven: the unread items` or `a ready owner-script command`"):
            branch = step.split(head)[1].split(" - `")[0]
            self.assertIn("run `<entry> inspect` (read-only)", branch, head)
            self.assertIn("each Antigravity file it lists, left as it is", branch, head)

    def test_writing_leaves_legacy_skills_and_rules_never_quote_a_credential(self):
        text = " ".join(support.read_text(os.path.join(self.SKILL, "SKILL.md")).split())
        writing = text.split("## 5. Writing", 1)[1]
        for rule in (
            "Never invent the review bot list.",
            "For Antigravity files, Repair stops at the listing and Upgrade applies only confirmed changes.",
            "Move the repository's own skills, including those from `_agents/skills/`, to `.agents/skills/`, "
            "with a `.claude/skills/` link.",
            "If a move would overwrite a skill, keep both in place and bring the conflict to habit.",
            "Keep skills under `.agent/skills/` and `_agent/skills/` where they are.",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, writing)
        self.assertEqual(text.count("is never quoted: its text names the credential's type and location instead (`AGENTS.md`, Secrets)"), 2)

    def test_antigravity_aliases_and_personal_folder_use_the_existing_file_checks(self):
        skill = support.read_text(os.path.join(self.SKILL, "SKILL.md"))
        policy = " ".join(Path(self.SKILL, "conditional.md").read_text().split())
        with self.subTest(step="before general rule classification"):
            self.assertIn("Apply Antigravity's personal-folder exclusion before classifying any rule.",
                          skill.split("Sort every rule found in instructions", 1)[0])
            self.assertIn("(conditional.md#antigravity-files-and-rules-manifests)",
                          skill.split("Sort every rule found in instructions", 1)[0])
        confirmation = self.smoke_section("3. The confirmation")
        for mode in ("Upgrade", "Repair with drift"):
            item = confirmation.split("- **" + mode + "**", 1)[1].split("- **", 1)[0]
            self.assertIn("(conditional.md#antigravity-files-and-rules-manifests)", item, mode)
        for rule in (
            "In every step, `_agents/` follows `.agents/` and `_agent/` follows `.agent/`.",
            "If the root `.gemini/config.json` passes, list it with the folder its `personal_customization_dir` "
            "names and propose removing the config.",
            "Throughout the run, keep files inside the named personal folder in place. Exclude them from the "
            "general Rules classification, manifest sorting, removals and skill moves, including every `GEMINI.md` "
            "and any file selected by a `rules.json`. Keep a manifest with such an unexamined entry until habit decides.",
            "At Upgrade to version 6 or later, the verified personal-folder config is also a conflict; "
            "remove it only at habit's confirmation.",
            "At Repair, list each for habit and change nothing.",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, policy)

    def test_a_rules_manifest_carries_the_rules_of_the_files_it_names(self):
        text = " ".join(support.read_text(os.path.join(self.SKILL, "SKILL.md")).split())
        text += " " + " ".join(Path(self.SKILL, "conditional.md").read_text().split())
        gate = ("Apply the reader's byte-identity check to every Antigravity file, including each file a "
                "`rules.json` selects. Name a failing file by location only.")
        fails = ("On failure, name only the location, skip sorting and keep the file until habit decides.")
        for required in (gate, fails,
                         "Sort the rules of every `GEMINI.md`, every `.agents/` `AGENTS.md`, `GEMINI.md` and `rules/` "
                         "file, and every `.agent/` rule that passes as a root `CLAUDE.md`'s, then class the file `removed`.",
                         "For a `rules.json` that passes, list each of its entries for habit, sort the rules of each file "
                         "it selects that passes, and keep such a file when it lies outside `.agents/` and `.agent/`.",
                         "A `rules.json` that fails, or a selected file that fails, keeps the manifest until habit decides.",
                         "Class the manifest `removed` once every entry is accounted for.",
                         "When an entry selects a directory, uses a filter, inherits another manifest, or resolves to a link "
                         "or to no tracked regular file, name it for habit with the rules it leaves unaccounted for, "
                         "and keep the manifest until habit decides on that entry",
                         "each file of the first two groups that passes the check conflicts with the new fixed rule: sort "
                         "its rules and propose its removal, a `rules.json` only once every entry is accounted for; a file "
                         "that fails is named by location only",
                         "At Upgrade, use the reader to sort conflicts in repository-owned content. Run only the reader for this judgment.",
                         "At Repair, use only the reader when listing files",
                         "At Initialize, Upgrade and Repair, read, sort or quote repository text only from `<entry> read -- <path>`",
                         "Use this reader for every file whose text enters the issue, confirmation or a message to "
                         "habit, including commands and runbooks. Use the returned `text`."):
            self.assertIn(required, text)
        # One source decision comes before either discovery path reads rule text, so a rule the `rules/` scan finds
        # while an unread manifest also selects it can only be reported by location when its bytes differ.
        self.assertLess(text.index(gate), text.index("Sort the rules of every `GEMINI.md`"))
        self.assertLess(text.index(fails), text.index("For a `rules.json` that passes"))
        for gone in ("`git ls-files -s`", "`git cat-file blob", "`cmp`", "list for habit any entry that names no tracked file, before proposing the manifest's removal",
                     "`rules/` and `rules.json` file", "only from the Git blob of a tracked regular file",
                     "For a `rules.json`, list each of its entries for habit", "Read the manifest itself the same way",
                     "git diff --quiet HEAD", "the pinned commit", "For a `rules.json`, read the manifest"):
            self.assertNotIn(gone, text)

    def test_writing_waits_for_a_decision_on_each_failing_target(self):
        skill = support.read_text(os.path.join(self.SKILL, "SKILL.md"))
        writing = " ".join(skill.split("## 5. Writing")[1].split())
        preflight = writing.split("3. Render:")[0]
        for required in ("check every existing or tracked path the planned writes can change",
                         "including fixed, mixed and retired targets of the destination version",
                         "in both the inspected checkout and the fresh worktree",
                         "use `<entry> read --worktree <checkout> -- <path>`",
                         "A failure in either checkout holds that operation until habit explicitly approves "
                         "that change to that path",
                         "If habit chooses to keep it, skip the change. If keeping it prevents exact "
                         "comparison from passing, stop before render",
                         "Carry existing text forward only from a passing read in the fresh worktree"):
            self.assertIn(required, preflight)

    def test_temporary_paths_require_unique_allocation_and_preserve_existing_work(self):
        text = support.read_text(os.path.join(self.SKILL, "SKILL.md"))
        self.assertIn("**Temporary paths.**", text)
        allocation = text.split("**Temporary paths.**", 1)[1].split("\n\n", 1)[0]
        for required in ("mktemp -d", "outside the checkout", "unused child path",
                         "Stop and preserve", "only paths this run allocated"):
            self.assertIn(required, allocation)
        for section in (text.split("- **Commands.**", 1)[1].split("- **Actions secrets.**", 1)[0],
                        text.split("## 5. Writing", 1)[1].split("3. Render:", 1)[0],
                        text.split("3. After habit's run", 1)[1]):
            self.assertIn("Temporary paths", section)

    def test_codex_reads_the_skill_as_user_only(self):
        sys.path.insert(0, os.path.join(support.REPO, "machine", "scripts"))
        from machinelib import skills
        with open(os.path.join(self.SKILL, "agents", "openai.yaml"), "rb") as handle:
            self.assertEqual(skills.codex_policy(handle.read()), skills.FALSE)

    def test_the_identity_is_the_directory_hash_and_ignores_bytecode(self):
        code, facts = support.govern(["identity"])
        self.assertEqual(code, 0, facts)
        self.assertRegex(facts["identity"], "^[0-9a-f]{64}$")
        cache = os.path.join(self.SKILL, "scripts", "__pycache__")
        made = not os.path.isdir(cache)
        os.makedirs(cache, exist_ok=True)
        planted = os.path.join(cache, "planted.cpython-39.pyc")
        with open(planted, "w") as handle:
            handle.write("bytecode")
        try:
            code, again = support.govern(["identity"])
        finally:
            os.remove(planted)
            if made:
                os.rmdir(cache)
        self.assertEqual(again["identity"], facts["identity"])


class MendMarkers(support.TempDirCase):
    """Damaged markers become one well-formed block that `render` can fill, keeping the repository's own text."""

    OWNED = "## This repository\n\n- An owned rule the repository wrote.\n"
    NOTES = "## Claude Code notes\n\n- An owned Claude Code note.\n"

    def governed(self, edits):
        store = gs.build_store("released")
        owned = [{"path": "AGENTS.md", "replace": ["## This repository\n", self.OWNED]},
                 {"path": ".claude/CLAUDE.md", "replace": ["## Claude Code notes\n", self.NOTES]}]
        worktree = gs.build_repository(self.tmp, {"repository": {"governed_at": 3, "edits": owned + edits}}, store)
        return worktree, store

    def mend(self, worktree, store):
        return support.govern(["mend-markers", "--worktree", worktree, "--store", store])

    def render_and_compare(self, worktree, store):
        confirmed = self.path("confirmed.json")
        with open(confirmed, "w") as handle:
            json.dump(gs.TALLY_CONFIRMED, handle)
        code, facts = support.govern(["render", "--store", store, "--version", "3", "--dest", worktree,
                                      "--repository", "Habit130/tally", "--default-branch", "main", "--confirmed", confirmed])
        self.assertEqual(code, 0, facts)
        code, facts = support.govern(["compare", "--store", store, "--version", "3", "--worktree", worktree])
        self.assertEqual((code, facts["differences"]), (0, []), facts)

    def after_end(self, worktree, path):
        return support.read_text(os.path.join(worktree, *path.split("/"))).split("<!-- governance:end -->\n")[1]

    def test_intact_text_gets_its_markers_back(self):
        worktree, store = self.governed([{"path": "AGENTS.md", "replace": ["<!-- governance:end -->\n", ""]}])
        owned = self.after_end_of(worktree)
        code, facts = self.mend(worktree, store)
        self.assertEqual(code, 0, facts)
        self.assertEqual([(m["path"], m["repair"], m["dropped"]) for m in facts["mended"]],
                         [("AGENTS.md", "restore the markers", [])])
        self.render_and_compare(worktree, store)
        self.assertEqual(self.after_end(worktree, "AGENTS.md"), owned)

    def after_end_of(self, worktree):
        """AGENTS.md's text after the governance text, with its end marker gone."""
        text = support.read_text(os.path.join(worktree, "AGENTS.md"))
        return text[text.index("\n" + self.OWNED):]

    def test_duplicated_markers_around_intact_text_are_restored(self):
        worktree, store = self.governed([{"path": "AGENTS.md", "replace": ["# AGENTS.md\n", "<!-- governance:end -->\n# AGENTS.md\n"]}])
        code, facts = self.mend(worktree, store)
        self.assertEqual(code, 0, facts)
        self.assertEqual([m["repair"] for m in facts["mended"]], ["restore the markers"])
        self.render_and_compare(worktree, store)
        self.assertTrue(self.after_end(worktree, "AGENTS.md").startswith("\n" + self.OWNED))

    def test_edited_text_without_its_end_marker_is_rebuilt_and_the_owned_part_kept(self):
        worktree, store = self.governed([{"path": "AGENTS.md", "replace": ["<!-- governance:end -->\n", ""]},
                                         {"path": "AGENTS.md", "replace": ["# AGENTS.md\n", "# AGENTS.md (edited)\n"]}])
        owned = self.after_end_of(worktree)
        code, facts = self.mend(worktree, store)
        self.assertEqual(code, 0, facts)
        self.assertEqual([(m["path"], m["repair"], m["dropped"]) for m in facts["mended"]],
                         [("AGENTS.md", "rebuild as at Initialize", ["# AGENTS.md (edited)"])])
        self.render_and_compare(worktree, store)
        self.assertNotIn("(edited)", support.read_text(os.path.join(worktree, "AGENTS.md")))
        self.assertEqual(self.after_end(worktree, "AGENTS.md"), owned)

    def test_edited_text_without_its_begin_marker_is_rebuilt_and_the_owned_part_kept(self):
        worktree, store = self.governed([{"path": ".claude/CLAUDE.md", "replace": ["<!-- governance:begin v3 -->\n", ""]},
                                         {"path": ".claude/CLAUDE.md", "replace": ["@../AGENTS.md", "@../AGENTS.md (edited)"]}])
        code, facts = self.mend(worktree, store)
        self.assertEqual(code, 0, facts)
        self.assertEqual([(m["path"], m["repair"]) for m in facts["mended"]], [(".claude/CLAUDE.md", "rebuild as at Initialize")])
        self.render_and_compare(worktree, store)
        self.assertNotIn("(edited)", support.read_text(os.path.join(worktree, ".claude", "CLAUDE.md")))
        self.assertTrue(self.after_end(worktree, ".claude/CLAUDE.md").startswith("\n" + self.NOTES))

    def test_an_owned_introduction_without_a_begin_marker_is_a_refusal_that_writes_nothing(self):
        worktree, store = self.governed([{"path": "AGENTS.md", "replace": ["<!-- governance:begin v3 -->\n", "Our intro.\n"]},
                                         {"path": "AGENTS.md", "replace": ["# AGENTS.md\n", "# AGENTS.md (edited)\n"]}])
        before = gs.tree_snapshot(worktree)
        code, facts = self.mend(worktree, store)
        self.assertEqual(code, 2, facts)
        self.assertIn("begin marker", facts["error"])
        self.assertEqual(gs.tree_snapshot(worktree), before)

    def test_a_rebuild_leaves_no_stray_marker_in_the_owned_part(self):
        worktree, store = self.governed([{"path": "AGENTS.md", "replace": ["<!-- governance:end -->\n", ""]},
                                         {"path": "AGENTS.md", "replace": ["# AGENTS.md\n", "# AGENTS.md (edited)\n"]},
                                         {"path": "AGENTS.md", "replace": [self.OWNED, self.OWNED + "<!-- governance:begin v3 -->\n"]}])
        code, facts = self.mend(worktree, store)
        self.assertEqual(code, 0, facts)
        self.assertEqual([m["repair"] for m in facts["mended"]], ["rebuild as at Initialize"])
        self.render_and_compare(worktree, store)
        self.assertTrue(self.after_end(worktree, "AGENTS.md").startswith("\n" + self.OWNED))

    def test_a_symlinked_parent_is_refused_before_anything_is_written(self):
        worktree, store = self.governed([{"path": ".claude/CLAUDE.md", "replace": ["<!-- governance:end -->\n", ""]}])
        outside = self.path("outside")
        os.rename(os.path.join(worktree, ".claude"), outside)
        os.symlink(outside, os.path.join(worktree, ".claude"))
        with open(os.path.join(worktree, "AGENTS.md")) as handle:
            agents = handle.read()
        with open(os.path.join(worktree, "AGENTS.md"), "w") as handle:
            handle.write(agents.replace("<!-- governance:end -->\n", ""))
        before = (gs.tree_snapshot(worktree), support.read_text(os.path.join(outside, "CLAUDE.md")))
        code, facts = self.mend(worktree, store)
        self.assertEqual(code, 2, facts)
        self.assertIn("symlink", facts["error"])
        self.assertEqual((gs.tree_snapshot(worktree), support.read_text(os.path.join(outside, "CLAUDE.md"))), before)

    def test_owned_text_that_cant_be_told_apart_is_a_refusal_that_writes_nothing(self):
        worktree, store = self.governed([{"path": "AGENTS.md", "replace": ["<!-- governance:end -->\n", ""]},
                                         {"path": "AGENTS.md", "replace": ["# AGENTS.md\n", "# AGENTS.md (edited)\n"]},
                                         {"path": "AGENTS.md", "replace": ["## This repository\n", "## Ours\n"]}])
        before = gs.tree_snapshot(worktree)
        code, facts = self.mend(worktree, store)
        self.assertEqual(code, 2, facts)
        self.assertIn("AGENTS.md", facts["error"])
        self.assertEqual(gs.tree_snapshot(worktree), before)

    def test_well_formed_markers_are_left_alone(self):
        worktree, store = self.governed([])
        before = gs.tree_snapshot(worktree)
        self.assertEqual(self.mend(worktree, store), (0, {"ok": True, "version": 3, "mended": []}))
        self.assertEqual(gs.tree_snapshot(worktree), before)


class ScenarioSettings(support.TempDirCase):
    def test_the_runners_repository_setting_names_a_local_origin(self):
        worktree = support.init_repo(self.path("r"))
        support.git(worktree, "remote", "add", "origin", self.path("bare.git"))
        self.assertIn("isn't a GitHub repository", self.compare(worktree, {})["error"])
        facts = self.compare(worktree, {"GOVERN_SCENARIO_REPOSITORY": "Habit130/tally"})
        self.assertEqual(facts.get("repository"), "Habit130/tally", facts)

    def compare(self, worktree, extra):
        env = dict(os.environ, **extra)
        env.pop("GOVERN_SCENARIO_REPOSITORY", None) if not extra else None
        result = subprocess.run([sys.executable, support.GOVERN, "compare", "--worktree", worktree, "--default-branch", "main",
                                 "--store", gs.build_store("released")],
                                env=env, stdout=subprocess.PIPE, universal_newlines=True)
        return json.loads(result.stdout)


class HarnessProbes(unittest.TestCase):
    """Each harness's shell, as probed by name, is judged as #44 §6 and ADR 0013 require."""

    def test_only_claude_code_and_opencode_pass_and_every_antigravity_shell_is_refused(self):
        from govlib import harness

        with open(os.path.join(support.FIXTURES, "generator", "harness-probes.json")) as handle:
            probes = json.load(handle)["harnesses"]
        self.assertEqual(sorted(probes), ["Antigravity CLI", "Antigravity app", "Claude Code", "OpenCode", "deepseekharness", "the Codex harness"])
        for name, probe in sorted(probes.items()):
            judged = harness.judge(dict((variable, "set") for variable in probe["names"]))
            self.assertEqual(judged["passed"], probe["passes"], (name, judged))
            self.assertEqual(judged["harness"], probe.get("judged_as", name), judged)


class DriftTarget(unittest.TestCase):
    """Drift's #41 §7 target is the spec's, as `tests/target_state.py` writes it, not the owner script's."""

    def test_each_ruleset_matches_the_spec_for_any_confirmed_checks(self):
        from govlib import target

        for checks in ([], ["test"], ["lint", "governance-gate", "build"]):
            for name in ("Gate", "Merge", "History"):
                self.assertEqual(target.ruleset(name, checks), target_ruleset(name, checks), (name, checks))
                self.assertEqual(target.ruleset_differences(target_ruleset(name, checks), name, checks), [])

    def test_the_settings_match_the_spec(self):
        from govlib import target

        self.assertEqual(target.SETTINGS, TARGET_SETTINGS)

    def test_the_agent_accounts_view_of_a_gate_in_place_is_no_drift(self):
        from govlib import target

        with open(os.path.join(support.FIXTURES, "generator", "agent-view-gate-ruleset.json")) as handle:
            recorded = json.load(handle)
        self.assertEqual(target.ruleset_differences(recorded["ruleset"], "Gate", recorded["checks"]), [])
        self.assertNotEqual(target.ruleset_differences(recorded["ruleset"], "Gate", []), [])


class Checklist(support.TempDirCase):
    def test_a_missing_collaborator_gets_habits_ready_invite_command(self):
        run = gs.run_case(self.tmp, gs.load_case("missing-collaborator"))
        facts = run["results"]["preconditions"][1]
        invite = [step for step in facts["checklist"] if step["step"] == "invite"]
        self.assertEqual(
            [step.get("command") for step in invite],
            ["ghm api --method PUT repos/Habit130/tally/collaborators/Habit098 -f permission=push"],
        )


if __name__ == "__main__":
    unittest.main()


class ReviewBotsPrecondition(unittest.TestCase):
    """#148: the review-bots item names the installed version's supported bots."""

    def item(self, manifest, private=False):
        from govlib import preconditions
        run = preconditions.Run()
        preconditions.review_bots_item(run, manifest, "Habit130/tally", private)
        return run.items, run.checklist

    def test_version_three_names_the_codex_review_bot_and_copilot_and_no_bugbot(self):
        items, checklist = self.item({"review_bots": ["codex", "copilot"]}, private=True)
        self.assertEqual(items, [{"item": "review bots", "status": "habit", "detail":
                                  "the agent can't read the Codex review bot's or Copilot code review's connection"}])
        (step,) = checklist
        self.assertEqual(step["step"], "review bots")
        self.assertIn("the Codex review bot", step["detail"])
        self.assertIn("Copilot code review", step["detail"])
        self.assertNotIn("Bugbot", step["detail"])
        self.assertTrue(step["detail"].endswith("to Habit130/tally; on a private repository, each one's access to it"))

    def test_version_nine_presents_the_supported_bots_as_optional_extras_needing_no_connection_when_none_is_enabled(self):
        items, checklist = self.item({"version": 9, "review_bots": ["codex", "copilot"]})
        self.assertEqual(items, [{"item": "review bots", "status": "habit", "detail":
                                  "the agent can't read the Codex review bot's or Copilot code review's connection; "
                                  "from version 9 the supported review bots are optional extras, so an empty "
                                  "enabled list needs no connection"}])
        (step,) = checklist
        self.assertEqual(step["step"], "review bots")
        self.assertIn("connect only the review bots habit enables at Initialize", step["detail"])
        self.assertIn("the Codex review bot (its connector's repository list)", step["detail"])
        self.assertIn("Copilot code review (offered as a PR reviewer by habit's Copilot plan)", step["detail"])
        self.assertTrue(step["detail"].endswith("to Habit130/tally; enabling none needs no connection"))
        self.assertNotIn("Bugbot", step["detail"])

    def test_version_nine_naming_no_supported_bots_needs_no_connection_step_at_all(self):
        for manifest in ({"version": 9}, {"version": 9, "review_bots": []}):
            with self.subTest(manifest=manifest):
                items, checklist = self.item(manifest)
                self.assertEqual(items, [{"item": "review bots", "status": "pass", "detail":
                                          "from version 9 review bots are optional extras and this version "
                                          "names no supported bots, so no bot needs connecting"}])
                self.assertEqual(checklist, [])

    def test_version_eight_keeps_requiring_the_supported_bots_connections(self):
        items, checklist = self.item({"version": 8, "review_bots": ["codex", "copilot"]})
        self.assertEqual(items[0]["detail"],
                         "the agent can't read the Codex review bot's or Copilot code review's connection")
        self.assertTrue(checklist[0]["detail"].startswith("connect the Codex review bot"))

    def test_a_version_without_review_bots_keeps_bugbot_and_the_codex_review_bot(self):
        items, checklist = self.item({"version": 2})
        self.assertEqual(items[0]["detail"], "the agent can't read Bugbot's or the Codex review bot's connection")
        self.assertEqual(checklist[0]["detail"],
                         "connect Bugbot (the Cursor GitHub App's repository access) and the Codex review bot "
                         "(its connector's repository list) to Habit130/tally")
