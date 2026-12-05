"""Fail each read of a fully readable open-record decision at the workflow entry."""

from collections import Counter
import contextlib
import io
import json
import os
from pathlib import Path
from unittest import mock

from merge_watch_push import FIXTURES, PREFIX, case_file

OPEN = PREFIX + "/issues?labels=miss&state=open"
RUN = PREFIX + "/actions/runs/100"


def open_record_list(case):
    return "repos/%s/issues?labels=miss&state=open" % case["event"]["repository"]["full_name"]


def recorded_open_record_cases():
    for path in sorted(FIXTURES.rglob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(case, dict) or case.get("event_name") not in ("push", "workflow_run"):
            continue
        if case["github"].get(open_record_list(case)):
            yield str(path.relative_to(FIXTURES)), case


def coverage_cases():
    # With no associations the newer historical-facts reader can establish the
    # negative cases too. Keep both the earlier-attempt and explicit-attempt reads.
    for attempt_link, old_red in ((False, True), (False, False), (True, True), (True, False)):
        case = case_file("v8/continuing-red-branch.json")
        api = case["github"]
        old = api[RUN]
        api[RUN + "/attempts/1"] = dict(old, conclusion="failure" if old_red else "success")
        api[RUN] = dict(old, run_attempt=2, conclusion="success")
        if attempt_link:
            issue, = api[OPEN]
            issue["body"] = issue["body"].replace("/runs/100 ", "/runs/100/attempts/1 ")
        yield f"explicit={attempt_link}, prior red={old_red}", case, int(not old_red)

    for field, other in (("head_sha", "a" * 40), ("head_branch", "topic"),
                         ("event", "workflow_dispatch"), ("path", ".github/workflows/merge-watch.yml")):
        case = case_file("v8/continuing-red-branch.json")
        case["github"][RUN][field] = other
        yield f"unrelated run: {field}", case, 1

    case = case_file("v8/continuing-red-branch.json")
    case["github"][OPEN] = []
    yield "no open red record", case, 1

    case = case_file("cases/push-without-pr.json")
    case["github"][OPEN] = [dict(case["expected"][0], labels=["miss"])]
    yield "repeat direct push", case, 0


class DeduplicationReads:
    def run_event(self, case, failed_index=None):
        reads, posts = [], Counter()

        def read(path):
            reads.append(path)
            if len(reads) == failed_index:
                raise self.watch.ReadError(path)
            if path in case.get("not_found", ()):
                raise self.watch.NotFound(path)
            if path not in case["github"]:
                raise self.watch.ReadError(path)
            return case["github"][path]

        def post(repository, record):
            category, = [line for line in record["body"].splitlines() if line.startswith("Category: ")]
            posts[category] += 1
            return True

        event_file = Path(self.path("event.json"))
        event_file.write_text(json.dumps(case["event"]), encoding="utf-8")
        github = mock.Mock(side_effect=read, unreadable=[])
        github.post.side_effect = post
        output = io.StringIO()
        with mock.patch.object(self.watch, "GitHub", return_value=github), \
                mock.patch.dict(os.environ, GITHUB_EVENT_NAME=case["event_name"], GITHUB_EVENT_PATH=str(event_file)), \
                contextlib.redirect_stdout(output):
            code = self.watch.main(["--post"])
        return code, output.getvalue(), reads, posts

    def sweep(self, label, case, expected_count=None):
        code, output, reads, baseline = self.run_event(case)
        if expected_count is not None:
            self.assertEqual(code, 0, output)
            self.assertEqual(sum(baseline.values()), expected_count, output)
            self.assertIn(open_record_list(case), reads)
        if code or open_record_list(case) not in reads:
            return
        for index, path in enumerate(reads, 1):
            with self.subTest(case=label, read=path, call=index):
                failed, diagnostic, attempted, posted = self.run_event(case, index)
                self.assertEqual(attempted[:index], reads[:index])
                self.assertEqual(failed, 1, diagnostic)
                self.assertIn("INCOMPLETE ", diagnostic)
                self.assertFalse(posted - baseline, diagnostic)

    def check_unverifiable_runs(self):
        for field, invalid, exact in (("id", 9, False), ("head_sha", None, False),
                                      ("conclusion", None, True), ("conclusion", "", True),
                                      ("run_attempt", None, False), ("run_attempt", 2, True)):
            with self.subTest(field=field, value=invalid, exact=exact):
                case = case_file("v8/continuing-red-branch.json")
                api = case["github"]
                path = RUN
                if exact:
                    path += "/attempts/1"
                    issue, = api[OPEN]
                    issue["body"] = issue["body"].replace("/runs/100 ", "/runs/100/attempts/1 ")
                api[path] = dict(api[RUN], conclusion="success")
                api[path][field] = invalid
                code, output, _, posts = self.run_event(case)
                self.assertEqual(code, 1, output)
                self.assertIn("INCOMPLETE " + path, output)
                self.assertFalse(posts, output)

    def check_deduplication_reads(self):
        for label, case in recorded_open_record_cases():
            with self.subTest(case=label):
                required = 0 if label == "v8/continuing-red-branch.json" else None
                self.sweep(label, case, required)
        for label, case, expected_count in coverage_cases():
            with self.subTest(case=label):
                self.sweep(label, case, expected_count)
