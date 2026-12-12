"""Seam 1 for ticket #520: the machine-layer merge-handoff Bark wrapper and its Install/hook integration.

The wrapper is exercised only through its public surface: one JSON payload on stdin, a
stand-in `bark-notify` on argv whose exit code and side effects the suite controls, and
the private lock directory it creates. Install and Machine check are exercised through
`machine.py` against synthetic homes. No test reaches the real `bark-notify`, the macOS
Keychain, or habit's home.
"""

import json
import os
import stat
import subprocess
import sys
import time
import unittest

import machine_support as ms
import support

WRAPPER = os.path.join(support.REPO, "machine", "scripts", "merge_handoff_notify.py")
HOOK_NAME = "merge-handoff-notify"
DISABLE = "GOVERNANCE_MERGE_HANDOFF_NOTIFY_DISABLE"
SANDBOX = "GOVERNANCE_MERGE_HANDOFF_NOTIFY_SANDBOX"
BARK = "GOVERNANCE_BARK_NOTIFY"
LOCK_DIR = "GOVERNANCE_MERGE_HANDOFF_NOTIFY_DIR"
TIMEOUT = "GOVERNANCE_MERGE_HANDOFF_NOTIFY_TIMEOUT"
HEAD = "0123456789abcdef0123456789abcdef01234567"
HEAD2 = "fedcba9876543210fedcba9876543210fedcba98"


def payload(**overrides):
    data = {
        "schema_version": 1,
        "repository": "Habit130/example",
        "pr": 520,
        "head_sha": HEAD,
        "risk_tier": "high",
        "title": "Add thing",
        "url": "https://github.com/Habit130/example/pull/520",
        "manual_merge_required": True,
        "reason": "high_tier",
    }
    data.update(overrides)
    return json.dumps(data).encode("utf-8")


AWS_KEY = "AK" + "IA" + "IOSFODNN7EXAMPLE"


def standin(directory, behavior):
    """A stand-in bark-notify recording its argv and stdin; behavior picks its exit behaviour."""
    path = os.path.join(directory, "bark-notify")
    log = os.path.join(directory, "bark-calls.jsonl")
    script = (
        "#!/usr/bin/env python3\n"
        "import argparse, json, os, sys, time\n"
        "parser = argparse.ArgumentParser()\n"
        "parser.add_argument('title')\n"
        "parser.add_argument('body')\n"
        "parser.add_argument('--target', choices=['watch', 'iphone'], default='watch')\n"
        "args = parser.parse_args()\n"
        "behavior = %r\n"
        "entry = {'argv': [args.title, args.body, '--target', args.target], 'stdin': sys.stdin.read()}\n"
        "with open(%r, 'a') as handle:\n"
        "    handle.write(json.dumps(entry) + '\\n')\n"
        "behavior == 'sleep' and time.sleep(30)\n"
        "if behavior == 'secret':\n"
        "    sys.stderr.write('failed %s\\n')\n"
        "    sys.exit(1)\n"
        "sys.exit(int(%r))\n"
    ) % (behavior, log, AWS_KEY, behavior if behavior.isdigit() else "0")
    with open(path, "w") as handle:
        handle.write(script)
    os.chmod(path, 0o755)
    return path, log


def read_log(log):
    if not os.path.exists(log):
        return []
    with open(log) as handle:
        return [json.loads(line) for line in handle if line.strip()]


class NotifyCase(support.TempDirCase):
    def setUp(self):
        super(NotifyCase, self).setUp()
        self.bin = self.path("bin")
        os.makedirs(self.bin)
        self.state = self.path("state")

    def invoke(self, data, behavior="0", extra=None):
        bark, log = standin(self.bin, behavior)
        log = os.path.join(self.bin, "bark-calls.jsonl")
        env = support.isolated_env({
            BARK: bark,
            LOCK_DIR: self.state,
            "PATH": self.bin + os.pathsep + "/usr/bin:/bin",
        })
        env.update(extra or {})
        result = subprocess.run(
            [sys.executable, WRAPPER], input=data, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
        )
        calls = read_log(log)
        self.assertLessEqual(len(calls) - getattr(self, "_seen", 0), 1)
        fresh = calls[getattr(self, "_seen", 0):]
        self._seen = len(calls)
        return result, fresh

    def assert_silent(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(result.stderr, b"")


class Contract(NotifyCase):
    def test_manual_merge_false_or_missing_is_silent(self):
        for data in (payload(manual_merge_required=False), payload(manual_merge_required=None)):
            with self.subTest(data=data):
                if b"null" in data:
                    data = data.replace(b'"manual_merge_required": null, ', b"")
                result, calls = self.invoke(data)
                self.assert_silent(result)
                self.assertEqual(calls, [])

    def test_invalid_json_is_silent(self):
        for data in (b"not json", b"", b"[1, 2]", b'"text"'):
            with self.subTest(data=data):
                result, calls = self.invoke(data)
                self.assert_silent(result)
                self.assertEqual(calls, [])

    def test_missing_required_fields_are_silent(self):
        for field in ("repository", "pr", "head_sha", "risk_tier", "title", "url"):
            with self.subTest(field=field):
                data = json.loads(payload())
                del data[field]
                result, calls = self.invoke(json.dumps(data).encode("utf-8"))
                self.assert_silent(result)
                self.assertEqual(calls, [])

    def test_disabled_is_silent(self):
        result, calls = self.invoke(payload(), extra={DISABLE: "1"})
        self.assert_silent(result)
        self.assertEqual(calls, [])

    def test_absent_bark_is_silent(self):
        env = support.isolated_env({
            "HOME": self.path("bare-home"),
            LOCK_DIR: self.state,
            "PATH": "/usr/bin:/bin",
        })
        result = subprocess.run(
            [sys.executable, WRAPPER], input=payload(), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
        )
        self.assert_silent(result)

    def test_bark_resolved_from_home_local_bin(self):
        local = os.path.join(self.bin, "home", ".local", "bin")
        os.makedirs(local)
        bark, log = standin(local, "0")
        env = support.isolated_env({
            "HOME": os.path.dirname(os.path.dirname(local)),
            LOCK_DIR: self.state,
            "PATH": "/usr/bin:/bin",
        })
        result = subprocess.run(
            [sys.executable, WRAPPER], input=payload(), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
        )
        self.assert_silent(result)
        self.assertEqual(len(read_log(log)), 1)


class SandboxFiltering(NotifyCase):
    def test_both_sandboxes_skip_by_default(self):
        for repo in ("Habit130/governance-sandbox", "Habit130/governance-sandbox-private"):
            with self.subTest(repo=repo):
                result, calls = self.invoke(payload(repository=repo))
                self.assert_silent(result)
                self.assertEqual(calls, [])

    def test_sandbox_override_delivers(self):
        result, calls = self.invoke(
            payload(repository="Habit130/governance-sandbox"),
            extra={SANDBOX: "1"},
        )
        self.assert_silent(result)
        self.assertEqual(len(calls), 1)


class Payload(NotifyCase):
    def test_payload_names_everything_and_targets_watch(self):
        result, calls = self.invoke(payload())
        self.assert_silent(result)
        self.assertEqual(len(calls), 1)
        argv = calls[0]["argv"]
        self.assertIn("--target", argv)
        self.assertEqual(argv[argv.index("--target") + 1], "watch")
        joined = " ".join(argv)
        for text in ("example", "520", "high", "Add thing", HEAD[:7],
                     "https://github.com/Habit130/example/pull/520"):
            self.assertIn(text, joined)
        self.assertEqual(calls[0]["stdin"], "")

    def test_option_like_titles_still_deliver(self):
        # Titles starting like options must not steer the notifier's argv.
        for title, head in (("--target=watch is ignored", HEAD),
                            ("-h prints the wrong usage", HEAD2)):
            with self.subTest(title=title):
                result, calls = self.invoke(payload(title=title, head_sha=head))
                self.assert_silent(result)
                self.assertEqual(len(calls), 1)
                argv = calls[0]["argv"]
                self.assertEqual(argv[argv.index("--target") + 1], "watch")
                self.assertTrue(argv[0].startswith("Merge handoff:"), argv)
                self.assertIn(title, argv[1])
                self.assertTrue(argv[1].startswith(head[:7] + " "), argv)

    def test_oversized_title_keeps_sha_and_url_within_cap(self):
        result, calls = self.invoke(payload(title="x" * 20000))
        self.assert_silent(result)
        self.assertEqual(len(calls), 1)
        heading, body = calls[0]["argv"][0], calls[0]["argv"][1]
        self.assertIn(HEAD[:7], body)
        self.assertIn("https://github.com/Habit130/example/pull/520", body)
        total = len(heading.encode("utf-8")) + len(body.encode("utf-8"))
        self.assertLessEqual(total, 3900)

    def test_credentials_are_redacted_from_payload(self):
        result, calls = self.invoke(payload(title="token " + AWS_KEY + " here"))
        self.assert_silent(result)
        self.assertEqual(len(calls), 1)
        joined = " ".join(calls[0]["argv"])
        self.assertNotIn(AWS_KEY, joined)
        self.assertIn("<redacted", joined)


class DedupAndExits(NotifyCase):
    def markers(self):
        if not os.path.isdir(self.state):
            return []
        return sorted(name for name in os.listdir(self.state) if name.endswith(".notified"))

    def test_same_head_deduplicates_new_head_notifies_again(self):
        _, calls = self.invoke(payload())
        self.assertEqual(len(calls), 1)
        _, calls = self.invoke(payload())
        self.assertEqual(calls, [])
        _, calls = self.invoke(payload(head_sha=HEAD2))
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self.markers()), 2)

    def test_lock_directory_is_private(self):
        self.invoke(payload())
        self.assertEqual(stat.S_IMODE(os.stat(self.state).st_mode), 0o700)
        self.assertEqual(os.stat(self.state).st_uid, os.getuid())

    def test_concurrent_same_head_runs_call_bark_once(self):
        import concurrent.futures

        def one():
            return self.invoke(payload(), behavior="sleep")

        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(lambda _: one(), range(5)))
        total = sum(len(calls) for _, calls in results)
        self.assertEqual(total, 1)
        self.assertEqual(len(self.markers()), 1)

    def test_existing_nonprivate_directory_is_not_trusted(self):
        os.makedirs(self.state)
        os.chmod(self.state, 0o755)
        result, calls = self.invoke(payload())
        self.assert_silent(result)
        self.assertEqual(calls, [])

    def test_exit_zero_marks_and_is_silent(self):
        result, calls = self.invoke(payload(), behavior="0")
        self.assert_silent(result)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self.markers()), 1)

    def test_exit_two_marks_without_retry_and_diagnoses_once(self):
        result, calls = self.invoke(payload(), behavior="2")
        self.assertEqual(result.stdout, b"")
        self.assertEqual(len(result.stderr.decode("utf-8").strip().splitlines()), 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(self.markers()), 1)
        _, calls = self.invoke(payload(), behavior="0")
        self.assertEqual(calls, [])

    def test_exit_one_does_not_mark_and_diagnoses_once(self):
        result, calls = self.invoke(payload(), behavior="1")
        self.assertEqual(result.stdout, b"")
        self.assertEqual(len(result.stderr.decode("utf-8").strip().splitlines()), 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.markers(), [])
        _, calls = self.invoke(payload(), behavior="0")
        self.assertEqual(len(calls), 1)

    def test_diagnostic_redacts_credentials(self):
        result, _ = self.invoke(payload(), behavior="secret")
        self.assertEqual(result.stdout, b"")
        self.assertNotIn(AWS_KEY.encode("utf-8"), result.stderr)
        self.assertIn(b"<redacted", result.stderr)

    def test_inner_timeout_marks_without_retry(self):
        started = time.monotonic()
        result, calls = self.invoke(payload(), behavior="sleep", extra={TIMEOUT: "1"})
        self.assertLess(time.monotonic() - started, 20)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(len(result.stderr.decode("utf-8").strip().splitlines()), 1)
        self.assertEqual(len(self.markers()), 1)
        _, calls = self.invoke(payload(), behavior="0")
        self.assertEqual(calls, [])


class InstallHook(NotifyCase):
    """Install publishes the hook; Machine check audits it read-only (Seam 1)."""

    def setUp(self):
        super(InstallHook, self).setUp()
        self.source = self.path("source")
        self.commit = ms.build_source(self.source)
        self.home = ms.ready_home(self.path("home"))
        self.runs = 0

    def env(self):
        self.runs += 1
        scratch = self.path("scratch-%d" % self.runs)
        os.makedirs(scratch)
        return ms.machine_env(
            self.home, scratch,
            gh_recording=ms.write_gh_recording(os.path.join(scratch, "gh.json")),
        )

    def install(self):
        return ms.run_machine(["install", "--source", self.source, "--home", self.home], self.env())

    def check(self):
        return ms.run_machine(["check", "--home", self.home], self.env())

    def h(self, *parts):
        return os.path.join(self.home, *parts)

    def hook_path(self):
        return self.h(".agents", "governance", "hooks", HOOK_NAME)

    def wrapper_path(self):
        return self.h(".agents", "governance", "machine", "scripts", "merge_handoff_notify.py")

    def test_install_publishes_executable_hook_invoking_installed_wrapper(self):
        code, out, err = self.install()
        self.assertEqual(code, 0, out)
        hook = self.hook_path()
        self.assertTrue(os.path.isfile(hook), hook)
        self.assertTrue(os.access(hook, os.X_OK), "hook is not executable")
        with open(hook) as handle:
            text = handle.read()
        self.assertIn("/usr/bin/python3", text)
        self.assertIn(self.wrapper_path(), text)
        self.assertTrue(os.path.isfile(self.wrapper_path()))
        code, out, err = self.check()
        notify = [s for s, subject, _ in ms.lines(out) if subject == "merge-handoff notify"]
        self.assertEqual(notify, ["通过"], out)

    def test_drift_is_repaired_by_install_and_reported_by_check(self):
        self.assertEqual(self.install()[0], 0)
        hook = self.hook_path()
        with open(hook, "w") as handle:
            handle.write("drifted\n")
        before = ms.snapshot(self.home)
        code, out, err = self.check()
        self.assertEqual(ms.snapshot(self.home), before, "check mutated the home")
        failures = [d for s, subject, d in ms.lines(out) if subject == "merge-handoff notify" and s == "失败"]
        self.assertTrue(failures, out)
        self.assertEqual(code, 1, out)
        with open(hook) as handle:
            self.assertEqual(handle.read(), "drifted\n", "check rewrote the hook")
        code, out, err = self.install()
        self.assertEqual(code, 0, out)
        with open(hook) as handle:
            self.assertIn(self.wrapper_path(), handle.read())
        code, out, err = self.check()
        notify = [s for s, subject, _ in ms.lines(out) if subject == "merge-handoff notify"]
        self.assertEqual(notify, ["通过"], out)

    def test_missing_hook_fails_check_without_writing(self):
        self.assertEqual(self.install()[0], 0)
        os.unlink(self.hook_path())
        before = ms.snapshot(self.home)
        code, out, err = self.check()
        self.assertEqual(ms.snapshot(self.home), before)
        self.assertEqual(code, 1, out)
        self.assertFalse(os.path.exists(self.hook_path()))
        failures = [d for s, subject, d in ms.lines(out) if subject == "merge-handoff notify" and s == "失败"]
        self.assertTrue(failures, out)

    def test_forward_only_refusal_writes_no_hook(self):
        self.assertEqual(self.install()[0], 0)
        with open(self.hook_path()) as handle:
            published = handle.read()
        newer = support.commit_tree(
            self.source, dict(ms.source_files(), **{"machine/NOTE.txt": "newer\n"}), "newer")
        self.assertEqual(self.install()[0], 0)
        support.git(self.source, "checkout", "-q", self.commit)
        before = ms.snapshot(self.home)
        code, out, err = self.install()
        self.assertEqual(code, 2, out)
        self.assertEqual(ms.snapshot(self.home), before)
        with open(self.hook_path()) as handle:
            self.assertEqual(handle.read(), published)


if __name__ == "__main__":
    unittest.main()
