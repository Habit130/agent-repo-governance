"""Fail each read of a fully readable open-record decision at the workflow entry."""

from collections import Counter
from itertools import chain
import contextlib
import io
import json
import os
from pathlib import Path
from unittest import mock

from merge_watch_history import merged_pr_snapshot, saved_pr_head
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


def workflow_run_cases():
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
        # Reruns retain their source. Attempt 1 is deliberately unavailable.
        case["github"][RUN].update({"run_attempt": 2, field: other})
        yield f"unrelated run: {field}", case, 1

    case = case_file("v8/continuing-red-branch.json")
    case["github"][OPEN] = []
    yield "no open red record", case, 1

    for source in ("cases/open-pr-is-not-a-record.json", "cases/red-push-run-while-a-record-is-open.json",
                   "v3/existing-record.json"):
        case = case_file("v8/continuing-red-branch.json")
        original = case_file(source)
        issues = original["github"][OPEN]
        case["github"][OPEN] = issues
        # Supply fields omitted by the older recordings at v8's evidence boundary.
        for issue in issues:
            if "pull_request" in issue:
                issue["pull_request"] = {"url": f"https://api.github.com/{PREFIX}/pulls/42"}
        if source == "v3/existing-record.json":
            issues[0]["labels"] = ["miss"]
            case["github"][PREFIX + "/actions/runs/101"] = dict(original["event"]["workflow_run"], id=101)
            yield "matching cancelled run", case, 0
        else:
            yield source + " with readable association", case, 1


def push_cases():
    # One push repeats both its revert and missing-review records. Reuse the
    # historical merge witnesses that v6+ needs to recognize this squash.
    case = case_file("v5/qualified-copilot.json")
    case["event_name"] = "push"
    event, api = case["event"], case["github"]
    prefix = "repos/" + event["repository"]["full_name"]
    squash, reverted = event["after"], "a" * 40
    pr, = api[f"{prefix}/commits/{squash}/pulls"]
    number, head = pr["number"], pr["head"]["sha"]
    pr["body"] = f"Risk: low — ordinary change\n\nReverts: {reverted}"
    api[f"{prefix}/pulls/{number}/merge-description"] = merged_pr_snapshot(pr)
    api[f"{prefix}/git/ref/pull/{number}/head"] = saved_pr_head(pr)
    old = dict(pr, number=37, merge_commit_sha=reverted)
    api[f"{prefix}/commits/{reverted}/pulls"] = [old]
    api[f"{prefix}/pulls/37/merge-description"] = merged_pr_snapshot(old)
    api[f"{prefix}/issues/{number}/comments"] = []
    records = []
    for merged, kind, category, observed in (
        ("#37", "escape", "revert", f"#{number}, merged as {squash}, reverted {reverted}, "
         "and its body had a `Reverts:` line."),
        (f"#{number}", "process miss", "missing-review", f"Merged head {head}, declared low, lacks: merge-summary."),
    ):
        title = f"Miss: {kind}, {category} in {merged}"
        records.append({"title": title, "labels": ["miss"], "body": (
            f"Merged PR: {merged}\nKind: {kind}\nCategory: {category}\nObserved: {observed}\n"
            "Found by: Merge watch\nBug issue: none\n")})
    for n in (0, 1, 2):
        api[open_record_list(case)] = records[:n]
        yield f"repeat squash with {n} open records", case, 2 - n

    # An earlier incomplete lookup could have posted the same revert without
    # its PR number. A readable rerun must recognize that record as well.
    attributed = records[0]
    api[open_record_list(case)] = [dict(attributed, title=attributed["title"].removesuffix(" in #37"),
                                      body=attributed["body"].replace("Merged PR: #37", "Merged PR: none"))]
    yield "repeat squash after attribution recovers", case, 1

    # A failed evidence read can narrow a missing-review observation. Register
    # the full readable record, then sweep both the bot and Reviewer reads.
    pr["body"] = pr["body"].replace("Risk: low", "Risk: high")
    api[f"{prefix}/pulls/{number}/merge-description"] = merged_pr_snapshot(pr)
    api[f"{prefix}/commits/{head}/statuses"] = []
    api[f"{prefix}/pulls/{number}/reviews"] = []
    full = dict(records[1], body=records[1]["body"].replace(
        "declared low, lacks: merge-summary", "declared high, lacks: bot-1, reviewer, merge-summary"))
    api[open_record_list(case)] = [attributed, full]
    yield "repeat high squash with multiple missing reviews", case, 0
    # If a later run can establish another missing kind, the older subset
    # alone cannot account for the full observation.
    subset = dict(full, body=full["body"].replace("bot-1, reviewer, ", ""))
    api[open_record_list(case)] = [attributed, subset]
    yield "newly proven review kinds", case, 1

    for other in (
        dict(full, title=full["title"].replace(f"#{number}", "#17"),
             body=full["body"].replace(f"Merged PR: #{number}", "Merged PR: #17")),
        dict(full, body=full["body"].replace(head, "f" * 40)),
        dict(full, body=full["body"].replace("declared high", "declared medium")),
    ):
        api[open_record_list(case)] = [attributed, other]
        yield "different PR, head or known declaration: " + other["body"].splitlines()[3], case, 1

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
                                      ("conclusion", "unrecognized", True),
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
        for label, case, expected_count in chain(workflow_run_cases(), push_cases()):
            with self.subTest(case=label):
                self.sweep(label, case, expected_count)
