"""Run the summary writer's read-only recheck in a rendered repository (#296, #334)."""

import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import draft_counterparts
import support
from materialized_version_support import VersionThreeRendered, summary_section
from standins import environment

GATE_WORKFLOW = ".github/workflows/governance-gate.yml"


def check_suite(head, event="pull_request_target", path=GATE_WORKFLOW, app=15368, workflow="W_gate", suite=1):
    """GitHub's shape for a check run's suite, as read on PR #348's gate runs."""
    return {"databaseId": suite, "app": {"databaseId": app}, "commit": {"oid": head},
            "workflowRun": {"event": event, "file": {"path": path}, "workflow": {"id": workflow}}}


class HandoffCase(VersionThreeRendered):
    repository = "Habit130/tally"
    script = ".github/governance/handoff_recheck.py"

    def setUp(self):
        super().setUp()
        support.init_repo(self.dest)
        support.git(self.dest, "add", ".")
        support.git(self.dest, "commit", "-qm", "Adopt policy")
        self.base = support.git(self.dest, "rev-parse", "HEAD").strip()
        support.git(self.dest, "checkout", "-qb", "topic")
        support.write_tree(self.dest, {"notes.txt": "Edited\n"})
        support.git(self.dest, "add", ".")
        support.git(self.dest, "commit", "-qm", "Edit notes")
        self.head = support.git(self.dest, "rev-parse", "HEAD").strip()
        support.git(self.dest, "checkout", "-q", "main")
        self.recording = self.path("reads.json")
        self.remote = {"id": 123, "full_name": self.repository, "default_branch": "main",
                       "owner": {"login": "Habit130"}}
        fixture = Path(support.FIXTURES, "generator", "v6-handoff-recheck.json")
        self.fixture = json.loads(fixture.read_text())
        self.checks_oid = self.head
        self.checks = self.fixture["checks"]
        self.pull = dict(self.fixture["pull"], base={"ref": "main", "repo": dict(self.remote)},
                         head={"sha": self.head})
        self.association = None
        self.tip = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.base}}

    def native_records(self, number=17):
        prefix = "repos/" + self.repository + "/actions/"
        listing = prefix + "workflows/governance-gate.yml/runs?event=pull_request_target&head_sha=" + self.head + "&per_page=100&page=1"
        run = {"id": 51, "run_attempt": 1, "run_number": 12, "check_suite_id": 66, "display_title": f"Gate PR {number}", "path": GATE_WORKFLOW,
               "event": "pull_request_target", "head_sha": self.head, "status": "completed", "conclusion": "success"}
        job = {"id": 68, "run_id": 51, "run_attempt": 1, "node_id": "WorkflowJob_fixture", "head_sha": self.head,
               "check_run_url": "https://api.github.com/repos/" + self.repository + "/check-runs/91",
               "name": "governance-gate", "status": "completed", "conclusion": "success"}

        def digest(data):
            return hashlib.sha256(json.dumps(data).encode("ascii")).hexdigest()
        policy = support.git(self.dest, "rev-parse", "HEAD:" + GATE_WORKFLOW, "HEAD:.github/governance/gate.py",
                             "HEAD:.github/governance/record.yml").splitlines()
        metadata = digest(["Habit130", self.pull["user"]["login"], self.pull["body"] or ""])
        proof = digest([self.repository.lower(), number, "main", self.head, metadata, policy, 51, 1])
        return [
            {"args": ["api", listing], "stdout": json.dumps({"total_count": 1, "workflow_runs": [run]})},
            {"args": ["api", prefix + "runs/51/attempts/1/jobs?per_page=100"],
             "stdout": json.dumps({"total_count": 1, "jobs": [job]})},
            {"args": ["api", "--allow-escape-sequences", prefix + "jobs/68/logs"],
             "stdout": "2026-12-04T11:46:41.9535930Z Gate receipt " + proof + "\n"},
            {"args": ["api", "repos/" + self.repository + "/check-runs/91"],
             "stdout": json.dumps({"id": 91, "node_id": "CR_native", "check_suite": {"id": 66},
                                   "name": "governance-gate", "status": "completed", "conclusion": "success",
                                   "head_sha": self.head})},
        ]

    def run_helper(self, mode="judge", receipt="", number=17, last_pull=None, check_pages=None, native=None):
        prefix = "repos/" + self.repository
        reads = [
            (["api", prefix], self.remote),
            (["api", prefix + "/git/ref/heads/main"], self.tip),
            (["api", prefix + "/pulls/" + str(number)], self.pull),
        ]
        if self.association:
            original, response = self.association
            reads.append((["api", prefix + "/commits/" + original + "/pulls?per_page=100"], response))
        calls = [{"args": args, "stdout": json.dumps(value)} for args, value in reads]
        query_args = ["api", "graphql", "--paginate", "--slurp", "-f", "owner=Habit130", "-f",
                      "repo=tally", "-f", "head=" + self.head, "-F", "pr=" + str(number), "-f"]
        if self.checks is None:
            pages = None
        else:
            nodes = []
            for row in self.checks:
                if row["name"] == "governance-gate":
                    nodes.append(dict(id="CR_native", name=row["name"], isRequired=True, status="COMPLETED",
                                      conclusion=row["state"], completedAt="2026-05-01T00:01:00Z", startedAt="2026-05-01T00:00:00Z",
                                      checkSuite=check_suite(self.head)))
                else:
                    nodes.append(dict(row, isRequired=True, createdAt="2026-05-01T00:00:00Z"))
            contexts = {"pageInfo": {"hasNextPage": False}, "nodes": nodes}
            commit = {"oid": self.checks_oid, "statusCheckRollup": {"contexts": contexts}}
            pages = [{"data": {"repository": {"object": commit}}}]
        if check_pages is not None:
            pages = check_pages
        calls.append({"accepts": query_args, "stdout": json.dumps(pages)})
        if last_pull is not None:
            calls[2]["once"] = True
            calls.append({"args": reads[2][0], "stdout": json.dumps(last_pull)})
        if self.VERSION >= 7 and self.pull and self.pull.get("user", {}).get("login"):
            calls.extend(self.native_records(number) if native is None else native)
        with open(self.recording, "w") as handle:
            json.dump({"tool": "gh", "calls": calls}, handle)
        scratch = tempfile.mkdtemp(dir=self.tmp)
        env = environment.environment(scratch, self.recording, base=support.isolated_env())
        result = subprocess.run([sys.executable, self.script, mode, str(number), self.head],
                                cwd=self.dest, env=env, input=receipt, capture_output=True, text=True)
        for call in environment.read_log(scratch):
            args = call["args"]
            if args[:-1] == query_args:
                self.assertTrue(args[-1].startswith("query=query("))
                self.assertNotIn("mutation", args[-1])
                self.assertIn("object(oid:$head)", args[-1])
                self.assertIn("isRequired(pullRequestNumber:$pr)", args[-1])
            else:
                self.assertIn(args, [call["args"] for call in calls if "args" in call])
        return result


class VersionSixHandoffRecheck(HandoffCase):
    VERSION = 6

    def test_stable_judgment_identifies_the_remote_pr_and_policy(self):
        result = self.run_helper()
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        for key, value in {"repository": self.repository, "pr": 17, "target": "main",
                           "base": self.base, "head": self.head, "outcome": "pass"}.items():
            self.assertEqual(receipt[key], value)
        self.assertRegex(receipt["metadata"], r"^[0-9a-f]{64}$")
        self.assertNotIn(self.pull["body"], result.stdout)

    def test_confirmation_compares_the_pr_and_requires_all_checks(self):
        receipt = self.run_helper().stdout
        confirmed = self.run_helper("confirm", receipt)
        self.assertEqual(confirmed.returncode, 0, confirmed.stderr)
        self.assertEqual(confirmed.stdout, receipt)
        for rows in (self.checks[:1], self.checks[1:],
                     [self.checks[0], {"name": "test", "state": "FAILURE"}], None):
            with self.subTest(checks=rows):
                self.checks = rows
                held = self.run_helper("confirm", receipt)
                self.assertNotEqual(held.returncode, 0)
                self.assertIn("check", held.stderr.lower())
        self.checks = self.fixture["checks"]
        self.assertEqual(self.run_helper("confirm", receipt).returncode, 0)

    def test_shared_head_metadata_state_and_target_changes_hold_the_receipt(self):
        receipt = self.run_helper().stdout
        original = copy.deepcopy(self.pull)
        for field, value in self.fixture["changed_pr"]:
            with self.subTest(field=field, value=value):
                self.pull = copy.deepcopy(original)
                parent = self.pull
                keys = field.split(".")
                for key in keys[:-1]:
                    parent = parent[key]
                parent[keys[-1]] = value
                self.assertNotEqual(self.run_helper("confirm", receipt).returncode, 0)
        self.pull = dict(original, number=18)
        self.assertNotEqual(self.run_helper("confirm", receipt, number=18).returncode, 0)
        fresh = self.run_helper(number=18)
        self.assertEqual(fresh.returncode, 0, fresh.stderr)
        self.assertEqual(self.run_helper("confirm", fresh.stdout, number=18).returncode, 0)

    def test_moved_policy_judges_the_same_pr_against_its_new_floor(self):
        previous = self.run_helper()
        self.assertEqual(previous.returncode, 0, previous.stderr)
        path = Path(self.dest, ".github/governance/record.yml")
        path.write_text(path.read_text().replace("confirmed:\n  sensitive_paths:",
                        'confirmed:\n  sensitive_paths:\n    - pattern: "notes.txt"\n      floor: high'))
        support.git(self.dest, "commit", "-qam", "Raise the notes floor")
        self.tip["object"]["sha"] = support.git(self.dest, "rev-parse", "HEAD").strip()
        held = self.run_helper("confirm", previous.stdout)
        self.assertNotEqual(held.returncode, 0)
        self.assertIn("high floor", held.stderr)
        self.assertEqual(json.loads(held.stdout)["outcome"], "fail")
        self.pull["body"] = "Risk: high — notes now have a high floor"
        self.assertNotEqual(self.run_helper("confirm", previous.stdout).returncode, 0)
        new = self.run_helper()
        self.assertEqual(new.returncode, 0, new.stderr)
        self.assertEqual(self.run_helper("confirm", new.stdout).returncode, 0)

    def test_unreadable_evidence_or_unverified_checkout_holds_handoff(self):
        receipt = self.run_helper().stdout
        for incomplete in ("", "unreadable", '{"outcome":"pass"}'):
            self.assertNotEqual(self.run_helper("confirm", incomplete).returncode, 0)
        self.tip["object"]["sha"] = self.head
        self.assertNotEqual(self.run_helper().returncode, 0)
        self.tip["object"]["sha"] = self.base
        pull = self.pull
        self.pull = None
        self.assertNotEqual(self.run_helper("confirm", receipt).returncode, 0)
        self.pull = pull
        support.write_tree(self.dest, {"local.txt": "untracked"})
        self.assertNotEqual(self.run_helper().returncode, 0)

    def test_summary_writer_routes_affected_uncertain_unaffected_and_initialize(self):
        review = self.text("docs/agents/review.md")
        section = review.split("### The merge handoff", 1)[1]
        for phrase in ("remained open across an Upgrade", "policy the gate reads",
                       "applicability is uncertain", "unaffected PR", "Initialize",
                       "policy already adopted on its base", "git ls-remote", self.script + " judge",
                       self.script + " confirm", "Merge summary", "required checks", "after the comparison"):
            self.assertIn(phrase, " ".join(section.split()))

    def test_writer_runs_the_documented_blocks_in_separate_shells(self):
        expected = self.run_helper()
        self.assertEqual(expected.returncode, 0, expected.stderr)
        target = summary_section(self.VERSION, "The merge handoff")
        section = target.read(self.text(target.path))
        judge, confirm = re.findall(r"```sh\n(.*?)\n```", section, re.S)
        env = environment.environment(self.path("shell-reads"), self.recording, base=support.isolated_env())
        env.update(TMPDIR=self.tmp, GIT_ALLOW_PROTOCOL="file", GIT_CONFIG_COUNT="1",
                   GIT_CONFIG_KEY_0="url.%s.insteadOf" % Path(self.dest).as_uri(),
                   GIT_CONFIG_VALUE_0="https://github.com/Habit130/tally.git")

        def shell(block):
            block = block.replace("<pr-number>", "17").replace("<reviewed-head>", self.head)
            return subprocess.run(["/bin/sh", "-c", block], cwd=self.tmp, env=env, capture_output=True, text=True)

        judged = shell(judge)
        self.assertEqual(judged.returncode, 0, judged.stderr)
        clone, receipt = judged.stdout.splitlines()
        self.assertTrue(Path(clone).is_absolute())
        self.assertEqual(receipt, expected.stdout.strip())
        confirmed = shell(confirm.replace("<clone-path>", clone))
        self.assertEqual(confirmed.returncode, 0, confirmed.stderr)
        self.assertEqual(confirmed.stdout, expected.stdout)
        self.assertIn("verbatim in the English PR Merge summary", " ".join(section.split()))
        self.assertIn("Chinese terminal copy reports the outcome in plain words", " ".join(section.split()))

    def test_change_during_the_last_comparison_withholds_confirmation(self):
        receipt = self.run_helper().stdout
        held = self.run_helper("confirm", receipt, last_pull=dict(self.pull, body="Risk: low — new text"))
        self.assertNotEqual(held.returncode, 0)
        self.assertEqual(held.stdout, "")
        self.assertIn("changed", held.stderr)

    def test_fresh_default_clone_fetches_pr_objects_without_checking_out_the_pr(self):
        origin = self.dest
        self.dest = self.path("clean-default")
        support.git(self.tmp, "clone", "-q", "--no-local", "--single-branch", origin, self.dest)
        missing = subprocess.run(["git", "cat-file", "-e", self.head], cwd=self.dest,
                                 env=support.isolated_env(), capture_output=True)
        self.assertNotEqual(missing.returncode, 0)
        judged = self.run_helper()
        self.assertEqual(judged.returncode, 0, judged.stderr)
        self.assertEqual(support.git(self.dest, "rev-parse", "HEAD").strip(), self.base)
        self.assertEqual(support.git(self.dest, "status", "--porcelain"), "")

    def test_other_commits_green_checks_cannot_fill_the_reviewed_heads_requirements(self):
        receipt = self.run_helper().stdout
        self.checks_oid = self.base
        held = self.run_helper("confirm", receipt)
        self.assertNotEqual(held.returncode, 0)
        self.assertIn("commit", held.stderr)

    def test_receipt_names_the_gate_revert_classification(self):
        receipt = json.loads(self.run_helper().stdout)
        self.assertIs(receipt["pure_revert"], False)

    def test_pure_revert_receipt_requires_the_same_readable_association(self):
        support.write_tree(self.dest, {"changed.txt": "change to revert"})
        support.git(self.dest, "add", ".")
        support.git(self.dest, "commit", "-qm", "Change")
        original = support.git(self.dest, "rev-parse", "HEAD").strip()
        self.tip["object"]["sha"] = original
        support.git(self.dest, "checkout", "-qb", "undo")
        support.git(self.dest, "revert", "--no-edit", original)
        self.head = self.checks_oid = support.git(self.dest, "rev-parse", "HEAD").strip()
        support.git(self.dest, "checkout", "-q", "main")
        self.pull.update(head={"sha": self.head}, body="Risk: low — revert notes\nReverts: " + original)
        self.association = original, [{"merged_at": "2026-05-01T00:00:00Z", "base": {"ref": "main"},
                                      "merge_commit_sha": original}]
        receipt = self.run_helper().stdout
        self.assertIs(json.loads(receipt)["pure_revert"], True)
        self.association = original, []
        self.assertNotEqual(self.run_helper("confirm", receipt).returncode, 0)
        self.association = original, None
        self.assertNotEqual(self.run_helper().returncode, 0)

    def test_paginated_same_head_rerun_replaces_its_failure_and_keeps_other_producers(self):
        receipt = self.run_helper().stdout

        def check(name, run_id, success, app):
            suite = check_suite(self.head, app=app) if name == "governance-gate" else check_suite(
                self.head, event="pull_request", path=".github/workflows/ci.yml", app=app, workflow="W_ci")
            return self.check_run(name, run_id, success, suite)

        page = self.page

        pages = [page([check("governance-gate", 1, True, 15368), check("test", 5, False, 7)], True),
                 page([check("test", 6, True, 7)], False)]
        self.assertEqual(self.run_helper("confirm", receipt, check_pages=pages).returncode, 0)
        self.assertNotEqual(self.run_helper("confirm", receipt, check_pages=pages[:1]).returncode, 0)
        pages[1]["data"]["repository"]["object"]["statusCheckRollup"]["contexts"]["nodes"].append(
            check("test", 7, False, 8))
        self.assertNotEqual(self.run_helper("confirm", receipt, check_pages=pages).returncode, 0)

        earlier_start = check("test", 1, False, 7)
        earlier_start["completedAt"] = "2026-05-01T00:02:00Z"
        pages = [page([check("governance-gate", 1, True, 15368), earlier_start, check("test", 6, True, 7)], False)]
        self.assertNotEqual(self.run_helper("confirm", receipt, check_pages=pages).returncode, 0)
        earlier_start.update(status="IN_PROGRESS", conclusion=None, completedAt=None)
        self.assertNotEqual(self.run_helper("confirm", receipt, check_pages=pages).returncode, 0)

    def check_run(self, name, run_id, success, suite):
        return {"id": "CR_native", "name": name, "isRequired": True, "status": "COMPLETED",
                "conclusion": "SUCCESS" if success else "FAILURE", "startedAt": "2026-05-01T00:00:%02dZ" % run_id,
                "completedAt": "2026-05-01T00:01:%02dZ" % run_id, "checkSuite": suite}

    def page(self, nodes, more=False):
        contexts = {"nodes": nodes, "pageInfo": {"hasNextPage": more}}
        commit = {"oid": self.head, "statusCheckRollup": {"contexts": contexts}}
        return {"data": {"repository": {"object": commit}}}

    def test_gate_success_counts_only_from_the_default_branch_gate_workflow(self):
        """#349: a same-name success from any other producer leaves the gate requirement unmet."""
        receipt = self.run_helper().stdout
        test = self.check_run("test", 9, True, check_suite(
            self.head, event="pull_request", path=".github/workflows/ci.yml", workflow="W_ci"))
        designated = check_suite(self.head)
        strays = {
            "no workflow run": dict(designated, workflowRun=None),
            "a PR-run copy of the gate file": check_suite(self.head, event="pull_request"),
            "another workflow file": check_suite(self.head, path=".github/workflows/other.yml", workflow="W_other"),
            "another commit's suite": check_suite(self.base),
            "another app": check_suite(self.head, app=99),
        }
        for label, suite in strays.items():
            with self.subTest(stray=label):
                pages = [self.page([self.check_run("governance-gate", 1, True, suite), test])]
                held = self.run_helper("confirm", receipt, check_pages=pages)
                self.assertNotEqual(held.returncode, 0)
                self.assertIn("missing required check: governance-gate", held.stderr)
                pages = [self.page([self.check_run("governance-gate", 1, True, suite),
                                    self.check_run("governance-gate", 2, True, designated), test])]
                passed = self.run_helper("confirm", receipt, check_pages=pages)
                self.assertEqual(passed.returncode, 0, passed.stderr)
        stray = self.check_run("governance-gate", 3, False, check_suite(self.head, event="pull_request"))
        pages = [self.page([stray, self.check_run("governance-gate", 2, True, designated), test])]
        held = self.run_helper("confirm", receipt, check_pages=pages)
        self.assertNotEqual(held.returncode, 0)
        self.assertIn("required check unsuccessful: governance-gate", held.stderr)

    def test_a_later_gate_run_in_a_new_suite_replaces_its_earlier_failure(self):
        """A body edit runs the gate again, possibly in a new check suite."""
        receipt = self.run_helper().stdout
        test = self.check_run("test", 9, True, check_suite(
            self.head, event="pull_request", path=".github/workflows/ci.yml", workflow="W_ci"))
        failed = self.check_run("governance-gate", 1, False, check_suite(self.head, suite=1))
        rerun = self.check_run("governance-gate", 2, True, check_suite(self.head, suite=2))
        confirmed = self.run_helper("confirm", receipt, check_pages=[self.page([failed, rerun, test])])
        self.assertEqual(confirmed.returncode, 0, confirmed.stderr)
        held = self.run_helper("confirm", receipt, check_pages=[self.page([failed, test])])
        self.assertNotEqual(held.returncode, 0)


class VersionSevenGateReceipt(HandoffCase):
    VERSION = 7

    def test_only_the_latest_completed_native_job_can_attest_the_current_pr(self):
        prior = self.native_records()
        receipt = self.run_helper().stdout
        passed = self.run_helper("confirm", receipt, native=prior)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        for state, conclusion in (("queued", None), ("in_progress", None), ("completed", "failure"),
                                  ("completed", "cancelled")):
            with self.subTest(state=state, conclusion=conclusion):
                calls = copy.deepcopy(prior)
                rows = json.loads(calls[0]["stdout"])["workflow_runs"]
                rows.append(dict(rows[0], id=52, run_number=13, status=state, conclusion=conclusion))
                calls[0]["stdout"] = json.dumps({"total_count": 2, "workflow_runs": rows})
                self.assertNotEqual(self.run_helper("confirm", receipt, native=calls).returncode, 0)
        self.pull["body"] += "\nA later edit on the same head."
        current = self.run_helper().stdout
        self.assertNotEqual(self.run_helper("confirm", current, native=prior).returncode, 0)

    def test_other_pr_attempt_job_and_unreadable_or_ambiguous_proof_hold_handoff(self):
        receipt = self.run_helper().stdout
        for index, field, value in ((0, "display_title", "Gate PR 18"), (0, "head_sha", self.base),
                                    (0, "path", ".github/workflows/ci.yml"), (0, "event", "pull_request"),
                                    (1, "check_run_url", "https://api.github.com/repos/another/repo/check-runs/91"), (1, "run_id", 52), (1, "run_attempt", 2),
                                    (1, "head_sha", self.base), (1, "conclusion", "failure")):
            with self.subTest(field=field, value=value):
                calls = self.native_records()
                data = json.loads(calls[index]["stdout"])
                data["jobs" if index else "workflow_runs"][0][field] = value
                calls[index]["stdout"] = json.dumps(data)
                self.assertNotEqual(self.run_helper("confirm", receipt, native=calls).returncode, 0)
        for field, value in (("id", 23), ("node_id", "other"), ("check_suite", {"id": 77}),
                             ("head_sha", self.base)):
            calls = self.native_records()
            calls[3]["stdout"] = json.dumps(dict(json.loads(calls[3]["stdout"]), **{field: value}))
            self.assertNotEqual(self.run_helper("confirm", receipt, native=calls).returncode, 0)
        for log in ("", "duplicate"):
            calls = self.native_records()
            calls[2]["stdout"] = calls[2]["stdout"] * 2 if log else ""
            self.assertNotEqual(self.run_helper("confirm", receipt, native=calls).returncode, 0)

    def test_replacement_arriving_during_confirmation_holds_the_handoff(self):
        receipt = self.run_helper().stdout
        calls = self.native_records()
        calls[0]["once"] = True
        replacement = json.loads(calls[0]["stdout"])
        replacement["workflow_runs"][0].update(run_attempt=2, status="in_progress", conclusion=None)
        calls.append({"args": calls[0]["args"], "stdout": json.dumps(replacement)})
        held = self.run_helper("confirm", receipt, native=calls)
        self.assertNotEqual(held.returncode, 0)
        self.assertIn("latest gate", held.stderr)

    def test_another_pr_on_this_head_cannot_replace_the_named_prs_latest_run(self):
        receipt = self.run_helper().stdout
        calls = self.native_records()
        listing = json.loads(calls[0]["stdout"])
        row, = listing["workflow_runs"]
        listing["workflow_runs"].append(dict(row, id=53, run_number=14, display_title="Gate PR 18"))
        listing["total_count"] = 2
        calls[0]["stdout"] = json.dumps(listing)
        self.assertEqual(self.run_helper("confirm", receipt, native=calls).returncode, 0)

    def native_judgment(self, event_head):
        event = self.path("gate-event.json")
        Path(event).write_text(json.dumps({"pull_request": {"number": 17, "head": {"sha": event_head}},
                                           "repository": self.remote}))
        scratch = tempfile.mkdtemp(dir=self.tmp)
        Path(self.recording).write_text(json.dumps({"tool": "gh", "calls": [
            {"args": ["api", "repos/" + self.repository + "/pulls/17"], "stdout": json.dumps(self.pull)}]}))
        env = environment.environment(scratch, self.recording, base=support.isolated_env())
        env.update(GITHUB_EVENT_PATH=event, GITHUB_REPOSITORY=self.repository, GITHUB_RUN_ID="51", GITHUB_RUN_ATTEMPT="1")
        result = subprocess.run([sys.executable, ".github/governance/gate.py", "--job-receipt"], cwd=self.dest, env=env,
                                capture_output=True, text=True)
        self.assertTrue(all(row["recorded"] for row in environment.read_log(scratch)))
        return result

    def test_native_job_receipt_identifies_judged_inputs_and_refuses_a_superseded_event(self):
        workflow = self.text(GATE_WORKFLOW)
        self.assertIn('run-name: "Gate PR ${{ github.event.pull_request.number }}"', workflow)
        self.assertNotIn("checks: write", workflow)
        self.assertIn("run: python3 .github/governance/gate.py --job-receipt", workflow)
        passed = self.native_judgment(self.head)
        self.assertEqual(passed.returncode, 0, passed.stderr)
        self.assertIn(self.native_records()[2]["stdout"].split("Z ")[1], passed.stdout)
        changed = self.native_judgment(self.base)
        self.assertNotEqual(changed.returncode, 0)
        self.assertNotIn("Gate receipt ", changed.stdout)


DraftHandoffRecheck = draft_counterparts.draft_class(
    VersionSixHandoffRecheck,
    name="DraftHandoffRecheck",
    exclude=("test_summary_writer_routes_affected_uncertain_unaffected_and_initialize",),
)

DraftGateReceipt = draft_counterparts.draft_class(VersionSevenGateReceipt, name="DraftGateReceipt")
