"""Merge watch (#41 §9): Seam 2, Merge watch's records, plus its workflow and its entry.

Seam 2's input is a recorded `push` or `workflow_run` event, the merged PR, the head's checks,
statuses and comments, the open miss records, and the record; its output is the records to
open. Each case under `tests/fixtures/merge-watch/cases/` holds:

- `event_name` and `event`, the payload trimmed to what Merge watch reads;
- `github`, GitHub's answer for each REST path the script reads, every page joined. A path
  the case doesn't hold can't be read, as when GitHub answers with an error;
- `expected`, each record's title and body, written from `issue-tracker.md`'s format.

The record is `tests/fixtures/merge-watch/record.yml`. The script loads from version 1's
store, beside the gate script it imports. Version 3 cases under `v3/` load its handler
separately and check its records against the version 3 tracker format. A version 3 case may
also hold `not_found`, the paths GitHub answers with its own 404 `Not Found`, which version
3's reader raises as `NotFound` rather than as a read that failed.
"""

import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import draft_counterparts
import materialized
from policy_text import Section
from merge_watch_states import ReviewCase, ReviewGrammarCases
from merge_watch_history import EARLY, LATE, HistoricalEvidence, RecordedMerge, load_v4_case_for_v5  # noqa: F401
from merge_watch_dedup import DeduplicationReads
from merge_watch_push import OpenRecordFailures, PushAndOpenRecords
from merge_watch_declarations import (  # noqa: F401
    DraftConsolidatedDeclarations,
    SummaryDeclarations,
    VersionSixConsolidatedDeclarations,
    WaiverEligibilityMatrix,
)
from merge_watch_companion import (  # noqa: F401
    CompanionInventory,
    CompanionReviewer,
    DraftCompanionInventory,
    VersionSixCompanionInventory,
)
import support
from govlib import render, store
from standins import environment
from target_state import target_ruleset

GOVERNANCE = os.path.join(support.REAL_STORE, "1", "templates", "dot-github", "governance")
sys.path.insert(0, GOVERNANCE)
import merge_watch  # noqa: E402

FIXTURES = os.path.join(support.FIXTURES, "merge-watch")
CASES = os.path.join(FIXTURES, "cases")
V3_CASES = os.path.join(FIXTURES, "v3")
GOVERNANCE_V3 = os.path.join(support.REAL_STORE, "3", "templates", "dot-github", "governance")


def _load_module(directory, version, name):
    path = os.path.join(directory, name + ".py")
    spec = importlib.util.spec_from_file_location(f"{name}_v{version}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _render_watch(version, worktree):
    # Load the version-bound script and its adjacent gate exactly as shipped.
    fixture = materialized.tally_fixture()
    confirmed = dict(fixture["confirmed"], review_bots=["codex", "copilot"])
    render.render(store.Store(support.REAL_STORE), worktree, fixture["repository"],
                  fixture["default_branch"], confirmed, version, allow_unreleased=True)
    directory = os.path.join(worktree, ".github", "governance")
    with mock.patch.dict(sys.modules, {"gate": _load_module(directory, version, "gate")}):
        return _load_module(directory, version, "merge_watch")


def _load_watch(version):
    with tempfile.TemporaryDirectory() as worktree:
        return _render_watch(version, worktree)


watch_v3 = _load_watch(3)
WATCHES_FROM_V4 = {version: _load_watch(version) for version in (4, 5)}
watch_v4 = WATCHES_FROM_V4[4]
watch_v5 = WATCHES_FROM_V4[5]
WORKFLOW = ".github/workflows/merge-watch.yml"
SCRIPT = ".github/governance/merge_watch.py"
ISSUE_TRACKER = os.path.join(support.REAL_STORE, "1", "templates", "docs", "agents", "issue-tracker.md")
# The categories Merge watch records (issue-tracker.md, Miss records).
CATEGORIES = ("red-default-branch", "revert", "missing-review", "push-without-pr")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def case_names():
    return sorted(name[: -len(".json")] for name in os.listdir(CASES))


def agent_account():
    with open(os.path.join(FIXTURES, "record.yml"), "rb") as handle:
        return merge_watch.gate.parse_record(handle.read())["agent_account"]


def recorded(github):
    def read(path):
        if path not in github:
            raise merge_watch.ReadError(path)
        return github[path]

    return read


def recorded_v3(github, not_found=()):
    """Version 3's reader: a path in not_found raises NotFound, and any other path the case doesn't hold ReadError."""
    def read(path):
        if path in not_found:
            raise watch_v3.NotFound(path)
        if path not in github:
            raise watch_v3.ReadError(path)
        return github[path]

    return read


def decide(case):
    return merge_watch.decide(case["event_name"], case["event"], agent_account(), recorded(case["github"]))


class SeamTwo(unittest.TestCase):
    """Filled below: one test per case file."""


def _add_case(name):
    def test(self):
        case = load(os.path.join(CASES, name + ".json"))
        records = decide(case)
        self.assertEqual([{"title": r["title"], "body": r["body"]} for r in records], case["expected"])
        for rec in records:
            self.assertEqual(rec["labels"], ["miss"])

    test.__doc__ = "merge watch case %s" % name
    setattr(SeamTwo, "test_" + re.sub(r"[^A-Za-z0-9]+", "_", name), test)


for _name in case_names():
    _add_case(_name)


def record_format(version="1"):
    """issue-tracker.md's miss record format: (the six field names in order, kind by category)."""
    text = support.read_text(os.path.join(support.REAL_STORE, version, "templates", "docs", "agents", "issue-tracker.md"))
    section = text.split("\n### Format\n", 1)[1].split("\n### Examples\n", 1)[0]
    block = section.split("```text\n", 1)[1].split("```", 1)[0]
    fields = [line.split(":", 1)[0] for line in block.strip("\n").split("\n")]
    kinds = dict(re.findall(r"(?m)^\| `([a-z-]+)` \| ([a-z ]+) \|", section))
    return fields, kinds


class RecordFormat(unittest.TestCase):
    """CRIT-6: every record Seam 2 expects, and every one the script gives, field by field against issue-tracker.md."""

    def assert_record(self, rec, where, version="1"):
        fields, kinds = record_format(version)
        lines = rec["body"].split("\n")
        self.assertEqual(rec["body"][-1], "\n", where)
        self.assertEqual([line.split(": ", 1)[0] for line in lines[:6]], fields, where)
        self.assertEqual(lines[6:], [""], where)
        values = dict(line.split(": ", 1) for line in lines[:6])
        category, kind = values["Category"], values["Kind"]
        self.assertIn(category, CATEGORIES, where)
        self.assertEqual(kinds[category], kind, where)
        merged = values["Merged PR"]
        self.assertRegex(merged, r"^(#[1-9][0-9]*|none)$", where)
        self.assertEqual(rec["title"], "Miss: %s, %s%s" % (kind, category, "" if merged == "none" else " in " + merged), where)
        self.assertEqual(values["Found by"], "Merge watch", where)
        self.assertEqual(values["Bug issue"], "none", where)
        self.assertNotIn("\n", values["Observed"])
        # Numeric GitHub run IDs in URLs are not commit SHAs.
        prose = re.sub(r"https?://\S+", "", values["Observed"])
        for sha in re.findall(r"\b[0-9a-f]{7,}\b", prose):
            self.assertEqual(len(sha), 40, (where, "Observed names full commit SHAs"))

    def test_the_format_is_read_from_the_template(self):
        fields, kinds = record_format()
        self.assertEqual(fields, ["Merged PR", "Kind", "Category", "Observed", "Found by", "Bug issue"])
        self.assertEqual({category: kinds[category] for category in CATEGORIES}, {
            "red-default-branch": "escape", "revert": "escape",
            "missing-review": "process miss", "push-without-pr": "process miss",
        })

    def test_every_expected_and_given_record_follows_the_format(self):
        count = 0
        for name in case_names():
            case = load(os.path.join(CASES, name + ".json"))
            for rec in case["expected"] + decide(case):
                self.assert_record(rec, name)
                count += 1
        self.assertGreater(count, 40)

    def test_every_category_merge_watch_records_has_a_case(self):
        seen = set()
        for name in case_names():
            for rec in load(os.path.join(CASES, name + ".json"))["expected"]:
                seen.add(rec["body"].split("\nCategory: ", 1)[1].split("\n", 1)[0])
        self.assertEqual(sorted(seen), sorted(CATEGORIES))

    def test_a_missing_review_lists_the_kinds_in_the_merge_summarys_order(self):
        case = load(os.path.join(CASES, "high-missing-everything.json"))
        (rec,) = decide(case)
        self.assertIn(", lacks: bugbot, codex, reviewer, merge-summary.\n", rec["body"])


class Parser(unittest.TestCase):
    """CRIT-2: the script reads the `Risk:` and `Reverts:` lines with the gate script's parser, imported from beside it."""

    def test_the_script_imports_the_gate_beside_it_and_holds_no_parser_of_its_own(self):
        self.assertEqual(os.path.dirname(os.path.abspath(merge_watch.gate.__file__)), GOVERNANCE)
        source = support.read_text(os.path.join(GOVERNANCE, "merge_watch.py"))
        self.assertIn("\nsys.dont_write_bytecode = True\n\nimport gate", source)
        self.assertNotIn("Risk: (", source)
        self.assertNotIn("Reverts: (", source)

    def test_the_gate_parser_decides_the_tier_and_the_revert(self):
        calls = []
        real = merge_watch.gate.parse_body

        def spy(body):
            calls.append(body)
            return real(body)

        case = load(os.path.join(CASES, "merged-reverts-pr.json"))
        with mock.patch.object(merge_watch.gate, "parse_body", spy):
            self.assertEqual(len(decide(case)), 1)
        self.assertEqual(calls, [case["github"]["repos/Habit130/tally/commits/%s/pulls" % case["event"]["after"]][0]["body"]])


class Rendered(support.TempDirCase):
    """The workflow and the script as version 1 renders them into tally."""

    def setUp(self):
        super(Rendered, self).setUp()
        self.worktree, _ = materialized.render_version_one(self.tmp)

    def text(self, path):
        return support.read_text(os.path.join(self.worktree, *path.split("/")))


class Workflow(Rendered):
    """CRIT-1: the triggers, the branch filters, the `workflows` glob and the six permissions."""

    def test_it_runs_on_pushes_and_completed_runs_on_the_default_branch_of_every_workflow_but_itself(self):
        workflow = self.text(WORKFLOW)
        self.assertIn(
            "\non:\n"
            "  push:\n    branches:\n      - \"main\"\n"
            "  workflow_run:\n    types: [completed]\n    branches:\n      - \"main\"\n"
            "    workflows:\n      - \"**\"\n      - \"!merge-watch\"\n\n",
            workflow,
        )
        self.assertEqual(re.findall(r"(?m)^  ([a-z_]+):$", workflow.split("\npermissions:")[0]), ["push", "workflow_run"])
        self.assertIn("\nname: merge-watch\n", workflow)

    def test_its_permissions_are_exactly_the_six(self):
        workflow = self.text(WORKFLOW)
        self.assertIn(
            "\npermissions:\n  contents: read\n  pull-requests: read\n  issues: write\n"
            "  checks: read\n  statuses: read\n  actions: read\n\n",
            workflow,
        )
        self.assertEqual(workflow.count("permissions:"), 1)

    def test_it_names_no_per_repository_workflow_and_cancels_no_run(self):
        workflow = self.text(WORKFLOW)
        self.assertEqual(re.findall(r"(?m)^ +- \"(.*)\"$", workflow), ["main", "main", "**", "!merge-watch"])
        self.assertNotIn("concurrency", workflow)

    def test_its_one_step_runs_the_script_from_the_default_branchs_checkout(self):
        workflow = self.text(WORKFLOW)
        steps = workflow.split("\n    steps:\n")[1]
        uses = re.findall(r"(?m)^ +(?:- )?uses: (\S+)", steps)
        self.assertEqual(len(uses), 1)
        self.assertRegex(uses[0], r"^actions/checkout@[0-9a-f]{40}$")
        self.assertIsNone(re.search(r"(?m)^ +(ref|repository|path):", steps))
        self.assertIn("persist-credentials: false", steps)
        self.assertEqual(re.findall(r"(?m)^ +(?:- )?run:(.*)$", steps), [" python3 .github/governance/merge_watch.py --post"])
        self.assertEqual(sorted(set(re.findall(r"\$\{\{(.*?)\}\}", workflow))), [" github.token "])
        self.assertTrue(os.path.isfile(os.path.join(self.worktree, *SCRIPT.split("/"))))

    def test_it_is_not_a_required_check(self):
        with open(os.path.join(self.worktree, ".github", "governance", "record.yml"), "rb") as handle:
            checks = merge_watch.gate.parse_record(handle.read())["confirmed"]["required_checks"]
        rules = target_ruleset("Gate", checks)["rules"]
        contexts = [check["context"] for rule in rules if rule["type"] == "required_status_checks"
                    for check in rule["parameters"]["required_status_checks"]]
        self.assertNotIn("merge-watch", contexts)
        self.assertIn("governance-gate", contexts)


class Entry(Rendered):
    """The rendered script's entry, as the workflow runs it: the event, `gh api` reads through the stand-in, and each record posted."""

    def setUp(self):
        super(Entry, self).setUp()
        patcher = mock.patch.dict(os.environ, support.isolated_env())
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_entry(self, name, drop=(), post_exit=0):
        case = load(os.path.join(CASES, name + ".json"))
        event = self.path("event.json")
        with open(event, "w") as handle:
            json.dump(case["event"], handle)
        calls = []
        for path, answer in sorted(case["github"].items()):
            if path in drop:
                continue
            if path.split("?")[0].endswith("/check-runs"):
                answer = {"total_count": len(answer), "check_runs": answer}
            calls.append({
                "args": ["api", "%s%sper_page=100&page=1" % (path, "&" if "?" in path else "?")],
                "stdout": json.dumps(answer) + "\n",
                "exit": 0,
            })
        for rec in case["expected"]:
            calls.append({
                "args": ["api", "--method", "POST", "repos/Habit130/tally/issues", "--input", "-"],
                "stdin": json.dumps(dict(rec, labels=["miss"]), sort_keys=True),
                "stdout": "{}\n",
                "exit": post_exit,
            })
        recording = self.path("gh.json")
        with open(recording, "w") as handle:
            json.dump({"tool": "gh", "calls": calls}, handle)
        scratch = self.path("scratch")
        os.makedirs(scratch)
        env = environment.environment(scratch, gh_recording=recording, base=support.isolated_env())
        env.update({"GITHUB_EVENT_PATH": event, "GITHUB_EVENT_NAME": case["event_name"], "GITHUB_REPOSITORY": "Habit130/tally"})
        before = support.git(self.worktree, "status", "--porcelain", "--untracked-files=all")
        result = subprocess.run(
            [sys.executable, os.path.join(self.worktree, ".github", "governance", "merge_watch.py"), "--post"],
            cwd=self.worktree, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
        )
        self.assertEqual(support.git(self.worktree, "status", "--porcelain", "--untracked-files=all"), before)
        return case, result, environment.read_log(scratch)

    def test_it_reads_through_gh_and_opens_each_record_labelled_miss(self):
        case, result, calls = self.run_entry("merged-reverts-pr")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(all(call["recorded"] for call in calls), calls)
        posts = [json.loads(call["stdin"]) for call in calls if "--method" in call["args"]]
        self.assertEqual(posts, [dict(rec, labels=["miss"]) for rec in case["expected"]])
        self.assertIn("MISS Miss: escape, revert in #37. ", result.stdout)

    def test_no_miss_opens_nothing_and_says_so(self):
        _, result, calls = self.run_entry("high-complete")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([call for call in calls if "--method" in call["args"]], [])
        self.assertTrue(all(call["recorded"] for call in calls), calls)
        self.assertEqual(result.stdout, "No miss in this push event.\n")

    def test_a_read_that_fails_still_opens_the_false_record_and_exits_one(self):
        case, result, calls = self.run_entry("checks-unreadable")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("UNREADABLE repos/Habit130/tally/commits/", result.stdout)
        posts = [json.loads(call["stdin"]) for call in calls if "--method" in call["args"]]
        self.assertEqual(posts, [dict(rec, labels=["miss"]) for rec in case["expected"]])

    def test_a_record_github_refuses_fails_the_run(self):
        _, result, _ = self.run_entry("push-without-pr", post_exit=1)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("FAIL opening the record Miss: process miss, push-without-pr", result.stdout)

    def test_a_full_page_reads_the_next(self):
        reads = []
        pages = {1: [{"n": i} for i in range(100)], 2: [{"n": 100}]}

        def fake(args, stdout, stderr):
            page = int(args[2].rsplit("page=", 1)[1])
            reads.append(args[2])
            return subprocess.CompletedProcess(args, 0, json.dumps(pages[page]).encode("utf-8"), b"")

        with mock.patch.object(merge_watch.subprocess, "run", fake):
            items = merge_watch.GitHub()("repos/o/r/issues/1/comments")
        self.assertEqual(len(items), 101)
        self.assertEqual(reads, ["repos/o/r/issues/1/comments?per_page=100&page=1", "repos/o/r/issues/1/comments?per_page=100&page=2"])


class VersionThree(unittest.TestCase):
    assert_record = RecordFormat.assert_record

    def test_recorded_events(self):
        for path in sorted(os.listdir(V3_CASES)):
            with self.subTest(case=path):
                case = load(os.path.join(V3_CASES, path))
                records = watch_v3.decide(case["event_name"], case["event"], agent_account(),
                                          recorded_v3(case["github"], case.get("not_found", ())))
                self.assertEqual(records, [dict(item, labels=["miss"]) for item in case["expected"]])
                for item in records:
                    self.assert_record(item, path, "3")

    def decide_v3(self, name, notes=None, read=None):
        case = load(os.path.join(V3_CASES, name + ".json"))
        return watch_v3.decide(case["event_name"], case["event"], agent_account(),
                               read or recorded_v3(case["github"], case.get("not_found", ())), notes)

    def test_a_base_below_version_three_is_not_judged_and_says_so(self):
        notes = []
        self.assertEqual(self.decide_v3("review-base-at-version-two", notes), [])
        self.assertEqual(notes, ["#42 merged onto a base whose record is at version 2; its review bots follow that "
                                 "version's rules, which this script doesn't judge."])
        (rec,) = self.decide_v3("review-base-at-version-two-unreviewed")
        self.assertIn("lacks: reviewer, merge-summary.", rec["body"])

    def test_low_reads_no_bot(self):
        for name in ("review-low-no-bot", "review-low-missing-summary"):
            case = load(os.path.join(V3_CASES, name + ".json"))
            reads = []
            inner = recorded_v3(case["github"])

            def spy(path):
                reads.append(path)
                return inner(path)

            self.decide_v3(name, read=spy)
            self.assertEqual([path for path in reads if "/reviews" in path or "/check-runs" in path], [], name)

    def test_a_disabled_bot_is_never_read_or_reported(self):
        def never(pull):
            raise AssertionError("the disabled Codex review bot was read")

        with mock.patch.dict(watch_v3.PROVIDERS, {"codex": never}):
            notes = []
            self.assertEqual(self.decide_v3("review-disabled-bot-never-read", notes), [])
            self.assertEqual(notes, [])
            (rec,) = self.decide_v3("review-disabled-bot-fills-nothing")
            self.assertIn("lacks: bot-1.", rec["body"])

    def test_the_base_record_is_read_at_the_commit_before_the_squash(self):
        case = load(os.path.join(V3_CASES, "review-shortened-list-judged-by-base.json"))
        reads = []
        inner = recorded_v3(case["github"])

        def spy(path):
            reads.append(path)
            return inner(path)

        self.assertEqual(self.decide_v3("review-shortened-list-judged-by-base", read=spy), [])
        contents = [path for path in reads if "/contents/" in path]
        self.assertEqual(contents, ["repos/Habit130/tally/contents/.github/governance/record.yml?ref=%s" % case["event"]["before"]])

    def test_a_base_without_a_record_is_judged_by_the_record_the_merge_adds_and_says_so(self):
        case = load(os.path.join(V3_CASES, "review-base-without-record-initialize.json"))
        reads, notes = [], []
        inner = recorded_v3(case["github"], case["not_found"])

        def spy(path):
            reads.append(path)
            return inner(path)

        self.assertEqual(self.decide_v3("review-base-without-record-initialize", notes, read=spy), [])
        record_at = "repos/Habit130/tally/contents/.github/governance/record.yml?ref=%s"
        self.assertEqual([path for path in reads if "/contents/" in path],
                         [record_at % case["event"]["before"], record_at % case["event"]["after"]])
        self.assertEqual(notes, ["#42 merged onto a base with no governance record, so the record it adds names "
                                 "the enabled review bots."])

    def test_a_base_record_that_fails_to_read_never_reads_the_merged_tree(self):
        case = load(os.path.join(V3_CASES, "review-base-record-unreadable.json"))
        github = dict(case["github"], **{"repos/Habit130/tally/contents/.github/governance/record.yml?ref=%s"
                                         % case["event"]["after"]: "version: 3\n"})
        reads = []
        inner = recorded_v3(github)

        def spy(path):
            reads.append(path)
            return inner(path)

        notes = []
        (rec,) = self.decide_v3("review-base-record-unreadable", notes, read=spy)
        self.assertIn("lacks: bot-1, bot-2.", rec["body"])
        self.assertEqual([path for path in reads if "/contents/" in path],
                         ["repos/Habit130/tally/contents/.github/governance/record.yml?ref=%s" % case["event"]["before"]])
        self.assertEqual(notes, [])

    def test_each_later_commit_in_a_push_takes_the_one_before_it_as_its_base(self):
        case = load(os.path.join(V3_CASES, "review-low-no-bot.json"))
        first = "2" * 40
        event = dict(case["event"], commits=[{"id": first}, case["event"]["commits"][0]])
        github = dict(case["github"], **{"repos/Habit130/tally/commits/%s/pulls" % first: []})
        reads = []
        inner = recorded_v3(github)

        def spy(path):
            reads.append(path)
            return inner(path)

        watch_v3.decide("push", event, agent_account(), spy)
        self.assertIn("repos/Habit130/tally/contents/.github/governance/record.yml?ref=%s" % first, reads)

    def test_a_contents_path_is_read_raw_and_once(self):
        calls = []

        def fake(args, stdout, stderr):
            calls.append(args)
            return subprocess.CompletedProcess(args, 0, b"version: 3\n", b"")

        with mock.patch.object(watch_v3.subprocess, "run", fake):
            text = watch_v3.GitHub()("repos/o/r/contents/.github/governance/record.yml?ref=abc")
        self.assertEqual(text, "version: 3\n")
        self.assertEqual(calls, [["gh", "api", "-H", "Accept: application/vnd.github.raw",
                                  "repos/o/r/contents/.github/governance/record.yml?ref=abc"]])

    def test_a_contents_read_that_fails_is_unreadable(self):
        def fake(args, stdout, stderr):
            return subprocess.CompletedProcess(args, 1, b"", b"HTTP 404: Not Found")

        github = watch_v3.GitHub()
        with mock.patch.object(watch_v3.subprocess, "run", fake):
            with self.assertRaises(watch_v3.ReadError):
                github("repos/o/r/contents/x?ref=abc")
        self.assertEqual(github.unreadable, ["repos/o/r/contents/x?ref=abc: HTTP 404: Not Found"])

    def test_githubs_own_not_found_is_no_failed_read(self):
        body = (b'{"message":"Not Found","documentation_url":"https://docs.github.com/rest/repos/contents'
                b'#get-repository-content","status":"404"}')

        def fake(args, stdout, stderr):
            return subprocess.CompletedProcess(args, 1, body, b"gh: Not Found (HTTP 404)\n")

        github = watch_v3.GitHub()
        with mock.patch.object(watch_v3.subprocess, "run", fake):
            with self.assertRaises(watch_v3.NotFound):
                github("repos/o/r/contents/.github/governance/record.yml?ref=abc")
        self.assertEqual(github.unreadable, [])

    def test_any_other_answer_to_a_contents_read_is_a_failed_read(self):
        answers = [
            (b'{"message":"No commit found for the ref abc","documentation_url":"https://docs.github.com/v3/repos/contents/",'
             b'"status":"404"}', b"gh: No commit found for the ref abc (HTTP 404)\n"),
            (b'{"message":"Not Found"}', b"gh: Not Found (HTTP 404)\n"),
            (b'{"message":"Resource not accessible by integration","status":"403"}', b"gh: (HTTP 403)\n"),
            (b"", b"error connecting to api.github.com\n"),
        ]
        for stdout, stderr in answers:
            with self.subTest(stdout=stdout):
                def fake(args, stdout_=None, stderr_=None, **kwargs):
                    return subprocess.CompletedProcess(args, 1, stdout, stderr)

                github = watch_v3.GitHub()
                with mock.patch.object(watch_v3.subprocess, "run", fake):
                    with self.assertRaises(watch_v3.ReadError) as raised:
                        github("repos/o/r/contents/x?ref=abc")
                self.assertNotIsInstance(raised.exception, watch_v3.NotFound)
                self.assertEqual(len(github.unreadable), 1)

    def test_the_script_names_no_retired_bot(self):
        source = support.read_text(os.path.join(GOVERNANCE_V3, "merge_watch.py"))
        for retired in ("bugbot", "Bugbot", "cursor", "reduced", "substituted"):
            self.assertNotIn(retired, source)


class DeclaredWaivers(unittest.TestCase):
    def test_each_declared_waiver_needs_its_owners_comment_on_the_head(self):
        for version, watch in WATCHES_FROM_V4.items():
            with self.subTest(version=version):
                self.check_waivers(version, watch)

    def check_waivers(self, version, watch):
        # This high-tier PR already has both the completed Codex review and the Reviewer status.
        filename = "high-one-bot-reviewer.json"
        if version == 5:
            case = load_v4_case_for_v5(filename)
        else:
            case = load(os.path.join(FIXTURES, "v4", filename))
        github, event = case["github"], case["event"]
        repository = event["repository"]["full_name"]
        pull, = github[f"repos/{repository}/commits/{event['after']}/pulls"]
        head = pull["head"]["sha"]
        record_path = f"repos/{repository}/contents/{watch.RECORD}?ref={event['before']}"
        github[record_path] = github[record_path].replace("version: 4\n", f"version: {version}\n")
        comments_path = f"repos/{repository}/issues/{pull['number']}/comments"
        comments = github[comments_path]
        agent = agent_account()
        summary, = (comment for comment in comments if comment["user"]["login"] == agent)
        title_head = head if version == 5 else head[:7]
        if version == 5:
            summary["body"] = (summary["body"].replace(head[:7], title_head, 1).rstrip("\n")
                               + "\nSecurity review applies: no")
        owner = repository.split("/")[0]

        def decide(responses):
            return watch.decide(case["event_name"], event, agent, responses.__getitem__)

        # If the fixture ever loses either review, fail before testing waivers.
        self.assertEqual(decide(github), [])
        for kind in watch.KINDS:
            with self.subTest(kind=kind):
                items = []
                for review in watch.KINDS:
                    state = "waived" if review == kind else "clear"
                    if review in watch.BOT_SLOTS:
                        state += "(codex)"
                    items.append(f"{review}={state}")
                summary["body"] = f"## Merge summary: high at {title_head}\nRequired reviews: " + ", ".join(items)
                if version == 5:
                    summary["body"] += "\nSecurity review applies: yes"

                records = decide(github)
                self.assertEqual(len(records), 1)
                lines = records[0]["body"].splitlines()
                self.assertIn("Category: missing-review", lines)
                self.assertIn(f"Observed: Merged head {head}, declared high, lacks: {kind}.", lines)

                waiver = {"user": {"login": owner}, "body": f"Waiver: {kind} at {head} — approved for this head",
                          "created_at": EARLY, "updated_at": EARLY}
                self.assertEqual(decide({**github, comments_path: comments + [waiver]}), [])


class GeneratedReviewStates(ReviewGrammarCases, WaiverEligibilityMatrix, unittest.TestCase):
    load_watch = staticmethod(_load_watch)

    def waiver_rows(self, waivers):
        rows = {}
        header = "| Item | Eligible |\n| --- | --- |\n"
        self.assertIn(header, waivers, "Missing Waivers eligibility table")
        table = waivers.split(header, 1)[1].split("\n\n", 1)[0]
        for line in table.splitlines():
            row = re.fullmatch(r"\|?\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|?", line.strip())
            self.assertIsNotNone(row, f"Unrecognized Waivers row: {line}")
            kind, clause = row.groups()
            self.assertNotIn(kind, rows, f"Duplicate Waivers row: {kind}")
            rows[kind] = clause
        verification = 'verification "<the row\'s text>"'
        self.assertEqual(rows.pop(verification, None), "A required row of the repository's verification table.",
                         f"Expected named verification row: {verification}")
        return rows

    def test_rendered_waivers_match_merge_watch_eligibility(self):
        tiers = ("low", "medium", "high")
        # These instructions govern the writer's handling of a waiver after tier eligibility.
        instructions = {
            "bot-1": " If habit waives an exhausted medium slot, name `bot-1`.",
            "reviewer": " Keep the Reviewer on fixed content or instruction files "
                        "when Copilot is the head's only completed bot.",
        }
        waivers = Section("docs/agents/review.md", "## Waivers")
        for version in store.Store(support.REAL_STORE).versions():
            if version < 7:
                continue
            with self.subTest(version=version), tempfile.TemporaryDirectory() as worktree:
                watch = _render_watch(version, worktree)
                rows = self.waiver_rows(waivers.read(Path(worktree, waivers.path).read_text(encoding="utf-8")))
                waiver_kinds = set(watch.KINDS) if version < 9 else set(watch.KINDS) - {"bot-1"}
                self.assertEqual(set(rows), waiver_kinds, "Waivers rows vs Merge watch review kinds")
                for kind, clause in rows.items():
                    condition = clause.removesuffix(instructions.get(kind, "") if version < 9 else "")
                    for tier in tiers:
                        for security_applies in (False, True):
                            with self.subTest(kind=kind, tier=tier, security_applies=security_applies):
                                eligible = {
                                    "Every tier.": True,
                                    "Medium and high.": tier in ("medium", "high"),
                                    "High only.": tier == "high",
                                    "High with `Security review applies: yes`.": tier == "high" and security_applies,
                                }
                                self.assertIn(condition, eligible, f"Unrecognized eligibility: {clause}")
                                self.assertEqual(watch._waiver_eligible(tier, kind, security_applies), eligible[condition],
                                                 f"Merge watch vs Waivers: {clause}")


class VersionNineMergeWatch(unittest.TestCase):
    """Version 9's optional-bot ladder, judged by the rendered v9 audit on v9 and historical bases."""

    @classmethod
    def setUpClass(cls):
        cls.watch = _load_watch(9)

    def case(self, tier, reviews, base=9, decision="no"):
        case = ReviewCase(base, tier)
        case.declare(reviews, decision)
        return case

    def test_low_needs_only_self_verification_and_medium_and_high_need_reviewer(self):
        self.case("low", ["self-verification=clear"]).check(self, self.watch)
        for tier in ("medium", "high"):
            with self.subTest(tier=tier):
                reviews = ["self-verification=clear", "reviewer=clear"]
                self.case(tier, reviews).check(self, self.watch)
                case = self.case(tier, reviews)
                case.drop_reviewer_status()
                case.check(self, self.watch, ("reviewer",))
                case = self.case(tier, ["self-verification=clear", "reviewer=waived"])
                case.waiver("reviewer")
                case.drop_reviewer_status()
                case.check(self, self.watch)
                case = self.case(tier, reviews)
                case.summary["body"] = case.summary["body"].replace(", reviewer=clear", "")
                case.check(self, self.watch, ("merge-summary",))

    def test_empty_review_bots_and_an_absent_bot_pass_botlessly(self):
        for bots in ((), ("codex", "copilot")):
            with self.subTest(bots=bots):
                case = self.case("medium", ["self-verification=clear", "reviewer=clear"])
                case.order(bots)
                case.check(self, self.watch)

    def test_a_declared_optional_bot_needs_its_completion_on_the_head(self):
        case = self.case("medium", ["self-verification=clear", "bot-1=clear(copilot)", "reviewer=clear"])
        case.check(self, self.watch)
        case.reviews[0]["state"] = "PENDING"
        case.check(self, self.watch, ("bot-1",))

    def test_a_declared_bot_off_the_enabled_list_or_out_of_order_passes_when_it_completed(self):
        # Empty enabled list, and a later-listed bot requested directly: the audit verifies
        # the declared provider's completion, not its place in the list.
        for bots in ((), ("codex", "copilot")):
            with self.subTest(bots=bots):
                case = self.case("medium", ["self-verification=clear", "bot-1=clear(copilot)", "reviewer=clear"])
                case.order(bots)
                case.check(self, self.watch)
                case.reviews[0]["state"] = "PENDING"
                case.check(self, self.watch, ("bot-1",))

    def test_bot_waiver_and_substitution_states_are_not_version_9_substitutes(self):
        case = self.case("medium", ["self-verification=clear", "bot-1=waived(codex)"])
        case.waiver("bot-1")
        case.check(self, self.watch, ("bot-1", "merge-summary"))
        for slot in ("unavailable(codex)", "no-provider(none)"):
            with self.subTest(slot=slot):
                case = self.case("medium", ["self-verification=clear", f"bot-1={slot}", "reviewer=clear"])
                case.check(self, self.watch, ("bot-1",))
                case.drop_reviewer_status()
                case.check(self, self.watch, ("bot-1", "reviewer"))

    def test_no_copilot_companion_blocks_a_waived_reviewer_at_version_9(self):
        case = self.case("medium", ["self-verification=clear", "reviewer=waived"])
        case.change["files"][0]["filename"] = "AGENTS.md"
        case.waiver("reviewer")
        case.drop_reviewer_status()
        case.check(self, self.watch)

    def test_waiver_eligibility_is_version_aware(self):
        watch = self.watch
        self.assertTrue(watch._waiver_eligible("medium", "reviewer", False, version=9))
        self.assertTrue(watch._waiver_eligible("high", "reviewer", False, version=9))
        self.assertFalse(watch._waiver_eligible("medium", "bot-1", False, version=9))
        self.assertFalse(watch._waiver_eligible("high", "bot-1", False, version=9))
        self.assertTrue(watch._waiver_eligible("medium", "bot-1", False, version=8))
        self.assertFalse(watch._waiver_eligible("medium", "reviewer", False, version=8))
        self.assertTrue(watch._waiver_eligible("high", "reviewer", False, version=8))

    def test_version_4_to_8_bases_keep_their_bot_rules_under_the_v9_audit(self):
        for base in (4, 5, 6, 7, 8):
            with self.subTest(base=base):
                case = ReviewCase(base, "medium")
                head = case.head if base >= 5 else case.head[:7]
                case.declare(["self-verification=clear", "bot-1=clear(copilot)"], title_head=head)
                case.drop_reviewer_status()
                case.check(self, self.watch)
                case = ReviewCase(base, "medium")
                case.declare(["self-verification=clear", "bot-1=no-provider(none)", "reviewer=clear"],
                             title_head=head)
                case.order(())
                case.check(self, self.watch)
                case.drop_reviewer_status()
                case.check(self, self.watch, ("bot-1",) if base == 4 else ("bot-1", "reviewer"))


VALID_MARK = ("Session: Reviewer — deepseekharness Desktop, Muse Ember 1.1 Free, "
              "DeepSeek (from the harness)")


class VersionTenReviewerReview(unittest.TestCase):
    """Version 10+ bases pair the passing Reviewer status with an agent-account
    COMMENTED review whose body carries a four-field Session mark."""

    @classmethod
    def setUpClass(cls):
        cls.watch = _load_watch(10)

    def case(self, tier, reviews, base=10):
        case = ReviewCase(base, tier)
        case.declare(reviews)
        return case

    def test_valid_four_field_mark_and_status_pass_on_a_version_10_base(self):
        for tier in ("medium", "high"):
            with self.subTest(tier=tier):
                reviews = ["self-verification=clear", "reviewer=clear"]
                self.case(tier, reviews).check(self, self.watch)
                # A valid mark anywhere in the body counts, not only at the top.
                case = self.case(tier, reviews)
                case.set_reviewer_body("Findings below.\n" + VALID_MARK + "\n")
                case.check(self, self.watch)

    def test_both_sandbox_354_failure_shapes_are_missing_on_a_version_10_base(self):
        reviews = ["self-verification=clear", "reviewer=clear"]
        shapes = (
            "@/private/var/folders/lx/7h393vfs5j386qt400zvx5ww0000gn/T/opencode/review354/comment.md",
            "Important: 0, Nit: 0, Pre-existing: 0\n"
            "Session: Reviewer — OpenCode, Muse Ember 1.1 Free (from the harness)\n",
        )
        for body in shapes:
            with self.subTest(body=body[:40]):
                case = self.case("high", reviews)
                case.set_reviewer_body(body)
                case.check(self, self.watch, ("reviewer",))

    def test_malformed_review_bodies_are_missing_on_a_version_10_base(self):
        reviews = ["self-verification=clear", "reviewer=clear"]
        bodies = (
            "",
            "   \n\t\n",
            "@" + VALID_MARK,
            "Session: Reviewer — deepseekharness Desktop, Muse Ember 1.1 Free (from the harness)",
            "Session: Reviewer — deepseekharness Desktop, , DeepSeek (from the harness)",
            "Session: Reviewer — deepseekharness Desktop, Muse Ember 1.1 Free,  (from the harness)",
            "Session: Reviewer — deepseekharness Desktop, Muse Ember 1.1 Free, DeepSeek ()",
            "Session: Reviewer — deepseekharness Desktop, Muse Ember 1.1 Free, DeepSeek (from the harness",
            "Session: Reviewer — , Muse Ember 1.1 Free, DeepSeek (from the harness)",
            "Session: Builder — deepseekharness Desktop, Muse Ember 1.1 Free, DeepSeek (from the harness)",
            "Session: Reviewer - deepseekharness Desktop, Muse Ember 1.1 Free, DeepSeek (from the harness)",
        )
        for body in bodies:
            with self.subTest(body=body[:50]):
                case = self.case("medium", reviews)
                case.set_reviewer_body(body)
                case.check(self, self.watch, ("reviewer",))

    def test_missing_or_wrong_reviews_are_missing_on_a_version_10_base(self):
        reviews = ["self-verification=clear", "reviewer=clear"]
        case = self.case("medium", reviews)
        case.drop_reviewer_review()
        case.check(self, self.watch, ("reviewer",))
        for delta in (
            {"state": "APPROVED"}, {"state": "CHANGES_REQUESTED"},
            {"state": "PENDING"}, {"commit_id": "a" * 40}, {"submitted_at": LATE},
            {"user": {"login": "OtherAccount"}},
        ):
            with self.subTest(delta=str(delta)):
                case = self.case("medium", reviews)
                case.reviewer_review.update(delta)
                case.check(self, self.watch, ("reviewer",))

    def test_dismissed_after_merge_is_incomplete_not_missing(self):
        case = self.case("medium", ["self-verification=clear", "reviewer=clear"])
        case.reviewer_review["state"] = "DISMISSED"
        case.check(self, self.watch, (), ("#54 Reviewer review: state at merge before dismissal cannot be established",))

    def test_body_edited_after_merge_is_incomplete_in_both_directions(self):
        reviews = ["self-verification=clear", "reviewer=clear"]
        # Body corrected after the merge: current text reads valid, but the
        # merge-time body cannot be established -> INCOMPLETE, never clear.
        case = self.case("medium", reviews)
        case.review_edit_history(lastEditedAt=LATE, userContentEdits={"totalCount": 1})
        case.check(self, self.watch, (), ("#54 Reviewer review: body at merge cannot be established",))
        # Body broken after the merge: current text reads malformed, but the
        # merge-time body cannot be established -> INCOMPLETE, never a miss.
        case = self.case("medium", reviews)
        case.set_reviewer_body("@/private/var/folders/example/T/opencode/review/comment.md")
        case.review_edit_history(lastEditedAt=LATE, userContentEdits={"totalCount": 1})
        case.check(self, self.watch, (), ("#54 Reviewer review: body at merge cannot be established",))
        # An edit before the merge keeps the current body provable.
        case = self.case("medium", reviews)
        case.review_edit_history(lastEditedAt=EARLY, userContentEdits={"totalCount": 1})
        case.check(self, self.watch)
        # An unreadable edit history cannot establish the body either.
        case = self.case("medium", reviews)
        del case.api["repos/Habit130/governance-sandbox/pulls/54/reviews/PRR_reviewer1/edit-history"]
        inner_read = case.read
        def failing_read(path):
            if path.endswith("/edit-history"):
                raise self.watch.ReadError(path)
            return inner_read(path)
        case.read = failing_read
        case.check(self, self.watch, (), ("#54 Reviewer review: body at merge cannot be established",))

    def test_dismissed_beside_a_valid_review_stays_clear(self):
        case = self.case("medium", ["self-verification=clear", "reviewer=clear"])
        dismissed = dict(case.reviewer_review, id=9900000002, node_id="PRR_reviewer2", state="DISMISSED")
        case.reviews.insert(0, dismissed)
        case.check(self, self.watch)

    def test_review_in_the_merge_second_is_incomplete(self):
        reviews = ["self-verification=clear", "reviewer=clear"]
        for body in ("Important: 0, Nit: 0, Pre-existing: 0\nSession: Reviewer — deepseekharness Desktop, Muse Ember 1.1 Free, DeepSeek (from the harness)\n",
                     "@/private/var/folders/example/T/opencode/review/comment.md"):
            with self.subTest(body=body[:30]):
                case = self.case("medium", reviews)
                case.set_reviewer_body(body)
                case.reviewer_review["submitted_at"] = case.pr["merged_at"]
                case.reviewer_history["submittedAt"] = case.pr["merged_at"]
                case.check(self, self.watch, (), ("#54 reviewer: indeterminate evidence at the merge timestamp",))

    def test_missing_review_body_field_is_incomplete_not_missing(self):
        reviews = ["self-verification=clear", "reviewer=clear"]
        case = self.case("medium", reviews)
        del case.reviewer_review["body"]
        del case.reviewer_history["body"]
        case.check(self, self.watch, (), ("#54 Reviewer review: body at merge cannot be established",))
        # A confirmed empty body is still a proved malformed submission.
        case = self.case("medium", reviews)
        case.set_reviewer_body("")
        case.check(self, self.watch, ("reviewer",))

    def test_conflicting_review_state_sources_are_incomplete(self):
        reviews = ["self-verification=clear", "reviewer=clear"]
        case = self.case("medium", reviews)
        case.reviewer_history["state"] = "DISMISSED"
        case.check(self, self.watch, (), ("#54 Reviewer review: body at merge cannot be established",))
        # A sibling valid review still proves the requirement.
        case = self.case("medium", reviews)
        case.reviewer_history["state"] = "DISMISSED"
        sibling = dict(case.reviewer_review, id=9900000003, node_id="PRR_reviewer3")
        case.reviews.append(sibling)
        case.api["repos/Habit130/governance-sandbox/pulls/54/reviews/PRR_reviewer3/edit-history"] = {
            "data": {"node": dict(case.reviewer_history, id="PRR_reviewer3", state="COMMENTED")}}
        case.check(self, self.watch)

    def test_unreadable_review_history_is_incomplete_not_missing(self):
        reviews = ["self-verification=clear", "reviewer=clear"]
        case = self.case("medium", reviews)
        problems = []
        original_read = case.read

        def unreadable(path):
            if path.endswith("/reviews"):
                raise self.watch.ReadError(path)
            return original_read(path)

        records = self.watch.decide("push", case.event, "CheckoutAccount", unreadable, problems=problems)
        self.assertEqual(records, [])
        self.assertTrue(any("/reviews" in item and "could not be read" in item for item in problems), problems)

    def test_status_only_still_passes_below_version_10(self):
        for base in (4, 5, 6, 7, 8, 9):
            with self.subTest(base=base):
                case = ReviewCase(base, "medium")
                if base >= 9:
                    case.declare(["self-verification=clear", "reviewer=clear"])
                else:
                    head = case.head if base >= 5 else case.head[:7]
                    case.declare(["self-verification=clear", "bot-1=clear(copilot)"], title_head=head)
                case.drop_reviewer_review()
                case.check(self, self.watch)

    def test_waived_reviewer_needs_no_comment_review(self):
        case = self.case("medium", ["self-verification=clear", "reviewer=waived"])
        case.waiver("reviewer")
        case.drop_reviewer_status()
        case.check(self, self.watch)


class VersionFour(unittest.TestCase):
    def test_a_record_without_a_bot_list_leaves_the_slot_missing(self):
        case = load(os.path.join(FIXTURES, "v4", "medium-unknown-bot-policy.json"))
        event = case["event"]
        record_path = "repos/%s/contents/%s?ref=%s" % (
            event["repository"]["full_name"], watch_v4.RECORD, event["before"]
        )
        record = case["github"][record_path]
        invalid_list = "  review_bots: invalid\n"
        self.assertTrue(record.endswith(invalid_list))
        case["github"][record_path] = record.removesuffix(invalid_list)

        result = watch_v4.decide(case["event_name"], event, agent_account(), case["github"].__getitem__)
        self.assertEqual(result, [dict(item, labels=["miss"]) for item in case["expected"]])

    def test_a_version_three_reviewer_waiver_needs_no_status_read(self):
        for name in ('base-version-three-waived-reviewer-medium', 'transition-reviewer-waiver-high'):
            with self.subTest(case=name):
                case = load(os.path.join(FIXTURES, 'v4', name + '.json'))
                calls = []
                def read(path):
                    calls.append(path)
                    return case['github'][path]
                notes = []
                result = watch_v4.decide(case['event_name'], case['event'], agent_account(), read, notes)
                self.assertEqual(result, [])
                self.assertFalse(any(path.endswith('/statuses') for path in calls), calls)

    def test_recorded_events(self):
        cases = os.path.join(FIXTURES, "v4")
        for name in sorted(os.listdir(cases)):
            with self.subTest(case=name):
                case = load(os.path.join(cases, name))
                def read(path):
                    if path in case.get("not_found", ()):
                        raise watch_v4.NotFound(path)
                    if path not in case["github"]:
                        raise watch_v4.ReadError(path)
                    return case["github"][path]
                notes = []
                result = watch_v4.decide(case["event_name"], case["event"], agent_account(), read, notes)
                self.assertEqual(result, [dict(item, labels=["miss"]) for item in case["expected"]])
                self.assertEqual(notes, case.get("notes", []))


class VersionFive(unittest.TestCase):
    """Replay released v4 declarations with the historical fields the v5 reader also needs."""

    def test_upgrade_and_follow_on_select_their_own_summary_title(self):
        case = load(os.path.join(FIXTURES, "v5", "summary-upgrade.json"))
        github = case["github"]
        follow_on, = github["repos/Habit130/tally/issues/43/comments"]
        for title_head, missing in case["follow_on_titles"]:
            with self.subTest(title_head=title_head):
                follow_on["body"] = (f"## Merge summary: low at {title_head}\n"
                                     "Required reviews: self-verification=clear")
                problems = []
                result = watch_v5.decide("push", case["event"], agent_account(), github.__getitem__,
                                         problems=problems)
                self.assertEqual(problems, [])
                self.assertEqual([r["title"] for r in result], missing)

    def test_reloading_a_recording_restores_its_comments(self):
        filename = "high-missing-all.json"
        case = load_v4_case_for_v5(filename)
        comments_path = next(path for path in case["github"] if path.endswith("/comments"))
        case["github"][comments_path].clear()

        fresh = load_v4_case_for_v5(filename)
        self.assertEqual(len(fresh["github"][comments_path]), 1)

    def test_a_record_without_a_bot_list_leaves_the_slot_indeterminate(self):
        case = load_v4_case_for_v5("medium-unknown-bot-policy.json")
        event = case["event"]
        record_path = "repos/%s/contents/%s?ref=%s" % (
            event["repository"]["full_name"], watch_v5.RECORD, event["before"]
        )
        record = case["github"][record_path]
        invalid_list = "  review_bots: invalid\n"
        self.assertTrue(record.endswith(invalid_list))
        case["github"][record_path] = record.removesuffix(invalid_list)

        problems = []
        result = watch_v5.decide(case["event_name"], event, agent_account(), case["github"].__getitem__, problems=problems)
        self.assertEqual(result, [])
        self.assertIn("omits review_bots", " ".join(problems))

    def test_a_version_three_reviewer_waiver_needs_no_status_read(self):
        for name in ("base-version-three-waived-reviewer-medium", "transition-reviewer-waiver-high"):
            with self.subTest(case=name):
                case = load_v4_case_for_v5(name + ".json")
                calls = []

                def read(path):
                    calls.append(path)
                    return case["github"][path]

                result = watch_v5.decide(case["event_name"], case["event"], agent_account(), read, [])
                self.assertEqual(result, [])
                self.assertFalse(any(path.endswith("/statuses") for path in calls), calls)

    def test_recorded_events(self):
        cases = os.path.join(FIXTURES, "v4")
        for name in sorted(os.listdir(cases)):
            with self.subTest(case=name):
                case = load_v4_case_for_v5(name)

                def read(path):
                    if path in case.get("not_found", ()):
                        raise watch_v5.NotFound(path)
                    if path not in case["github"]:
                        raise watch_v5.ReadError(path)
                    return case["github"][path]

                notes = []
                problems = []
                result = watch_v5.decide(case["event_name"], case["event"], agent_account(), read, notes, problems)
                if name == "medium-unknown-bot-policy.json":
                    self.assertEqual(result, [])
                    self.assertIn("invalid historical record", " ".join(problems))
                    continue
                self.assertEqual(problems, [])
                self.assertEqual(result, [dict(item, labels=["miss"]) for item in case["expected"]])
                self.assertEqual(notes, case.get("notes", []))

    def test_the_newest_titled_summary_wins_for_both_rules_as_in_version_four(self):
        """Both rules take the agent account's newest summary titled for the tier and head, then check its own line."""
        head, agent = "1a2b3c4" + "d" * 33, agent_account()

        def comment(login, body):
            return {"user": {"login": login}, "body": body, "created_at": EARLY, "updated_at": EARLY}

        older = comment(agent, "## Merge summary: low at 1a2b3c4\nRequired reviews: self-verification=clear\n")
        later = [comment("someone-else", "## Merge summary: low at 1a2b3c4\nRequired reviews: self-verification=clear\n"),
                 comment(agent, "## Merge summary: low at 9999999\nRequired reviews: self-verification=clear\n"),
                 comment(agent, "## Merge summary: medium at 1a2b3c4\nRequired reviews: self-verification=clear\n")]
        cases = {
            # the newest titled summary's line reads: both rules find it
            "readable": ([comment(agent, "## Merge summary: low at 1a2b3c4\nnot a reviews line\n"), older], True, []),
            # the newest titled summary has an earlier version's line: only the earlier-version rule reads it
            "earlier grammar": ([older, comment(agent, "## Merge summary: low at 1a2b3c4\nRequired reviews: bot-1=clear\n")],
                                False, []),
            # the newest titled summary's line doesn't read: an older readable one never counts
            "unreadable newest": ([older, comment(agent, "## Merge summary: low at 1a2b3c4\nnot a reviews line\n")],
                                  False, ["merge-summary"]),
        }
        for name, (comments, reads, earlier) in cases.items():
            with self.subTest(case=name):
                for watch in (watch_v4, watch_v5):
                    times = (watch.timestamp(EARLY), [], []) if watch is watch_v5 else ()
                    pull = watch.Pull(lambda path, c=comments + later: c if path.endswith("/comments") else [],
                                      "Habit130/tally", 7, head, *times)
                    if watch is watch_v5:
                        lines = watch._summary_lines(pull, agent, "low", 4)
                        summary = watch._summary_reviews(lines, "low", 4)
                    else:
                        summary = watch._summary(pull, agent, "low")
                    self.assertEqual(summary is not None, reads, watch.__name__)
                    self.assertEqual(watch.earlier_version_missing(pull, agent, "Habit130", "low", 3), earlier, watch.__name__)


class VersionSixHistoricalPolicy(RecordedMerge):
    VERSION = 6
    case_pairs = load(Path(FIXTURES, "v6", "merge-time.json"))["facts"]

    def pair_description(self, pair):
        self.pr["body"] = pair["at_merge"]
        self.replay()
        self.pr["body"] = pair["after_merge"]
        self.last_edit = LATE
        self.replay(incomplete="description: cannot establish content at merge")

    def pair_comment_body(self, pair):
        self.summary["body"] = pair["at_merge"]
        self.replay()
        self.summary.update(body=pair["after_merge"], updated_at=LATE)
        self.replay(incomplete="pre-edit content")

    def pair_association(self, pair):
        self.statuses.clear()
        self.pr["base"]["ref"] = pair["at_merge"]
        self.replay(missing=("reviewer",))
        self.description_response = self.snapshot()
        self.pr["base"]["ref"] = pair["after_merge"]
        self.replay(missing=("reviewer",))

    def pair_merged_head(self, pair):
        self.assertEqual(self.head, pair["at_merge"])
        self.replay()
        self.description_response = self.snapshot()
        self.pr["head"]["sha"] = pair["after_merge"]
        self.replay()
        self.description_response["data"]["repository"]["pullRequest"]["headRefOid"] = pair["after_merge"]
        self.replay(incomplete="could not establish merged head")

    def pair_merge_time(self, pair):
        self.pr["merged_at"] = pair["at_merge"]
        self.statuses.insert(0, dict(self.statuses[0], state="failure", created_at=LATE))
        self.replay()
        self.description_response = self.snapshot()
        self.pr["merged_at"] = pair["after_merge"]
        self.replay()

    def pair_reviewer_status(self, pair):
        self.statuses[0].update(pair["at_merge"])
        self.replay()
        self.statuses.insert(0, dict(self.statuses[0], **pair["after_merge"]))
        self.replay()

    def pair_reviewer_review(self, pair):
        # The pair names which body the reviewer review held at merge; the replay
        # observes the current body. On this version 6 base the status alone
        # decides, so both observations pass; the version 10 audit itself is
        # covered by VersionTenReviewerReview.
        bodies = {
            "valid": ("Important: 0, Nit: 0, Pre-existing: 0\n"
                      "Session: Reviewer — deepseekharness Desktop, Muse Ember 1.1 Free, DeepSeek (from the harness)\n"),
            "literal-path": "@/private/var/folders/example/T/opencode/review/comment.md",
        }
        self.reviewer_review["body"] = bodies[pair["at_merge"]]
        self.replay()
        self.reviewer_review["body"] = bodies[pair["after_merge"]]
        self.replay()

    def pair_copilot_review(self, pair):
        self.review["state"] = pair["at_merge"]
        self.replay()
        self.review["state"] = pair["after_merge"]
        self.replay(incomplete="state at merge before dismissal cannot be established")

    def pair_copilot_check(self, pair):
        self.check.update(pair["at_merge"])
        self.replay()
        check_path = next(path for path in self.api if "/check-runs?" in path)
        self.api[check_path].insert(0, dict(self.check, **pair["after_merge"]))
        self.replay()

    def pair_policy(self, pair):
        self.assertIn("agent_account: " + pair["at_merge"], self.record)
        self.replay()
        record = Path(self.dest, ".github/governance/record.yml")
        record.write_text(self.record.replace(pair["at_merge"], pair["after_merge"]), encoding="utf-8")
        self.replay()

    def pair_merged_change(self, pair):
        self.declare("medium", "bot-1=clear(copilot)")
        self.statuses.clear()
        files = f"{self.prefix}/pulls/54/files"
        self.api[files] = [{"filename": pair["at_merge"], "status": "modified"}]
        self.replay()
        self.api[files][0]["filename"] = pair["after_merge"]
        self.replay()
        # Control the independent historical input: a fixed-file change really does require the Reviewer.
        self.api[self.change_path]["files"] = self.api[files]
        self.replay(missing=("reviewer", "merge-summary"))

    def test_merge_time_read_inventory_and_pairs(self):
        tree = ast.parse(self.text(SCRIPT))
        accessor = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MergeFacts")
        at_merge = next(node for node in accessor.body if isinstance(node, ast.FunctionDef) and node.name == "at_merge")
        readers, = [node for node in ast.walk(at_merge) if isinstance(node, ast.Dict)]
        reads = {key.value for key in readers.keys}
        calls = {node.args[0].value for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "at_merge"}
        self.assertEqual(calls, reads)
        # The v10 reviewer-review fact exists only in the draft template; the
        # frozen v6 template reads the remaining facts the pairs cover.
        if self.VERSION >= 10:
            self.assertEqual(reads, set(self.case_pairs))
            self.assertEqual(reads, set(self.pair_handlers))
        else:
            self.assertEqual(reads, set(self.case_pairs) - {"reviewer_review"})
            self.assertEqual(reads, set(self.pair_handlers) - {"reviewer_review"})
        for kind, pair in self.case_pairs.items():
            with self.subTest(kind=kind):
                self.assertEqual(set(pair), {"at_merge", "after_merge"})
                self.assertNotEqual(pair["at_merge"], pair["after_merge"])

        self.assert_reader_boundary(tree, accessor)

    def assert_reader_boundary(self, tree, accessor):
        # Only at_merge selects a fact. The other public methods construct a
        # context, copy tentative evidence, or record a diagnostic.
        context_calls = {
            "for_merge": ["MergeFacts"],
            "conditional_evidence": ["copy", "copy", "isinstance", "self._cache.copy"],
            "unknown": ["unresolved"],
        }
        if self.VERSION >= 7:
            context_calls["required"] = ["self.unknown"]
        methods = (ast.FunctionDef, ast.AsyncFunctionDef)
        public_methods = [node for node in accessor.body if isinstance(node, methods) and not node.name.startswith("_")]
        self.assertCountEqual([node.name for node in public_methods], ["at_merge", *context_calls])
        private_methods = {node.name for node in accessor.body if isinstance(node, methods) and node.name.startswith("_")}
        # The constructor stores identity, diagnostics and the private transport.
        # Only the tentative copy can replace its diagnostic buffers and transport.
        stores = {
            "__init__": ["self." + field for field in (
                "number", "squash", "head", "cutoff", "_read", "repository", "prefix", "problems", "notes", "_cache")],
            "conditional_evidence": ["facts.problems", "facts.notes", "facts._cache",
                                     "facts._read", "facts._read.unreadable"],
        }
        transport_routes = {
            "__init__": ["(self._read, self.repository)", "(read, repository)"],
            "for_merge": ["MergeFacts(self._read, self.repository, self.problems, self.notes, merge, head, cutoff, self._cache)"],
            "conditional_evidence": ["isinstance(self._read, GitHub)", "facts._read = copy(self._read)",
                                     "copy(self._read)", "facts._read.unreadable"],
            "_rows": ["read_rows(self._read, self.prefix + endpoint, self.problems)"],
            "_object_at": ["self._read(self.prefix + endpoint)"],
            "_record_at": ["self._read(path)"],
        }
        if self.VERSION >= 7:
            stores["__init__"].append("self.unordered_witness")
            stores["conditional_evidence"].append("facts.unordered_witness")
            stores["_unordered"] = ["self.unordered_witness"]
        for node in accessor.body:
            if not isinstance(node, methods):
                bindings = [name.id for name in ast.walk(node) if isinstance(name, ast.Name)
                            and isinstance(name.ctx, ast.Store)]
                self.assertEqual(bindings, [], "Class assignments must not expose or replace fact readers")
                continue
            stored = [ast.unparse(expr) for expr in ast.walk(node)
                      if isinstance(expr, ast.Attribute) and isinstance(expr.ctx, ast.Store)]
            self.assertCountEqual(stored, stores.get(node.name, []), node.name)
            uses = [ast.unparse(expr) for expr in ast.walk(node) if any(
                (isinstance(ref, ast.Name) and ref.id == "read")
                or (isinstance(ref, ast.Attribute) and ref.attr == "_read")
                for ref in ast.iter_child_nodes(expr))]
            self.assertCountEqual(uses, transport_routes.get(node.name, []), node.name)
            if node.name == "__init__":
                self.assertFalse(any(isinstance(expr, ast.Call) for expr in ast.walk(node)),
                                 "Construction binds the reader and context without issuing reads")
            if node.name != "at_merge":
                for expr in ast.walk(node):
                    for ref in ast.iter_child_nodes(expr):
                        if isinstance(ref, ast.Attribute) and ref.attr in private_methods:
                            self.assertTrue(isinstance(expr, ast.Call) and expr.func is ref,
                                            "A private reader escapes its call site: " + ast.unparse(expr))
        public = {node.name: node for node in public_methods}
        for name, expected in context_calls.items():
            calls = [ast.unparse(expr.func) for expr in ast.walk(public[name]) if isinstance(expr, ast.Call)]
            self.assertCountEqual(calls, expected, name)

        # Pin where the raw reader is constructed, forwarded, or used for live
        # event data. Every merge-time consumer gets facts through at_merge.
        routes = {
            "read_rows": ["read(path)"],
            "_red_incident": ["read(path + suffix)"],
            "_open_records": ["read_rows(read, 'repos/%s/issues?labels=%s&state=open' % (repository, LABEL), problems)"],
            "_push_commits": ["read('%s?per_page=%d&page=%d' % (path, PER_PAGE, page))"],
            "_on_push": ["_push_commits(event, read, repository, problems)",
                         "MergeFacts(read, repository, problems, notes)"],
            "_on_workflow_run": ["_red_incident(observed, repository, default_branch, read, problems)",
                                 "MergeFacts(read, repository, problems, [])"],
            "decide": ["_event_records(event_name, event, read, notes, problems)"],
            "_event_records": ["_open_records(read, repository, problems)"] * (1 if self.VERSION >= 7 else 2) + [
                "_on_push(event, read, repository, default_branch, notes, problems)",
                "_on_workflow_run(event, read, repository, default_branch, open_records, problems)",
            ],
            "main": ["github = GitHub(push=event_name == 'push')", "GitHub(push=event_name == 'push')",
                     "_event_records(event_name, event, github, notes, problems)",
                     "github.post", "github.unreadable", "github.unreadable"],
        }
        if self.VERSION >= 8:
            routes["_red_incident"] = ["read(location)"]
        private_readers = {"_read", "_cache"} | (private_methods - {"__init__"})
        for node in tree.body:
            if node is accessor:
                continue
            name = getattr(node, "name", None)
            uses = []
            for expr in ast.walk(node):
                if isinstance(expr, ast.Attribute):
                    self.assertNotIn(expr.attr, private_readers, ast.unparse(expr))
                if isinstance(expr, ast.Name) and expr.id == "subprocess":
                    self.assertEqual(name, "GitHub", "Only the GitHub transport runs gh")
                if any(isinstance(ref, ast.Name) and ref.id in {"read", "read_rows", "github", "GitHub"}
                       for ref in ast.iter_child_nodes(expr)):
                    uses.append(ast.unparse(expr))
            self.assertCountEqual(uses, routes.get(name, []), name)

    def test_reader_boundary_rejects_unregistered_routes(self):
        for consumer, extra in (
            ("_event_records", "_on_push(event, read, repository, default_branch, notes, problems, read)"),
            ("_judge_pull", "fetch = facts._object_at"),
            ("_judge_pull", "GitHub()('/pulls/54/merge-description')"),
        ):
            with self.subTest(consumer=consumer, extra=extra):
                tree = ast.parse(self.text(SCRIPT))
                definitions = {node.name: node for node in tree.body if isinstance(node, (ast.ClassDef, ast.FunctionDef))}
                definitions[consumer].body.extend(ast.parse(extra).body)
                with self.assertRaises(AssertionError):
                    self.assert_reader_boundary(tree, definitions["MergeFacts"])

        for method, extra in (
            (None, "def read_description(self, merge): return self._pull_snapshot(merge.number)"),
            (None, "read_description = _pull_snapshot"),
            (None, "unknown = _pull_snapshot"),
            (None, "_snapshot = _pull_snapshot"),
            ("__init__", "self.read_description = self._pull_snapshot"),
            ("__init__", "setattr(self, 'read_description', self._pull_snapshot)"),
            ("for_merge", "self._pull_snapshot(merge.number)"),
            ("unknown", "return self._read"),
            ("unknown", "return unresolved(self.problems, reason, transport=self._read)"),
        ):
            with self.subTest(method=method, extra=extra):
                tree = ast.parse(self.text(SCRIPT))
                accessor = next(node for node in tree.body if getattr(node, "name", None) == "MergeFacts")
                target = accessor if method is None else next(node for node in accessor.body if getattr(node, "name", None) == method)
                target.body.extend(ast.parse(extra).body)
                with self.assertRaises(AssertionError):
                    self.assert_reader_boundary(tree, accessor)

        tree = ast.parse(self.text(SCRIPT))
        main = next(node for node in tree.body if getattr(node, "name", None) == "main")
        binding, = [stmt for stmt in main.body if isinstance(stmt, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == "github" for target in stmt.targets)]
        binding.value = ast.Call(func=ast.Name(id="attach_metadata", ctx=ast.Load()), args=[binding.value], keywords=[])
        accessor = next(node for node in tree.body if getattr(node, "name", None) == "MergeFacts")
        with self.assertRaises(AssertionError):
            self.assert_reader_boundary(tree, accessor)

    def test_unreadable_association_is_not_evidence_of_a_direct_push(self):
        associations = self.api[f"{self.prefix}/commits/{self.squash}/pulls"]
        for unreadable in ({"merged_at": None}, dict(self.pr, merged_at="unknown")):
            with self.subTest(unreadable=unreadable):
                associations[:] = [unreadable]
                self.replay(incomplete="unresolved PR association")

    def test_confirmed_merge_survives_unreadable_sibling_associations(self):
        associations = self.api[f"{self.prefix}/commits/{self.squash}/pulls"]
        self.statuses.clear()
        for rows in ([self.pr, {"merged_at": None}], [{"merged_at": None}, self.pr]):
            with self.subTest(rows=rows):
                associations[:] = rows
                self.replay(missing=("reviewer",), incomplete="unresolved PR association")

    def test_merge_event_uniqueness_uses_the_complete_filtered_page(self):
        self.description_response = self.snapshot()
        pull = self.description_response["data"]["repository"]["pullRequest"]
        event, = pull["timelineItems"]["nodes"]
        # Sandbox #198 returned five total timeline items and one filtered merge event.
        pull["timelineItems"] = {"totalCount": 5, "nodes": [event], "pageInfo": {"hasNextPage": False}}
        self.replay()
        for nodes, page in (([], False), ([event, event], False), ([event], True), ([event], None), ([event], 0)):
            with self.subTest(count=len(nodes), next_page=page):
                pull["timelineItems"] = {"nodes": nodes, "pageInfo": {"hasNextPage": page}}
                self.replay(incomplete="unverified merge event")

    def test_incomplete_body_does_not_hide_a_tier_independent_miss(self):
        self.comments.clear()
        self.description_response = self.snapshot()
        pr = self.description_response["data"]["repository"]["pullRequest"]
        del pr["body"]
        self.description_response["errors"] = [{"path": ["repository", "pullRequest", "body"], "message": "cannot read"}]
        self.description_exit = 1
        self.replay(missing=("merge-summary",), incomplete="description: cannot establish content at merge",
                    observation=f"Merged head {self.head}, risk tier indeterminate")

    def test_partial_error_on_edit_timestamp_never_uses_the_current_body(self):
        self.description_response = self.snapshot()
        pull = self.description_response["data"]["repository"]["pullRequest"]
        pull["body"] = self.case_pairs["reverts"]["after_merge"]
        self.description_response["errors"] = [
            {"path": ["repository", "pullRequest", "lastEditedAt"], "message": "cannot read"}
        ]
        self.description_exit = 1
        self.replay(incomplete="description: cannot establish content at merge")

    def test_unscoped_graphql_error_cannot_establish_merge_association(self):
        self.description_response = dict(self.snapshot(), errors=[{"message": "cannot read"}])
        self.description_exit = 1
        self.replay(incomplete="unverified merge event")

    def test_confirmed_revert_survives_an_unreadable_head(self):
        reverted = "a" * 40
        self.pr["body"] += "\n\nReverts: " + reverted
        self.api[f"{self.prefix}/commits/{reverted}/pulls"] = []
        self.api[f"{self.prefix}/git/ref/pull/54/head"]["object"]["sha"] = reverted
        records = [{
            "title": "Miss: escape, revert", "labels": ["miss"],
            "body": ("Merged PR: none\nKind: escape\nCategory: revert\n"
                     f"Observed: #54, merged as {self.squash}, reverted {reverted}, and its body had a `Reverts:` line.\n"
                     "Found by: Merge watch\nBug issue: none\n"),
        }]
        self.replay(incomplete="could not establish merged head", extra_records=records)
        self.replay(rate_limit=f"{self.prefix}/git/ref/pull/54/head",
                    incomplete="rate limited", extra_records=records)
        self.replay(rate_limit=f"{self.prefix}/commits/{reverted}/pulls",
                    incomplete="rate limited", extra_records=records)

    def test_description_edit_time_must_precede_the_merge(self):
        self.last_edit = EARLY
        self.replay()
        for edit in (self.pr["merged_at"], "not a timestamp"):
            with self.subTest(edit=edit):
                self.last_edit = edit
                self.replay(incomplete="description: cannot establish content at merge")

    def test_no_edit_timestamp_must_have_a_readable_empty_edit_history(self):
        for history in (None, {"totalCount": 1}, {"totalCount": False}, {}):
            with self.subTest(history=history):
                self.description_response = self.snapshot()
                pull = self.description_response["data"]["repository"]["pullRequest"]
                pull["userContentEdits"] = history
                self.replay(incomplete="description: cannot establish content at merge")

        # A pre-merge edit timestamp still proves the body when the optional history field fails.
        self.last_edit = EARLY
        self.description_response = self.snapshot()
        pull = self.description_response["data"]["repository"]["pullRequest"]
        pull.pop("userContentEdits")
        self.description_response["errors"] = [
            {"path": ["repository", "pullRequest", "userContentEdits"], "message": "cannot read"}
        ]
        self.description_exit = 1
        self.replay()

    def assert_waiver_contract(self, doc):
        self.assertIn("Verify waiver eligibility under `docs/agents/review.md`, Waivers, and encode the result under On the PR.", doc)
        self.assertNotIn("The Merge summary's writer checks waiver eligibility before merge.", doc)
        self.assertNotIn("It doesn't check a condition a review bot's subsection", doc)

    def test_merge_watch_contract_uses_policy_homes(self):
        tree = ast.parse(self.text(SCRIPT))
        doc = " ".join(ast.get_docstring(tree).split())
        self.assert_waiver_contract(doc)  # #229 row 31.
        definitions = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
        declared = ast.get_docstring(definitions["_declared_missing"])
        self.assertIn("`docs/agents/review.md`, Minimum reviews", declared)  # Row 35.
        self.assertNotIn("including reviews above the minimum", declared)
        not_found = ast.get_docstring(definitions["NotFound"])
        self.assertIn("missing-record predicate in the Merge watch module contract", not_found)  # Row 51.
        self.assertNotIn("HTTP 404", not_found)
        self.assertIn("HTTP 404 with the message `Not Found`", doc)
        self.assertIn("Any other answer, a missing ref's 404 among them, is a read that failed", doc)
        self.assertIn("For categories and format, use `docs/agents/issue-tracker.md`, Miss records.", doc)  # Row 62.
        self.assertNotIn("records an escape, `revert`, naming the reverted commit's PR", doc)
        self.assertIn("Select required kinds under `docs/agents/review.md`, Minimum reviews.", doc)  # Row 67.
        self.assertIn("For an unused low slot, see `docs/agents/review.md`, On the PR.", doc)
        self.assertNotIn("From v5, check each listed bot and Reviewer as well as the tier minimum", doc)
        self.assertEqual(doc.count("Every merge-time fact is read at merge or reported INCOMPLETE."), 1)

    def test_inherited_evidence_on_v5_and_v6_bases_and_unknown_future_base(self):
        for version in range(5, self.VERSION + 1):
            with self.subTest(version=version):
                self.api[self.record_path] = self.record.replace("version: 5", f"version: {version}")
                self.replay()
                status = self.statuses.pop()
                self.replay(missing=("reviewer",))
                self.statuses.append(status)
        future = self.VERSION + 1
        self.api[self.record_path] = self.record.replace("version: 5", f"version: {future}")
        self.replay(incomplete=f"unsupported historical version {future}")


    pair_handlers = {
        "association": pair_association,
        "merged_head": pair_merged_head,
        "merge_time": pair_merge_time,
        "risk": pair_description,
        "reverts": pair_description,
        "comment_body": pair_comment_body,
        "reviewer_status": pair_reviewer_status,
        "reviewer_review": pair_reviewer_review,
        "copilot_review": pair_copilot_review,
        "copilot_check": pair_copilot_check,
        "policy": pair_policy,
        "merged_change": pair_merged_change,
    }


def _register_merge_time_pair(fact):
    def run_pair(self):
        self.pair_handlers[fact](self, self.case_pairs[fact])

    setattr(VersionSixHistoricalPolicy, "test_merge_time_pair_" + fact, run_pair)


for _fact in VersionSixHistoricalPolicy.case_pairs:
    _register_merge_time_pair(_fact)


DraftHistoricalPolicy = draft_counterparts.draft_class(
    VersionSixHistoricalPolicy,
    name="DraftHistoricalPolicy",
    exclude=("test_merge_watch_contract_uses_policy_homes",),
)


class VersionFivePush(PushAndOpenRecords, support.TempDirCase):
    watch = watch_v5


class OpenRecordsFromVersionSeven(OpenRecordFailures, support.TempDirCase):
    def test_unknown_open_records_suppress_all_writes(self):
        for version in store.Store(support.REAL_STORE).versions():
            if version >= 7:
                with self.subTest(version=version):
                    self.watch = _load_watch(version)
                    self.check_unknown_open_records()


class OpenRecordsFromVersionEight(DeduplicationReads, support.TempDirCase):
    def test_each_failed_read_of_a_readable_deduplication_case(self):
        for version in store.Store(support.REAL_STORE).versions():
            if version >= 8:
                with self.subTest(version=version):
                    self.watch = _load_watch(version)
                    self.check_deduplication_reads()
                    self.check_unverifiable_runs()


class WorkflowPermissions(unittest.TestCase):
    """v4 and v5 grant six permissions. v5 needs Actions read to identify the check producer."""

    five = (
        "\npermissions:\n  contents: read\n  pull-requests: read\n  issues: write\n"
        "  checks: read\n  statuses: read\n\n"
    )

    def template(self, version):
        return support.read_text(os.path.join(
            support.REAL_STORE, version, "templates", "dot-github", "workflows", "merge-watch.yml"))

    def test_version_four_grants_exactly_six(self):
        workflow = self.template("4")
        self.assertIn("# Exactly these six;", workflow)
        self.assertIn(self.five.rstrip("\n") + "\n  actions: read\n\n", workflow)

    def test_version_five_can_read_the_linked_actions_run(self):
        workflow = self.template("5")
        section = workflow.split("\npermissions:\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual(section, self.five.split("permissions:\n", 1)[1].strip("\n") + "\n  actions: read")
        self.assertEqual(workflow.count("permissions:"), 1)


if __name__ == "__main__":
    unittest.main()
