"""Offline replays at the GitHub read, local registration and queue boundaries of wait-on-pr."""

import argparse
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "machine" / "scripts"))
sys.path.insert(0, str(ROOT / "machine" / "skills" / "wait-on-pr"))
from machinelib import AGENT
import wait_on_pr as wait

RECORD = json.loads((ROOT / "tests/fixtures/wait-on-pr/pr-268.json").read_text())


def page(nodes):
    return {"nodes": nodes, "pageInfo": {"hasNextPage": False, "endCursor": None}}


def github(nit=False, reply=False, resolved=False):
    thread = {"id": RECORD["thread"], "isResolved": resolved, "comments": page([
        {"id": comment, "lastEditedAt": None}
        for comment in ([RECORD["nit"], RECORD["reply"]] if reply else [RECORD["nit"]])])}
    commit = {"oid": RECORD["head"], "status": {"contexts": [RECORD["status"]]}}
    return {"id": "PR_268", "state": "OPEN", "headRefOid": RECORD["head"],
            "commits": {"nodes": [{"commit": commit}]},
            "reviews": page([RECORD["nit_review"]] if nit else []),
            "reviewThreads": page([thread] if nit else []), "comments": page([])}


def snapshot(raw):
    return wait.snapshot(lambda *_: {"repository": {"pullRequest": raw}}, "owner/repo", 268)


class Changes(unittest.TestCase):
    def test_268_same_head_nit_reply_and_resolution_each_wake(self):
        before = snapshot(github())
        nit = snapshot(github(nit=True))
        reply = snapshot(github(nit=True, reply=True))
        resolved = snapshot(github(nit=True, reply=True, resolved=True))
        for previous, current in ((before, nit), (nit, reply), (reply, resolved)):
            self.assertEqual(wait.event(previous, current), "change")
        self.assertIsNone(wait.event(resolved, resolved))

    def test_head_status_issue_comment_add_and_edit_and_exclusions(self):
        baseline = snapshot(github())
        raw = github()
        raw["headRefOid"] = raw["commits"]["nodes"][0]["commit"]["oid"] = "a" * 40
        self.assertEqual(wait.event(baseline, snapshot(raw)), "change")
        raw = github()
        raw["commits"]["nodes"][0]["commit"]["status"] = None
        self.assertEqual(wait.event(baseline, snapshot(raw)), "change")
        raw = github()
        raw["comments"] = page([{"id": "C1", "lastEditedAt": None}])
        added = snapshot(raw)
        self.assertEqual(wait.event(baseline, added), "change")
        raw["comments"]["nodes"][0]["lastEditedAt"] = "2026-11-24T05:00:00Z"
        self.assertEqual(wait.event(added, snapshot(raw)), "change")
        for field in ("checkSuites", "labels", "body", "reactions"):
            with self.subTest(field=field):
                changed = github()
                changed[field] = "new"
                self.assertIsNone(wait.event(baseline, snapshot(changed)))
                self.assertNotIn(field, wait.QUERY)

    def test_terminal_baseline_distinguishes_merge_and_close(self):
        for state in ("MERGED", "CLOSED"):
            self.assertEqual(wait.event(None, snapshot({"state": state})), state.lower())

    def test_nested_replies_after_first_page(self):
        raw = github(nit=True)
        raw["reviewThreads"]["nodes"][0]["comments"]["pageInfo"] = {"hasNextPage": True, "endCursor": "next"}
        def fetch(query, variables):
            if "after" in variables:
                self.assertEqual(variables, {"id": RECORD["thread"], "after": "next"})
                self.assertIn("PullRequestReviewThread", query)
                return {"node": {"comments": page([{"id": RECORD["reply"], "lastEditedAt": None}])}}
            return {"repository": {"pullRequest": raw}}
        self.assertEqual(wait.snapshot(fetch, "owner/repo", 268), snapshot(github(nit=True, reply=True)))


class GitHubReads(unittest.TestCase):
    def test_replacement_stops_pagination_before_the_next_request(self):
        raw = github(nit=True)
        raw["reviews"]["pageInfo"] = {"hasNextPage": True, "endCursor": "next"}
        requests = []
        def fetch(query, variables):
            requests.append(variables)
            return {"repository": {"pullRequest": raw}}
        with self.assertRaises(wait.Replaced):
            wait.snapshot(fetch, "owner/repo", 268, active=lambda: not requests)
        self.assertEqual(len(requests), 1)

    def test_wrong_default_account_cannot_read_the_pr(self):
        result = subprocess.CompletedProcess([], 0, "another-login\n")
        with mock.patch.object(subprocess, "run", return_value=result) as run:
            with self.assertRaisesRegex(wait.ReadFailure, "agent account"):
                wait.github_read("gh", "owner/repo", 268, float("inf"))
        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][-3:], ["user", "--jq", ".login"])

    def test_normal_login_and_pr_read_use_the_same_gh(self):
        result = {"data": {"repository": {"pullRequest": {"state": "MERGED"}}}}
        outputs = [subprocess.CompletedProcess([], 0, AGENT + "\n"),
                   subprocess.CompletedProcess([], 0, json.dumps(result))]
        with mock.patch.object(subprocess, "run", side_effect=outputs) as run:
            self.assertEqual(wait.github_read("/installed/gh", "owner/repo", 268, float("inf")), {"state": "MERGED"})
        self.assertEqual([call.args[0][:5] for call in run.call_args_list],
                         [["/installed/gh", "api", "--hostname", "github.com", route] for route in ("user", "graphql")])

    def test_account_overrides_refused_before_github_runs(self):
        env = {"HOME": "/fixture-home", "XDG_CONFIG_HOME": "/fixture-config"}
        for name in ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_CONFIG_DIR"):
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, "agent account"):
                    wait.github_cli(dict(env, **{name: "/fixture-other"}))
        with mock.patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "gh unavailable"):
                wait.github_cli(dict(env, GH_CONFIG_DIR="/fixture-config/gh"))


class WaitLifecycle(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.slot = wait.Slot(Path(self.temp.name), "owner/repo", 268, "12345678-1234-4321-8765-123456789012")
        self.time = 0
        self.sent = []
        self.reads = []

    def sleep(self, seconds):
        self.time += seconds

    def replay(self, observations, kind="copilot", send=None, sleep=None):
        def read(deadline, active):
            self.reads.append(self.time)
            observation = observations[min(len(self.reads) - 1, len(observations) - 1)]
            if isinstance(observation, Exception):
                raise observation
            return snapshot(observation)
        def queue(message):
            self.sent.append(message)
            return send(message) if send else "queue exited 0; resume unconfirmed"
        return wait.watch(self.slot, kind, read, queue, clock=lambda: self.time, sleep=sleep or self.sleep)

    def command(self, identity, *arguments):
        output = StringIO()
        with mock.patch.dict(wait.os.environ, identity, clear=True), \
                mock.patch.object(wait, "private_root", return_value=Path(self.temp.name)), \
                mock.patch.object(sys, "argv", ["wait_on_pr.py", *arguments]), redirect_stdout(output):
            wait.main()
        return output.getvalue()

    def assert_skill_commands(self, skill):
        parser = wait.build_parser()
        commands, = (a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        options = {flag for name in ("arm", "stop") for action in commands.choices[name]._actions
                   for flag in action.option_strings if flag.startswith("--") and flag != "--help"}
        self.assertEqual(set(re.findall(r"--[a-z][\w-]*", skill)), options)
        examples = re.findall(r'wait_on_pr\.py" ([^\n]+)', skill)
        self.assertEqual({line.split()[0] for line in examples}, {"arm", "stop"})
        variants = re.findall(r"`([\w-]+ OWNER/REPO NUMBER [^`\n]+)`", skill)
        for example in examples + variants:
            argv = example.split()
            samples = {"OWNER/REPO": "org/repo", "NUMBER": "1", "KIND": "merge", "UUID": self.slot.thread}
            parser.parse_args([samples.get(arg, arg) for arg in argv])

        durations = {kind: int(count) * {"minutes": 60, "hours": 3600}[unit]
                     for kind, count, unit in re.findall(r"\| `([\w-]+)` \| (\d+) (minutes|hours) \|", skill)}
        self.assertEqual(durations, wait.DURATIONS)
        harnesses = set(re.findall(r"`--harness ([\w-]+)`", skill))
        self.assertEqual(harnesses, set(wait.IDENTITIES))
        for name in ("arm", "stop"):
            self.assertEqual(harnesses, set(commands.choices[name]._option_string_actions["--harness"].choices))

    def test_skill_matches_the_wait_cli(self):
        skill = Path(wait.__file__).with_name("SKILL.md").read_text()
        self.assert_skill_commands(skill)
        without_merge = "\n".join(line for line in skill.splitlines() if not line.startswith("| `merge` |"))
        for changed in (skill.replace("--notice", "--unknown"), without_merge):
            with self.assertRaises(AssertionError):
                self.assert_skill_commands(changed)

    def test_skill_matches_live_notices_and_receipts(self):
        skill = Path(wait.__file__).with_name("SKILL.md").read_text()
        output = StringIO()
        with redirect_stdout(output):
            nonce = self.replay([wait.ReadFailure("offline"), github(), github(nit=True)])
        registration, baseline, recheck, armed = output.getvalue().splitlines()
        for prefix, line in (("Registration nonce=", registration), ("Baseline unavailable", baseline),
                             ("Recheck GitHub", recheck), ("Armed", armed)):
            self.assertTrue(line.startswith(prefix), line)
            self.assertIn("`" + prefix + ("UUID" if prefix.endswith("=") else "") + "`", skill)
        message = self.sent[0].split(" (read failures:")[0]
        pattern = message.replace(self.slot.pr, "OWNER/REPO#NUMBER").replace(nonce, "UUID").replace("change", "EVENT")
        self.assertIn("`" + pattern + "`", skill)

        def stop(*flags):
            return self.command({"CODEX_THREAD_ID": self.slot.thread}, "stop", "owner/repo", "268", *flags).strip()

        events = {stop("--notice", nonce)}
        for result in (stop("--notice", nonce), stop()):
            self.assertIn("`" + result + "`", skill)
        for observations in ([{"state": "MERGED"}], [{"state": "CLOSED"}], [github()]):
            with redirect_stdout(StringIO()):
                nonce = self.replay(observations)
            events.add(stop("--notice", nonce))
        receipt_row, = (line for line in skill.splitlines() if line.startswith("| Validated event |"))
        self.assertEqual(set(re.findall(r"`([a-z]+)`", receipt_row)), events)

    def test_native_and_queued_completion_are_isolated_for_the_same_uuid_and_pr(self):
        codex = {"CODEX_THREAD_ID": self.slot.thread}
        native = {"ANTIGRAVITY_CONVERSATION_ID": self.slot.thread}
        arm = ("arm", "owner/repo", "268", "role")
        stop = ("stop", "owner/repo", "268")
        result = subprocess.CompletedProcess([], 0, "--thread --message --resume")
        with mock.patch.object(wait, "github_cli", return_value="gh"), \
                mock.patch.object(wait, "github_read", return_value={"state": "MERGED"}), \
                mock.patch.object(subprocess, "run", return_value=result) as run:
            output = self.command(native, *arm, "--harness", "antigravity")
            run.assert_not_called()
            notice, = [line for line in output.splitlines() if line.startswith("wait-on-pr ")]
            self.assertIn("owner/repo#268 event=merged nonce=", notice)
            native_nonce = notice.split("nonce=")[1]
            self.command(codex, *arm)
            help_call, send_call = run.call_args_list
            self.assertEqual(help_call.args[0], [wait.CODEX, "queue", "--help"])
            queued = send_call.args[0]
            self.assertEqual(queued[:5], [wait.CODEX, "queue", "--thread", self.slot.thread, "--message"])
            self.assertEqual(queued[-1], "--resume")
            codex_nonce = queued[5].split("nonce=")[1]
        self.assertTrue(self.slot.receipt(codex_nonce).is_file())  # Existing Codex slot on disk.
        self.assertEqual(self.command(native, *stop, "--harness", "antigravity", "--notice", codex_nonce).strip(), "late or duplicate")
        self.assertEqual(self.command(native, *stop, "--harness", "antigravity", "--notice", native_nonce).strip(), "merged")
        self.assertEqual(self.command(native, *stop, "--harness", "antigravity", "--notice", native_nonce).strip(), "late or duplicate")
        self.assertEqual(self.command(codex, *stop, "--notice", codex_nonce).strip(), "merged")

    def test_missing_invalid_or_conflicting_identity_cannot_arm_or_stop(self):
        codex = {"CODEX_THREAD_ID": self.slot.thread}
        native = {"ANTIGRAVITY_CONVERSATION_ID": self.slot.thread}
        self.slot.start()
        active = self.slot.current()
        for env, harness in (({}, "antigravity"), (codex, "antigravity"), (native, "codex"),
                             (dict(codex, **native), "antigravity"), (dict(codex, **native), "codex"),
                             ({"ANTIGRAVITY_CONVERSATION_ID": "invalid"}, "antigravity")):
            for action in ("stop", "arm"):
                args = [action, "owner/repo", "268"] + (["role"] if action == "arm" else [])
                with self.subTest(env=env, args=args), redirect_stderr(StringIO()), \
                        mock.patch.object(wait, "Slot", side_effect=AssertionError), \
                        self.assertRaises(SystemExit):
                    self.command(env, *args, "--harness", harness)
        self.assertEqual(self.slot.current(), active)

    def test_native_deadline_cuts_off_pagination_and_discards_late_results(self):
        identity = {"ANTIGRAVITY_CONVERSATION_ID": self.slot.thread}
        for state in ("OPEN", "MERGED"):
            with self.subTest(state=state):
                self.time = 1_800_000_000
                raw = github() if state == "OPEN" else {"state": state}
                if state == "OPEN":
                    raw["reviews"]["pageInfo"] = {"hasNextPage": True, "endCursor": "next"}
                def run(argv, **options):
                    if "user" in argv:
                        self.time += 890  # Sleep during the account read leaves ten seconds.
                        return subprocess.CompletedProcess(argv, 0, AGENT)
                    self.assertEqual(options["timeout"], 10)
                    self.assertNotIn("after", json.loads(options["input"])["variables"])
                    self.time += 11
                    body = {"data": {"repository": {"pullRequest": raw}}}
                    return subprocess.CompletedProcess(argv, 0, json.dumps(body))
                with mock.patch.object(wait.time, "time", side_effect=lambda: self.time), \
                        mock.patch.object(wait, "github_cli", return_value="gh"), \
                        mock.patch.object(subprocess, "run", side_effect=run) as reads:
                    output = self.command(identity, "arm", "owner/repo", "268", "copilot", "--harness", "antigravity")
                self.assertEqual(reads.call_count, 2)
                self.assertNotIn("Armed", output)
                self.assertEqual(output.count("event=deadline"), 1)

    def test_manual_continue_then_late_notice_leaves_fresh_and_other_conversation_waits(self):
        first = {"ANTIGRAVITY_CONVERSATION_ID": self.slot.thread}
        other = {"ANTIGRAVITY_CONVERSATION_ID": "73408137-3105-4b1f-bf72-da3c7adbf74f"}
        arm = ("arm", "owner/repo", "268", "role", "--harness", "antigravity")
        stop = ("stop", "owner/repo", "268", "--harness", "antigravity")
        def arm_and_suspend(identity):
            started = self.time
            def suspend_once(_):
                self.assertEqual(self.time, started)
                self.sleep(86401)
            with mock.patch.object(wait.time, "time", side_effect=lambda: self.time), \
                    mock.patch.object(wait.time, "sleep", side_effect=suspend_once), \
                    mock.patch.object(wait, "github_read", return_value=snapshot(github())) as reads, \
                    mock.patch.object(wait, "github_cli", return_value="gh"):
                output = self.command(identity, *arm)
            reads.assert_called_once()
            self.assertIn("Armed", output)
            self.assertEqual(output.count("event=deadline nonce="), 1)
            return output.split("event=deadline nonce=")[1].strip()
        old = arm_and_suspend(first)
        independent = arm_and_suspend(other)
        self.assertEqual(self.command(first, *stop).strip(), "stopped")
        fresh = arm_and_suspend(first)
        self.assertEqual(self.command(first, *stop, "--notice", independent).strip(), "late or duplicate")
        self.assertEqual(self.command(first, *stop, "--notice", old).strip(), "late or duplicate")
        self.assertEqual(self.command(first, *stop, "--notice", fresh).strip(), "deadline")
        self.assertEqual(self.command(other, *stop, "--notice", independent).strip(), "deadline")

    def test_own_write_is_in_baseline_failed_read_retries_then_notifies_once(self):
        nonce = self.replay([github(nit=True), github(nit=True), wait.ReadFailure("GitHub timeout"),
                             github(nit=True, reply=True)])
        self.assertEqual(self.reads, [0, 60, 120, 180])
        self.assertEqual(len(self.sent), 1)
        for field in ("owner/repo#268", "change", nonce, "GitHub timeout"):
            self.assertIn(field, self.sent[0])
        self.assertEqual(self.slot.stop(nonce), "change")
        self.assertEqual(self.slot.stop(nonce), "late or duplicate")

    def test_arming_waits_for_a_baseline_and_reports_the_startup_gap(self):
        output = StringIO()
        observed = []
        def read(deadline, active):
            self.reads.append(self.time)
            observed.append(output.getvalue())
            if len(self.reads) == 1:
                raise wait.ReadFailure("GitHub timeout")
            return snapshot(github(nit=True, reply=len(self.reads) > 2))
        with redirect_stdout(output):
            wait.watch(self.slot, "role", read, self.sent.append, clock=lambda: self.time, sleep=self.sleep)
        self.assertEqual(self.reads, [0, 60, 120])
        self.assertNotIn("Armed", observed[0] + observed[1])
        self.assertIn("Armed", observed[2])
        self.assertIn("Recheck GitHub", observed[2])
        self.assertEqual(len(self.sent), 1)

    def test_deadline_wins_when_a_successful_read_crosses_it(self):
        def read(deadline, active):
            if self.time < 840:
                return snapshot(github())
            self.time = 901
            return snapshot(github(nit=True))
        wait.watch(self.slot, "copilot", read, self.sent.append, clock=lambda: self.time, sleep=self.sleep)
        self.assertEqual(len(self.sent), 1)
        self.assertIn("event=deadline", self.sent[0])

    def test_deadline_after_failed_baseline_no_retry_of_an_ambiguous_delivery(self):
        self.assertEqual(wait.DURATIONS, {"codex": 1800, "copilot": 900, "role": 86400, "merge": 86400})
        def ambiguous(message):
            raise subprocess.TimeoutExpired("codex", 10)
        nonce = self.replay([wait.ReadFailure("GitHub timeout")], send=ambiguous)
        self.assertEqual((self.time, self.reads), (900, list(range(0, 900, 60))))
        self.assertEqual(len(self.sent), 1)
        self.assertIn("deadline", self.sent[0])
        self.assertIn("GitHub timeout x15", self.sent[0])
        receipt = json.loads(self.slot.receipt(nonce).read_text())
        self.assertIn("timeout", receipt["outcome"])
        self.slot.deliver(nonce, "copilot", "deadline", {}, self.sent.append)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.slot.stop(nonce), "deadline")

    def test_startup_cleanup_can_only_stop_the_registration_that_printed_its_nonce(self):
        env = {"ANTIGRAVITY_CONVERSATION_ID": self.slot.thread}
        arm = ("arm", "owner/repo", "268", "role", "--harness", "antigravity")
        stop = ("stop", "owner/repo", "268", "--harness", "antigravity", "--registration")
        replacement = []
        def replace_during_first_read(*args):
            with mock.patch.object(wait, "github_read", return_value={"state": "CLOSED"}):
                replacement.append(self.command(env, *arm))
            return {"state": "MERGED"}
        with mock.patch.object(wait, "github_cli", return_value="gh"), \
                mock.patch.object(wait, "github_read", side_effect=replace_during_first_read):
            output = self.command(env, *arm)
        self.assertNotIn("Armed", output)
        self.assertNotIn("event=", output)
        old = output.split("Registration nonce=")[1].splitlines()[0]
        fresh = replacement[0].split("event=closed nonce=")[1].strip()
        self.assertEqual(self.command(env, *stop, old).strip(), "late or duplicate")
        self.assertEqual(self.command(env, *stop, fresh).strip(), "stopped")

    def test_replacing_a_waiter_during_a_read_fences_its_delivery(self):
        replacement = []
        def read(deadline, active):
            replacement.append(self.slot.start())
            return {"state": "MERGED"}
        old = wait.watch(self.slot, "merge", read, self.sent.append)
        self.assertNotEqual(old, replacement[0])
        self.assertEqual(self.sent, [])
        self.assertEqual(self.slot.stop(old), "late or duplicate")
        self.assertEqual(self.slot.current(), replacement[0])
        self.assertEqual(self.slot.stop(), "stopped")
        self.assertEqual(self.slot.current(), "")

    def test_late_delivered_nonce_does_not_cancel_new_waiter(self):
        old = self.replay([{"state": "CLOSED"}])
        fresh = self.slot.start()
        self.assertEqual(self.slot.stop(old), "late or duplicate")
        self.assertEqual(self.slot.current(), fresh)
