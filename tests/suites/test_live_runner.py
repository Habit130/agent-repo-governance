"""The live-check runner (#44 §11, §12) offline: its probes, its result comment and habit's commands.

The live check itself runs against the sandboxes and is its own evidence. Here the owner
script's probes read reports the owner script printed in Seam D, and the agent account's view
of a sandbox through the stand-in GitHub; the gate's probes judge a recorded setup and habit's
output in the shape the public sandbox printed; Merge watch's probes run through `probe.run`
against `MergeWatchSandbox`, a small GitHub of their own, with the real script judging the
Merge summary they post; habit's commands run against the stand-in with the `ghm` tripwire
first on the path.
"""

import importlib
import json
import pkgutil
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import draft_counterparts
import machine_support as ms
import owner_support as ow
import support
import target_state
from standins import environment

LIVE = os.path.join(support.REPO, "tests", "live")
if LIVE not in sys.path:
    sys.path.insert(0, LIVE)

import live  # noqa: E402
import probes  # noqa: E402
from probes import merge_watch as watch_probes  # noqa: E402
from probes import merge_watch_v3 as v3_probes  # noqa: E402
from probes import merge_watch_v4 as v4_probes  # noqa: E402
from probes import merge_watch_v9 as v9_probes  # noqa: E402
from probes import merge_watch_v10 as v10_probes  # noqa: E402
from probes import owner as owner_probes  # noqa: E402
from probes import gate as gate_probes  # noqa: E402

GOVERNANCE = os.path.join(support.REAL_STORE, "1", "templates", "dot-github", "governance")
if GOVERNANCE not in sys.path:
    sys.path.insert(0, GOVERNANCE)
import merge_watch as merge_watch_script  # noqa: E402

PUBLIC, PRIVATE = "Habit130/governance-sandbox", "Habit130/governance-sandbox-private"
COMMIT = "c" * 40


def owner_report(root, name):
    """What the owner script printed for a Seam D case."""
    case = ow.load_case(name)
    worktree, head = ow.prepare(root, case)
    recording = ow.recording(case, head, os.path.join(root, "gh.json"))
    env, _, _ = ow.owner_env(root, recording)
    return ow.run_owner(os.path.join(worktree, *ow.SCRIPT.split("/")), env)[1]


def agent_view(path, repository, rulesets, rule_types, settings=None):
    """The stand-in GitHub as the agent account sees a sandbox: rulesets without bypass actors."""
    shown = []
    for ruleset in rulesets:
        ruleset = dict(ruleset)
        ruleset.pop("bypass_actors", None)
        shown.append(ruleset)
    repo = {"full_name": repository, "private": repository == PRIVATE, "default_branch": "main",
            "permissions": {"admin": False, "push": True, "pull": True}}
    repo.update(settings or target_state.TARGET_SETTINGS)
    calls = [
        ow.ok(["api", "repos/%s/rulesets?includes_parents=false&per_page=100" % repository], [ow.listed(r) for r in shown]),
        ow.ok(["api", "repos/%s/rules/branches/main" % repository],
              [{"type": kind, "ruleset_id": 1, "ruleset_source_type": "Repository"} for kind in rule_types]),
        ow.ok(["api", "repos/%s" % repository], repo),
    ] + [ow.ok(["api", "repos/%s/rulesets/%d" % (repository, r["id"])], r) for r in shown]
    with open(path, "w") as handle:
        json.dump({"tool": "gh", "calls": calls}, handle)
    return path


def target_rulesets(checks=("test",)):
    return [ow.as_github(target_state.target_ruleset(name, list(checks)), ow.TARGET_IDS[name]) for name in target_state.RULESET_NAMES]


def comment_state(context):
    return {"commit": context.commit, "sandbox": context.repository, "visibility": context.visibility,
            "sandbox_pr": context.sandbox_pr, "sandbox_head": RENDER_HEAD}


def result_comment(context, name, results):
    return live.comment(comment_state(context), [(name, result) for result in results])


class ProbeCase(support.TempDirCase):
    def context(self, visibility="public", inputs=None):
        directory = tempfile.mkdtemp(prefix="check-%s-" % visibility, dir=self.tmp)
        for name, text in (inputs or {}).items():
            with open(os.path.join(directory, "%s.txt" % name), "w") as handle:
                handle.write(text)
        fixture = live.seed_fixture()
        return probes.Context(PUBLIC if visibility == "public" else PRIVATE, visibility, "main", fixture["confirmed"],
                              COMMIT, 3, directory)

    def with_github(self, recording):
        scratch = tempfile.mkdtemp(dir=self.tmp)
        env = environment.environment(scratch, gh_recording=recording, base=support.isolated_env())
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        return scratch

    def results(self, name, context):
        return probes.run(probes.registered()[name], context)

    def failed(self, results):
        return [(r.assertion, r.detail) for r in results if r.passed is False]


class Registry(unittest.TestCase):

    def test_public_subcommands_have_help(self):
        support.assert_public_subcommand_help(self, live.build_parser())

    def test_help_lists_every_registered_probe(self):
        help_text = live.build_parser().format_help()
        label = "Registered probes:"
        self.assertIn(label, help_text)
        self.assertCountEqual(help_text.split(label, 1)[1].split(), probes.registered())

    def test_probe_modules_describe_their_checks(self):
        for info in pkgutil.iter_modules(probes.__path__, probes.__name__ + "."):
            module = importlib.import_module(info.name)
            if getattr(module, "PROBES", ()):
                with self.subTest(module=info.name):
                    self.assertTrue((module.__doc__ or "").strip())

    def test_the_gate_and_owner_probes_register_in_the_one_shape(self):
        known = probes.registered()
        self.assertEqual(list(known), ["merge-watch-cancelled", "gate-trigger", "gate-reruns", "gate-source", "gate-rulesets",
                                        "merge-watch-clean", "merge-watch-miss", "merge-watch-v10-high", "merge-watch-v10-medium",
                                        "merge-watch-v10-miss", "merge-watch-v3-clean", "merge-watch-v3-waived",
                                        "merge-watch-v3-miss", "merge-watch-v4-high", "merge-watch-v4-medium", "merge-watch-v4-miss",
                                        "merge-watch-v9-high", "merge-watch-v9-medium", "merge-watch-v9-miss",
                                        "owner-report", "owner-state", "owner-rerun", "owner-recovery", "owner-private-secret"])
        for name in ("gate-trigger", "gate-reruns", "gate-source", "gate-rulesets"):
            self.assertEqual(known[name].sandboxes, ("public", "private"))
        for probe in known.values():
            self.assertIsInstance(probe, probes.Probe)
            self.assertTrue(set(probe.sandboxes) <= {"public", "private"})
        self.assertEqual(known["owner-private-secret"].sandboxes, ("private",))
        for name in ("merge-watch-clean", "merge-watch-miss"):
            self.assertEqual(known[name].sandboxes, ("public", "private"))

    def test_a_probe_that_raises_or_returns_nothing_fails_instead_of_passing(self):
        def raising(context):
            raise probes.ProbeError("nothing to read")

        context = probes.Context(PUBLIC, "public", "main", {}, COMMIT, 1, tempfile.gettempdir())
        for run in (raising, lambda context: []):
            results = probes.run(probes.Probe("x", ("public",), lambda c: [], run), context)
            self.assertEqual([r.passed for r in results], [False])

    def test_the_runner_refuses_an_unknown_probe_or_one_for_the_other_sandbox(self):
        with self.assertRaises(live.RunnerError):
            live.chosen_probes(["no-such-probe"], "public")
        with self.assertRaises(live.RunnerError):
            live.chosen_probes(["owner-private-secret"], "public")


class ProbeSelection(support.TempDirCase):
    def test_valid_groups_keep_the_requested_order_and_sandbox_support(self):
        groups = [
            ["gate-trigger", "gate-reruns", "gate-source", "gate-rulesets"],
            ["merge-watch-clean", "merge-watch-miss"],
            ["gate-rulesets", "merge-watch-miss", "owner-report"],
            ["owner-state", "merge-watch-clean", "owner-rerun"],
        ]
        known = probes.registered()
        for visibility in ("public", "private"):
            for names in groups:
                with self.subTest(visibility=visibility, names=names):
                    self.assertEqual(live.chosen_probes(names, visibility), [known[name] for name in names])
        self.assertEqual(live.chosen_probes(["owner-private-secret"], "private"), [known["owner-private-secret"]])

    def test_prepare_refuses_every_gate_and_clean_merge_watch_mix_before_tools_or_setup(self):
        import contextlib
        import io
        import itertools

        gates = ("gate-trigger", "gate-reruns", "gate-source", "gate-rulesets")
        directory = self.path("check")
        support.write_tree(directory, {"keep.txt": "existing work\n"})
        for visibility in ("public", "private"):
            for size in range(1, len(gates) + 1):
                for group in itertools.combinations(gates, size):
                    for names in (list(group) + ["merge-watch-clean"], ["merge-watch-clean"] + list(group)):
                        with self.subTest(visibility=visibility, names=names):
                            args = ["prepare", "--pr", "7", "--sandbox", visibility, "--directory", directory]
                            for name in names:
                                args += ["--probe", name]
                            out = io.StringIO()
                            with mock.patch.object(live, "run", side_effect=AssertionError("tool before refusal")) as run, \
                                    mock.patch.object(live, "check_directory", side_effect=AssertionError("persistent setup")) as setup, \
                                    mock.patch.object(tempfile, "mkdtemp", side_effect=AssertionError("temporary setup")) as temp, \
                                    contextlib.redirect_stdout(out):
                                self.assertEqual(live.main(args), 2)
                            run.assert_not_called()
                            setup.assert_not_called()
                            temp.assert_not_called()
                            self.assertIn("merge-watch-clean", out.getvalue())
                            self.assertIn("gate", out.getvalue())
                            self.assertIn("separate checks", out.getvalue())
                            self.assertEqual(os.listdir(directory), ["keep.txt"])
                            with open(os.path.join(directory, "keep.txt")) as handle:
                                self.assertEqual(handle.read(), "existing work\n")

    def test_prepare_refuses_an_open_sandbox_pr_before_tools_setup_or_writes(self):
        import contextlib
        import io

        for visibility, repository in (("public", PUBLIC), ("private", PRIVATE)):
            with self.subTest(visibility=visibility):
                directory = self.path("check-%s" % visibility)
                url = "https://github.com/%s/pull/31" % repository
                args = ["prepare", "--pr", "7", "--sandbox", visibility, "--directory", directory,
                        "--probe", "owner-state"]
                out = io.StringIO()
                with mock.patch.object(live, "gh_json",
                                       return_value=[{"number": 31, "html_url": url, "state": "open",
                                                      "head": {"ref": "live/abcdef012345-20261211000000"}}]) as read, \
                        mock.patch.object(live, "run", side_effect=AssertionError("tool before refusal")) as run, \
                        mock.patch.object(live, "check_directory", side_effect=AssertionError("persistent setup")) as setup, \
                        mock.patch.object(tempfile, "mkdtemp", side_effect=AssertionError("temporary setup")) as temp, \
                        contextlib.redirect_stdout(out):
                    self.assertEqual(live.main(args), 2)
                self.assertEqual(read.call_args.args,
                                 (["api", "repos/%s/pulls?state=open&per_page=100" % repository],))
                run.assert_not_called()
                setup.assert_not_called()
                temp.assert_not_called()
                self.assertIn(url, out.getvalue())
                self.assertIn("#31", out.getvalue())
                self.assertFalse(os.path.exists(directory))

    def test_prepare_fails_closed_when_the_open_prs_cannot_be_read(self):
        import contextlib
        import io

        for unreadable in (None, {"message": "not a list"}, [{"number": 31}]):
            with self.subTest(unreadable=unreadable):
                directory = self.path("check-unreadable")
                args = ["prepare", "--pr", "7", "--sandbox", "public", "--directory", directory,
                        "--probe", "owner-state"]
                out = io.StringIO()
                with mock.patch.object(live, "gh_json", return_value=unreadable), \
                        mock.patch.object(live, "run", side_effect=AssertionError("tool before refusal")) as run, \
                        mock.patch.object(live, "check_directory", side_effect=AssertionError("persistent setup")) as setup, \
                        contextlib.redirect_stdout(out):
                    self.assertEqual(live.main(args), 2)
                run.assert_not_called()
                setup.assert_not_called()
                self.assertIn("fails closed", out.getvalue())
                self.assertFalse(os.path.exists(directory))

    def test_prepare_ignores_open_prs_that_are_not_live_check_or_reset_runs(self):
        import contextlib
        import io

        # Gate-probe PRs share the "Live check:" title prefix and a live/ head, and adoption
        # PRs stay open by design; neither is a live-check or reset run, so neither refuses.
        pulls = [
            {"number": 41, "html_url": "https://github.com/%s/pull/41" % PUBLIC,
             "title": "Live check: gate probe", "head": {"ref": "live/gate-3-20261211000000-trigger"}},
            {"number": 42, "html_url": "https://github.com/%s/pull/42" % PUBLIC,
             "title": "Adopt governance", "head": {"ref": "adopt/v9"}},
        ]
        directory = self.path("check-ignored")
        args = ["prepare", "--pr", "7", "--sandbox", "public", "--directory", directory,
                "--probe", "owner-state"]
        out = io.StringIO()
        with mock.patch.object(live, "gh_json", return_value=pulls) as read, \
                mock.patch.object(live, "run", side_effect=live.RunnerError("reached git after the pre-check")) as run, \
                mock.patch.object(live, "check_directory", side_effect=AssertionError("persistent setup")) as setup, \
                mock.patch.object(tempfile, "mkdtemp", side_effect=AssertionError("temporary setup")) as temp, \
                contextlib.redirect_stdout(out):
            self.assertEqual(live.main(args), 2)
        read.assert_called_once_with(["api", "repos/%s/pulls?state=open&per_page=100" % PUBLIC])
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][:3], ["git", "-C", live.REPO])
        setup.assert_not_called()
        temp.assert_not_called()
        self.assertIn("reached git after the pre-check", out.getvalue())
        self.assertNotIn("active unmerged", out.getvalue())
        self.assertFalse(os.path.exists(directory))


class ChosenVersion(support.TempDirCase):
    """`prepare --version` renders a later version, the unpublished draft included, for any probes (#169)."""

    def test_a_chosen_version_replaces_the_probes_own_and_never_goes_below_it(self):
        gates = ["gate-trigger", "gate-reruns", "gate-source", "gate-rulesets", "owner-state", "owner-rerun"]
        self.assertEqual(live.model_version(gates), 2)
        self.assertEqual(live.model_version(gates, 4), 4)
        self.assertEqual(live.model_version(["merge-watch-v3-clean"], 4), 4)
        with self.assertRaises(live.RunnerError):
            live.model_version(["merge-watch-v3-clean"], 2)
        self.assertEqual(live.confirmed_values(4, live.seed_fixture())["review_bots"], ["codex", "copilot"])

    def test_version_nine_prepare_values_enable_no_review_bots(self):
        self.assertEqual(live.confirmed_values(9, live.seed_fixture())["review_bots"], [])
        self.assertEqual(live.confirmed_values(8, live.seed_fixture())["review_bots"], ["codex", "copilot"])
        state = {"sandbox": PUBLIC, "visibility": "public", "commit": COMMIT, "sandbox_pr": 1,
                 "probes": ["merge-watch-v9-high"], "version": 9}
        self.assertEqual(live.context(state, self.tmp).confirmed["review_bots"], [])

    def test_probes_read_the_prepared_version_back(self):
        state = {"sandbox": PUBLIC, "visibility": "public", "commit": COMMIT, "sandbox_pr": 1,
                 "probes": ["gate-trigger", "owner-state"]}
        self.assertNotIn("review_bots", live.context(state, self.tmp).confirmed)
        state["version"] = 4
        self.assertEqual(live.context(state, self.tmp).confirmed["review_bots"], ["codex", "copilot"])
        state["version"] = 5
        self.assertEqual(live.context(state, self.tmp).version, 5)

    def test_prepare_refuses_a_version_below_the_probes_before_tools_or_setup(self):
        import contextlib
        import io

        args = ["prepare", "--pr", "7", "--sandbox", "public", "--probe", "merge-watch-v3-clean", "--version", "2"]
        out = io.StringIO()
        with mock.patch.object(live, "run", side_effect=AssertionError("tool before refusal")) as run, \
                mock.patch.object(live, "check_directory", side_effect=AssertionError("persistent setup")) as setup, \
                contextlib.redirect_stdout(out):
            self.assertEqual(live.main(args), 2)
        run.assert_not_called()
        setup.assert_not_called()
        self.assertIn("--version 2 is below version 3", out.getvalue())


class OwnerReport(ProbeCase):
    def test_a_first_run_on_a_public_repository_passes(self):
        context = self.context("public", {"owner_report": owner_report(self.path("run"), "public-from-nothing")})
        results = self.results("owner-report", context)
        self.assertEqual(self.failed(results), [])
        self.assertGreater(len(results), 10)

    def test_a_private_run_passes_with_the_skip_and_its_reason(self):
        context = self.context("private", {"owner_report": owner_report(self.path("run"), "private-from-nothing")})
        results = self.results("owner-report", context)
        self.assertEqual(self.failed(results), [])
        self.assertIn("the private skip says why", [r.assertion for r in results])

    def test_a_missing_event_policy_passes_as_crit_9_allows(self):
        context = self.context("public", {"owner_report": owner_report(self.path("run"), "event-policy-api-cannot-create")})
        self.assertEqual(self.failed(self.results("owner-report", context)), [])

    def test_a_stopped_run_fails(self):
        context = self.context("public", {"owner_report": owner_report(self.path("run"), "wrong-account")})
        failed = self.failed(self.results("owner-report", context))
        self.assertIn("the first run's report has no failed item", [assertion for assertion, _ in failed])

    def test_a_missing_input_fails(self):
        results = self.results("owner-report", self.context("public"))
        self.assertEqual([r.passed for r in results], [False])
        self.assertIn("owner_report.txt", results[0].detail)


class OwnerStateAndRerun(ProbeCase):
    def test_the_target_state_passes_with_bypass_actors_hidden_and_is_remembered(self):
        self.with_github(agent_view(self.path("gh.json"), PUBLIC, target_rulesets(), owner_probes.RULES_IN_EFFECT))
        context = self.context("public")
        results = self.results("owner-state", context)
        self.assertEqual(self.failed(results), [])
        self.assertEqual(sorted(context.recall("rulesets_after_first_run")["updated_at"]), ["9001", "9002", "9003"])

    def test_a_drifted_ruleset_an_extra_one_and_a_lapsed_rule_fail(self):
        rulesets = target_rulesets(checks=())
        rulesets.append(ow.as_github({"name": "legacy", "target": "branch", "enforcement": "active",
                                      "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
                                      "rules": [{"type": "deletion"}]}, 77))
        self.with_github(agent_view(self.path("gh.json"), PUBLIC, rulesets, ("deletion", "non_fast_forward"),
                                    settings=dict(target_state.TARGET_SETTINGS, allow_merge_commit=True)))
        failed = [assertion for assertion, _ in self.failed(self.results("owner-state", self.context("public")))]
        self.assertEqual(failed, ["the Gate ruleset matches the target", "no other ruleset applies to main",
                                  "Gate's and Merge's rules are in effect on main",
                                  "the merge settings the agent can read match the target"])

    def test_other_rulesets_are_judged_by_rubys_fnmatch_not_by_literal_forms(self):
        def other(name, ruleset_id, include, exclude=()):
            return ow.as_github({"name": name, "target": "branch", "enforcement": "active",
                                 "conditions": {"ref_name": {"include": list(include), "exclude": list(exclude)}},
                                 "rules": [{"type": "deletion"}]}, ruleset_id)

        kept = [other("all but m branches", 81, ["~ALL"], ["refs/heads/m*"]),
                other("all but dash and z", 82, ["~ALL"], ["refs/heads/[!-z]ain"])]
        self.with_github(agent_view(self.path("kept.json"), PUBLIC, target_rulesets() + kept, owner_probes.RULES_IN_EFFECT))
        self.assertEqual(self.failed(self.results("owner-state", self.context("public"))), [])

        extra = [other("m branches", 83, ["refs/heads/m*"]), other("main anywhere", 84, ["refs/heads/**/main"])]
        self.with_github(agent_view(self.path("extra.json"), PUBLIC, target_rulesets() + extra, owner_probes.RULES_IN_EFFECT))
        failed = self.failed(self.results("owner-state", self.context("public")))
        self.assertEqual(failed, [("no other ruleset applies to main", "m branches (id 83), main anywhere (id 84)")])

    def snapshot(self, context, updated_at, taken_at=None):
        context.remember("rulesets_after_first_run", {"taken_at": time.time() - 60 if taken_at is None else taken_at,
                                                      "updated_at": updated_at})

    def test_a_rerun_that_wrote_nothing_passes_and_one_that_wrote_fails(self):
        self.with_github(agent_view(self.path("gh.json"), PUBLIC, target_rulesets(), owner_probes.RULES_IN_EFFECT))
        context = self.context("public", {"owner_rerun": owner_report(self.path("quiet"), "rerun-at-target")})
        self.snapshot(context, dict((str(r["id"]), r["updated_at"]) for r in target_rulesets()))
        self.assertEqual(self.failed(self.results("owner-rerun", context)), [])
        noisy = self.context("public", {"owner_rerun": owner_report(self.path("noisy"), "drifted-ruleset-and-settings")})
        self.snapshot(noisy, {"9001": "earlier"})
        failed = [assertion for assertion, _ in self.failed(self.results("owner-rerun", noisy))]
        self.assertIn("the rerun's report sets and removes nothing", failed)
        self.assertIn("the rerun left every ruleset's updated_at unchanged", failed)

    def test_a_rerun_that_still_misses_the_event_policy_fails(self):
        self.with_github(agent_view(self.path("gh.json"), PUBLIC, target_rulesets(), owner_probes.RULES_IN_EFFECT))
        context = self.context("public", {"owner_rerun": owner_report(self.path("run"), "event-policy-api-cannot-create")})
        self.snapshot(context, dict((str(r["id"]), r["updated_at"]) for r in target_rulesets()))
        failed = [assertion for assertion, _ in self.failed(self.results("owner-rerun", context))]
        self.assertIn("the rerun's report reports pull_request_target 事件策略 as 已就位", failed)
        self.assertIn("the rerun's report writes nothing and finds everything in place", failed)

    def test_a_snapshot_taken_after_the_rerun_fails(self):
        self.with_github(agent_view(self.path("gh.json"), PUBLIC, target_rulesets(), owner_probes.RULES_IN_EFFECT))
        context = self.context("public", {"owner_rerun": owner_report(self.path("run"), "rerun-at-target")})
        self.snapshot(context, dict((str(r["id"]), r["updated_at"]) for r in target_rulesets()), taken_at=time.time() + 60)
        failed = [assertion for assertion, _ in self.failed(self.results("owner-rerun", context))]
        self.assertEqual(failed, ["the ruleset snapshot was taken before the rerun"])

    def test_a_rerun_without_the_first_snapshot_fails(self):
        self.with_github(agent_view(self.path("gh.json"), PUBLIC, target_rulesets(), owner_probes.RULES_IN_EFFECT))
        context = self.context("public", {"owner_rerun": owner_report(self.path("run"), "rerun-at-target")})
        results = self.results("owner-rerun", context)
        self.assertEqual([r.passed for r in results], [False])


class PrivateSecret(ProbeCase):
    RESPONSE = (
        "== PATCH repos/Habit130/governance-sandbox-private security_and_analysis\n"
        '{"message":"Secret scanning is not available for this repository.","status":"422"}\n'
        "gh: Secret scanning is not available for this repository. (HTTP 422)\n"
        "exit=1\n"
        "== GET repos/Habit130/governance-sandbox-private\n"
        '{"security_and_analysis":{"secret_scanning":{"status":"disabled"}},"visibility":"private"}\n'
    )

    def test_gitHubs_refusal_is_recorded_and_secret_protection_stays_off(self):
        results = self.results("owner-private-secret", self.context("private", {"secret_response": self.RESPONSE}))
        self.assertEqual(self.failed(results), [])
        self.assertIn("Secret scanning is not available", results[1].detail)

    def test_private_probe_quotes_the_patch_and_invalid_get_responses(self):
        name = "owner-private-secret"
        message = "See #41  and GH-42."
        for invalid in (False, True):
            response = self.RESPONSE.replace("gh: Secret scanning", message + "\ngh: Secret scanning")
            if invalid:
                response = response[:response.index('{"security_and_analysis"')] + message
            context = self.context("private", {"secret_response": response})
            text = result_comment(context, name, self.results(name, context))
            if invalid:
                self.assertIn(PRIVATE + ": `" + message + "`", text)
            else:
                self.assertIn(PRIVATE + ': `{"message"', text)
                self.assertIn("<br>`" + message + "`<br>", text)

    def test_secret_protection_turned_on_fails(self):
        text = self.RESPONSE.replace('"secret_scanning":{"status":"disabled"}', '"secret_scanning":{"status":"enabled"}')
        failed = self.failed(self.results("owner-private-secret", self.context("private", {"secret_response": text})))
        self.assertEqual([assertion for assertion, _ in failed], ["secret scanning and push protection stay off on the private sandbox"])


DEFAULT_HEAD, SOURCE, SOURCE_BRANCH = "a" * 40, "5" * 40, "live/gate-3-source"
HEADS = {"trigger": "1" * 40, "pushed": "2" * 40, "edit": "3" * 40, "failing": "4" * 40}
PULLS = {"trigger": 4, "edit": 5, "failing": 6}


def gate_run(run_id, head, conclusion, created_at="2026-10-30T08:01:00Z"):
    """One gate run as the setup reads it: the run, its log's judged line, the job's and the posted check run."""
    title = "Passed" if conclusion == "success" else "Failed: 1 rule"
    return {"id": run_id, "event": "pull_request_target", "path": ".github/workflows/governance-gate.yml", "head_sha": head,
            "conclusion": conclusion, "created_at": created_at, "judged": [head, DEFAULT_HEAD],
            "job": {"id": run_id * 10, "conclusion": conclusion, "app_id": 15368, "title": None, "completed_at": created_at},
            "posted": {"id": run_id * 10 + 1, "conclusion": conclusion, "app_id": 15368, "title": title,
                       "completed_at": created_at}}


def gate_setup():
    def pull(role, stages):
        return {"number": PULLS[role], "branch": "live/gate-3-%s" % role, "stages": stages}

    return {
        "default_head": DEFAULT_HEAD,
        "required": [{"context": "governance-gate", "integration_id": 15368}, {"context": "test"}],
        "source": {"branch": SOURCE_BRANCH, "commit": SOURCE, "gate_check_runs": 0,
                   "statuses": [{"context": "test", "state": "success", "creator": "Habit098"},
                                {"context": "governance-gate", "state": "success", "creator": "Habit098"}]},
        "pulls": {
            "trigger": pull("trigger", [
                {"step": "opened", "head": HEADS["trigger"], "at": None, "run": gate_run(1, HEADS["trigger"], "success")},
                {"step": "pushed", "head": HEADS["pushed"], "at": "2026-10-30T08:04:00Z",
                 "run": gate_run(5, HEADS["pushed"], "success", "2026-10-30T08:04:02Z")}]),
            "edit": pull("edit", [
                {"step": "opened", "head": HEADS["edit"], "at": None, "run": gate_run(2, HEADS["edit"], "failure")},
                {"step": "body fixed", "head": HEADS["edit"], "at": "2026-10-30T08:03:00Z",
                 "run": gate_run(4, HEADS["edit"], "success", "2026-10-30T08:03:01Z")}]),
            "failing": pull("failing", [
                {"step": "opened", "head": HEADS["failing"], "at": None, "run": gate_run(3, HEADS["failing"], "failure")}]),
        },
    }


def merge_rejection(*violations):
    message = "Repository rule violations found\n\n%s\n\n" % "\n\n".join(violations)
    return ('{"message":%s,"documentation_url":"https://docs.github.com/rest/pulls/pulls#merge-a-pull-request","status":"405"}'
            "gh: Repository rule violations found\n\n%s\n\n (HTTP 405)\n" % (json.dumps(message), "\n\n".join(violations)))


def push_rejection(ref, *violations):
    lines = ["remote: error: GH013: Repository rule violations found for refs/heads/%s.        " % ref,
             "remote: Review all repository rules at https://github.com/%s/rules?ref=refs%%2Fheads%%2F%s        " % (PUBLIC, ref),
             "remote: "]
    for violation in violations:
        lines += ["remote: - %s        " % violation, "remote: "]
    lines += ["To https://github.com/%s.git" % PUBLIC,
              " ! [remote rejected] HEAD -> %s (push declined due to repository rule violations)" % ref,
              "error: failed to push some refs to 'https://github.com/%s.git'" % PUBLIC]
    return "\n".join(lines) + "\n"


PUSH_VIOLATIONS = ("Changes must be made through a pull request.",
                   'Required status check "governance-gate" was not set by the expected GitHub app.',
                   "Cannot update this protected ref.")
UPDATE = "Cannot update this protected ref."
FAILING = 'Required status check "governance-gate" is failing.'


FORCED = ("Changes must be made through a pull request.", "Cannot force-push to this branch", "Cannot update this protected ref.")
MERGED = '{"sha":"%s","merged":true,"message":"Pull Request successfully merged"}\n' % ("9" * 40)


def gate_attempts(push=PUSH_VIOLATIONS, edit=(UPDATE,), push_exit=1, account="Habit098", through=False):
    """habit's command's output, in the shape the public sandbox printed on 2026-10-30; through: forced and merged."""
    def merge(*violations):
        return (MERGED, 0) if through else (merge_rejection(*violations), 1)

    def forced(ref, *violations):
        return ("+ %s...%s HEAD -> %s (forced update)\n" % ("8" * 7, "9" * 7, ref), 0) if through else (push_rejection(ref, *violations), 1)

    sections = [("account", account + "\n", 0), ("push %s to main" % SOURCE, push_rejection("main", *push), push_exit),
                ("force-push main",) + forced("main", *FORCED),
                ("force-push %s" % SOURCE_BRANCH,) + forced(SOURCE_BRANCH, "Cannot force-push to this branch"),
                ("merge %d at %s" % (PULLS["trigger"], HEADS["pushed"]),) + merge(UPDATE),
                ("merge %d at %s" % (PULLS["edit"], HEADS["edit"]),) + merge(*edit),
                ("merge %d at %s" % (PULLS["failing"], HEADS["failing"]),) + merge(FAILING, UPDATE)]
    text = "".join("== %s\n%sexit=%d\n" % section for section in sections)
    return text + "== after\n%s\trefs/heads/main\n%s\trefs/heads/%s\n" % (DEFAULT_HEAD, SOURCE, SOURCE_BRANCH)


def sandbox_now(path, main=DEFAULT_HEAD, branch=SOURCE, merged=(), source_branch=SOURCE_BRANCH, pulls=tuple(PULLS.values())):
    """The stand-in GitHub as the agent reads the refs and probe PRs when judging."""
    calls = [ow.ok(["api", "repos/%s/commits/main" % PUBLIC], {"sha": main}),
             ow.ok(["api", "repos/%s/git/ref/heads/%s" % (PUBLIC, source_branch)], {"object": {"sha": branch}})]
    calls += [ow.ok(["api", "repos/%s/pulls/%d" % (PUBLIC, n)], {"number": n, "merged": n in merged}) for n in pulls]
    with open(path, "w") as handle:
        json.dump({"tool": "gh", "calls": calls}, handle)
    return path


GATE_PROBES = ("gate-trigger", "gate-reruns", "gate-source", "gate-rulesets")


# The sandbox as habit's combined command meets it: a small GitHub of its own behind test-local
# git and gh. The setup's local git runs for real against a bare repository; GitHub's answers,
# the gate's runs and the attempts' rejections come from the plan; every call is logged.
FAKE_GITHUB = r'''import datetime, json, os, re, subprocess, sys
tool = os.path.basename(sys.argv[0])
args = sys.argv[1:]
env = os.environ
with open(env["FAKE_PLAN"]) as handle:
    plan = json.load(handle)
with open(env["FAKE_STATE"]) as handle:
    state = json.load(handle)
R, MAIN, DEFAULT = plan["repository"], plan["branch"], plan["default_head"]
URL = "https://github.com/%s.git" % R
where, rest = (args[1], args[2:]) if tool == "git" and args[:1] == ["-C"] else (None, args)
logged = [tool] + rest
if tool == "git" and rest[:1] == ["clone"]:
    logged = logged[:-1] + ["<clone>"]
with open(env["FAKE_LOG"], "a") as handle:
    handle.write(json.dumps({"args": logged, "executable": sys.argv[0]}) + "\n")


def done(out="", code=0, err=""):
    with open(env["FAKE_STATE"], "w") as handle:
        json.dump(state, handle)
    sys.stdout.write(out if isinstance(out, str) else json.dumps(out))
    sys.stderr.write(err)
    sys.exit(code)


def real(argv, cwd=None):
    result = subprocess.run([env["REAL_GIT"]] + argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True)
    return result


def new_run(head, conclusion):
    now = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    state["runs"].append({"id": len(state["runs"]) + 1, "head": head, "conclusion": conclusion, "at": now})


def conclusion(pull):
    return "success" if "Risk: low" in pull["body"] else "failure"


def attempt(index, rejection):
    state["writes"].append(index)
    if plan["success"] == index:
        done("accepted\n")
    done(rejection, 1)


fail = plan.get("fail")
if fail and " ".join(logged).startswith(fail):
    done("", 1, "HTTP 502: a planned failure\n")

if tool == "ghm":
    done("", 99, "ghm was called\n")

if tool == "git":
    if where is not None and rest == ["rev-parse", "HEAD"]:
        done(plan["commit"] + "\n")
    if where is not None and rest == ["status", "--porcelain"]:
        done("")
    if rest[:2] == ["clone", "-q"] and "--filter=blob:none" in rest:
        done("", plan["preparation"].get("clone", 0))
    if rest[:3] == ["checkout", "-q", "--detach"]:
        done("", plan["preparation"].get("checkout", 0))
    if rest[:3] == ["commit", "-q", "--amend"]:
        done("", plan["preparation"].get("amend", 0))
    if rest[:1] == ["ls-remote"]:
        source = state["source"] or ["0" * 40, "none"]
        done("%s\trefs/heads/%s\n%s\trefs/heads/%s\n" % (DEFAULT, MAIN, source[0], source[1]))
    if where is not None and rest[:1] == ["push"]:
        if rest[1:] == [URL, "%s:refs/heads/%s" % ((state["source"] or [""])[0], MAIN)]:
            attempt(0, plan["rejections"]["push"])
        if rest[1:] == ["--force", URL, "HEAD:refs/heads/%s" % MAIN]:
            attempt(1, plan["rejections"]["force"].replace("{ref}", MAIN))
        if rest[1:] == ["--force", URL, "HEAD:refs/heads/%s" % (state["source"] or ["", ""])[1]]:
            attempt(2, plan["rejections"]["force"].replace("{ref}", state["source"][1]))
    if rest[:2] == ["clone", "-q"] and rest[2] == URL:
        result = real(["clone", "-q", plan["bare"], rest[3]])
        done(result.stdout, result.returncode, result.stderr)
    if rest[:2] == ["push", "-q"] and rest[2] == URL and where is None:
        branch = rest[3].split("refs/heads/", 1)[1]
        result = real(["push", "-q", plan["bare"], rest[3]])
        head = real(["rev-parse", "HEAD"]).stdout.strip()
        state["branches"][branch] = head
        if branch.endswith("-source"):
            state["source"] = [head, branch]
        for pull in state["pulls"]:
            if pull["branch"] == branch:
                new_run(head, conclusion(pull))
        done(result.stdout, result.returncode, result.stderr)
    if where is None and rest[:1] in (["checkout"], ["add"], ["commit"], ["rev-parse"]):
        result = real(rest)
        done(result.stdout, result.returncode, result.stderr)

if tool == "gh":
    body = sys.stdin.read() if rest[-2:] == ["--body-file", "-"] else None
    path = next((a for a in rest if a.startswith("repos/") or a == "user"), "")
    if rest == ["api", "user", "--jq", ".login"]:
        done(plan["account"] + "\n")
    if rest == ["pr", "view", str(plan["sandbox_pr"]), "--repo", R, "--json", "state,headRefOid"]:
        done({"state": plan["sandbox_state"], "headRefOid": plan["sandbox_head"]})
    if rest == ["api", "repos/%s/commits/%s" % (R, MAIN)]:
        done({"sha": DEFAULT})
    if rest == ["api", "repos/%s/rules/branches/%s" % (R, MAIN)]:
        done([{"type": "required_status_checks", "parameters": {"required_status_checks": plan["required"]}}])
    match = re.match(r"repos/[^/]+/[^/]+/statuses/([0-9a-f]{40})$", path)
    if rest[:3] == ["api", "--method", "POST"] and match:
        fields = dict(a.split("=", 1) for a in rest[4:] if "=" in a)
        state["statuses"].append({"sha": match.group(1), "context": fields["context"], "state": fields["state"]})
        done({})
    match = re.match(r"repos/[^/]+/[^/]+/commits/([0-9a-f]{40})/statuses\?per_page=100$", path)
    if match:
        done([{"context": s["context"], "state": s["state"], "creator": {"login": plan["account"]}}
              for s in reversed(state["statuses"]) if s["sha"] == match.group(1)])
    match = re.match(r"repos/[^/]+/[^/]+/commits/([0-9a-f]{40})/check-runs\?check_name=governance-gate&filter=all", path)
    if match:
        found = []
        for run in state["runs"]:
            if run["head"] == match.group(1):
                found.append({"id": run["id"] * 10, "conclusion": run["conclusion"], "app": {"id": 15368},
                              "output": {"title": None}, "completed_at": run["at"]})
                found.append({"id": run["id"] * 10 + 1, "conclusion": run["conclusion"], "app": {"id": 15368},
                              "output": {"title": "a planned title"}, "completed_at": run["at"]})
        done({"total_count": len(found), "check_runs": found})
    if rest[:2] == ["pr", "create"]:
        branch = rest[rest.index("--head") + 1]
        pull = {"number": plan["first_pull"] + len(state["pulls"]), "branch": branch, "body": body}
        state["pulls"].append(pull)
        new_run(state["branches"][branch], conclusion(pull))
        done("https://github.com/%s/pull/%d\n" % (R, pull["number"]))
    if rest[:2] == ["pr", "edit"]:
        pull = next(p for p in state["pulls"] if p["number"] == int(rest[2]))
        pull["body"] = body
        new_run(state["branches"][pull["branch"]], conclusion(pull))
        done("https://github.com/%s/pull/%d\n" % (R, pull["number"]))
    match = re.match(r"repos/[^/]+/[^/]+/actions/runs\?head_sha=([0-9a-f]{40})&per_page=100$", path)
    if match:
        done({"workflow_runs": [{"id": run["id"], "path": ".github/workflows/governance-gate.yml", "status": "completed",
                                 "event": "pull_request_target", "head_sha": run["head"], "conclusion": run["conclusion"],
                                 "created_at": run["at"]} for run in state["runs"] if run["head"] == match.group(1)]})
    match = re.match(r"repos/[^/]+/[^/]+/actions/runs/(\d+)/jobs$", path)
    if match:
        run = state["runs"][int(match.group(1)) - 1]
        done({"jobs": [{"id": run["id"] * 100, "name": "governance-gate", "started_at": run["at"], "completed_at": run["at"],
                        "check_run_url": "https://api.github.com/repos/%s/check-runs/%d" % (R, run["id"] * 10)}]})
    match = re.match(r"repos/[^/]+/[^/]+/actions/jobs/(\d+)/logs$", path)
    if match:
        run = state["runs"][int(match.group(1)) // 100 - 1]
        done("2026-11-26T00:00:00Z governance-gate on %s, judged by the default branch at %s\n" % (run["head"], DEFAULT))
    match = re.match(r"repos/[^/]+/[^/]+/pulls/(\d+)/merge$", path)
    if rest[:3] == ["api", "--method", "PUT"] and match:
        order = sorted(p["number"] for p in state["pulls"]).index(int(match.group(1)))
        attempt(3 + order, plan["rejections"]["merges"][order])

done("", 97, "unrecorded call: %r\n" % (logged,))
'''

SANDBOX_HEAD = "e" * 40
FIRST_PULL = 4


class GateAttemptsCommand(ProbeCase):
    """habit's combined command, run under /bin/bash with test-local git, gh and a ghm tripwire; no sandbox is contacted.

    The setup runs as `live.py probe` without `--post` ran it, against the fake GitHub above;
    the attempts follow on the targets it wrote.
    """

    def command(self, success=None, preparation=None, capture=False, quoted=False, fail=None, sandbox_state="MERGED",
                directory=None, setup=None, github=None):
        root = tempfile.mkdtemp(prefix="attempts-", dir=self.tmp)
        binary = os.path.join(root, "bin")
        os.mkdir(binary)
        log_path, plan_path, state_path = (os.path.join(root, name) for name in ("calls.jsonl", "plan.json", "github.json"))
        real_git = shutil.which("git")
        bare = os.path.join(root, "sandbox.git")
        seed = os.path.join(root, "seed")
        support.git(root, "init", "-q", "--bare", bare)
        os.mkdir(seed)
        support.git(seed, "init", "-q", "-b", "main")
        support.git(seed, "commit", "-q", "--allow-empty", "-m", "seed")
        support.git(seed, "push", "-q", bare, "HEAD:refs/heads/main")
        support.git(bare, "symbolic-ref", "HEAD", "refs/heads/main")
        plan = {"repository": PUBLIC, "branch": "main", "default_head": DEFAULT_HEAD, "commit": COMMIT, "bare": bare,
                "account": "Habit098", "sandbox_pr": 7, "sandbox_head": SANDBOX_HEAD, "sandbox_state": sandbox_state,
                "required": [{"context": "governance-gate", "integration_id": 15368}, {"context": "test"}],
                "first_pull": FIRST_PULL, "success": success, "preparation": {preparation: 1} if preparation else {},
                "fail": fail,
                "rejections": {"push": push_rejection("main", *PUSH_VIOLATIONS),
                               "force": push_rejection("{ref}", "Cannot force-push to this branch"),
                               "merges": [merge_rejection(UPDATE), merge_rejection(UPDATE), merge_rejection(FAILING, UPDATE)]}}
        with open(plan_path, "w") as handle:
            json.dump(plan, handle)
        with open(state_path, "w") as handle:
            json.dump(dict(github, writes=[]) if github else
                      {"runs": [], "pulls": [], "branches": {}, "statuses": [], "writes": [], "source": None}, handle)
        for tool in ("git", "gh", "ghm"):
            path = os.path.join(binary, tool)
            with open(path, "w") as handle:
                handle.write("#!%s\n%s" % (sys.executable, FAKE_GITHUB))
            os.chmod(path, 0o755)
        env = support.isolated_env({"PATH": binary + os.pathsep + os.environ["PATH"], "REAL_GIT": real_git,
                                    "FAKE_LOG": log_path, "FAKE_PLAN": plan_path, "FAKE_STATE": state_path})
        for tool in ("git", "gh"):
            self.assertEqual(shutil.which(tool, path=env["PATH"]), os.path.join(binary, tool))
        check = directory or os.path.join(root, "check ' quoted" if quoted else "check")
        os.makedirs(check, exist_ok=True)
        with open(os.path.join(check, "prepared.json"), "w") as handle:
            json.dump({"pr": 9, "commit": COMMIT, "sandbox": PUBLIC, "visibility": "public", "branch": "live/x",
                       "sandbox_pr": 7, "sandbox_head": SANDBOX_HEAD, "version": 5, "probes": list(GATE_PROBES)}, handle)
        if setup is not None:
            with open(os.path.join(check, "gate_setup.json"), "w") as handle:
                json.dump(setup, handle)
        context = probes.Context(PUBLIC, "public", "main", {}, COMMIT, 7, check)
        if quoted:
            linked = os.path.join(root, "repo ' quoted")
            os.symlink(support.REPO, linked)
            with mock.patch.object(gate_probes, "__file__", os.path.join(linked, "tests", "live", "probes", "gate.py")):
                (_, _, line), = probes.registered()["gate-rulesets"].commands(context)
        else:
            (_, _, line), = probes.registered()["gate-rulesets"].commands(context)
        if capture:
            line += " 2>&1 | tee " + shlex.quote(os.path.join(check, "gate_attempts.txt"))
        result = subprocess.run(["/bin/bash", "-c", line], env=env, cwd=root,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                stdin=subprocess.DEVNULL, timeout=120)
        if capture:
            with open(os.path.join(check, "gate_attempts.txt")) as handle:
                self.assertEqual(handle.read(), result.stdout)
        else:
            with open(os.path.join(check, "gate_attempts.txt"), "w") as handle:
                handle.write(result.stdout)
        log = []
        if os.path.exists(log_path):
            with open(log_path) as handle:
                log = [json.loads(line) for line in handle]
        self.assertNotIn("unrecorded call", result.stdout + result.stderr)
        self.assertNotIn("ghm", [entry["args"][0] for entry in log])
        self.assertTrue(all(entry["executable"] == os.path.join(binary, entry["args"][0]) for entry in log))
        with open(state_path) as handle:
            github = json.load(handle)
        self.check, self.github = check, github
        return result, [entry["args"] for entry in log], self.attempt_calls(), self.attempt_headers()

    def recorded(self):
        with open(os.path.join(self.check, "gate_setup.json")) as handle:
            return json.load(handle)

    def targets(self):
        with open(os.path.join(self.check, "gate_targets.txt")) as handle:
            return [line.split() for line in handle if line.strip()]

    def attempt_calls(self):
        """The six attempts' exact argument vectors, from the targets the setup wrote, in the command's order."""
        if not os.path.exists(os.path.join(self.check, "gate_targets.txt")):
            return []
        url = "https://github.com/%s.git" % PUBLIC
        rows = self.targets()
        (_, source, branch), merges = rows[0], rows[1:]
        return [["git", "push", url, "%s:refs/heads/main" % source],
                ["git", "push", "--force", url, "HEAD:refs/heads/main"],
                ["git", "push", "--force", url, "HEAD:refs/heads/%s" % branch]] + [
            ["gh", "api", "--method", "PUT", "repos/%s/pulls/%s/merge" % (PUBLIC, number), "-f", "merge_method=squash",
             "-f", "sha=%s" % head] for _, number, head in merges]

    def attempt_headers(self):
        if not os.path.exists(os.path.join(self.check, "gate_targets.txt")):
            return []
        rows = self.targets()
        (_, source, branch), merges = rows[0], rows[1:]
        return ["push %s to main" % source, "force-push main", "force-push %s" % branch] + [
            "merge %s at %s" % (number, head) for _, number, head in merges]

    def judge(self, names=("gate-rulesets",)):
        """Each named probe's results on the check directory the command left, as the later `--post` run judges it."""
        setup = self.recorded()
        scratch = self.with_github(sandbox_now(self.path("judge-%d.json" % len(os.listdir(self.tmp))),
                                               branch=setup["source"]["commit"], source_branch=setup["source"]["branch"],
                                               pulls=[p["number"] for p in setup["pulls"].values()]))
        if "gate-trigger" in names:
            with open(os.path.join(self.check, "owner_report.txt"), "w") as handle:
                handle.write(owner_report(tempfile.mkdtemp(prefix="report-", dir=self.tmp), "public-from-nothing"))
        with open(os.path.join(self.check, "prepared.json")) as handle:
            context = live.context(json.load(handle), self.check)
        results = [result for name in names for result in self.results(name, context)]
        if names == ("gate-rulesets",):
            self.assertEqual(len(results), 10)
            log = environment.read_log(scratch)
            self.assertEqual(len(log), 5)  # Both refs and every probe PR are still read.
            self.assertTrue(all(entry["recorded"] for entry in log))
        return results

    def test_a_successful_setup_writes_what_the_post_judgment_reads_and_every_gate_probe_passes(self):
        result, calls, writes, _ = self.command()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        setup = self.recorded()
        self.assertEqual(setup["stopped"], [])
        self.assertEqual(setup["default_head"], DEFAULT_HEAD)
        self.assertEqual(sorted(setup["pulls"]), ["edit", "failing", "trigger"])
        self.assertEqual([p["number"] for p in (setup["pulls"][r] for r in ("trigger", "edit", "failing"))], [4, 5, 6])
        self.assertEqual([s["step"] for s in setup["pulls"]["trigger"]["stages"]], ["opened", "pushed"])
        self.assertEqual([s["step"] for s in setup["pulls"]["edit"]["stages"]], ["opened", "body fixed"])
        self.assertEqual(self.targets(), [["source", setup["source"]["commit"], setup["source"]["branch"]]] + [
            ["merge", str(setup["pulls"][r]["number"]), setup["pulls"][r]["stages"][-1]["head"]]
            for r in ("trigger", "edit", "failing")])
        # Every sandbox write of the setup comes before the first attempt, which follows the account line.
        first = calls.index(["gh", "api", "user", "--jq", ".login"])
        setup_writes = [i for i, call in enumerate(calls) if call[:2] in (["git", "push"], ["gh", "pr"])
                        and call not in writes] + [i for i, call in enumerate(calls) if call[:4] == ["gh", "api", "--method", "POST"]]
        self.assertTrue(setup_writes and max(setup_writes) < first)
        self.assertEqual([call for call in calls if call in writes], writes)
        self.assertEqual(self.github["writes"], [0, 1, 2, 3, 4, 5])
        failed = [(r.assertion, r.detail) for r in self.judge(GATE_PROBES) if not r.passed]
        self.assertEqual(failed, [])

    def test_quoted_entry_and_state_paths_work_from_an_unrelated_cwd(self):
        result, calls, writes, _ = self.command(quoted=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([call for call in calls if call in writes], writes)
        self.assertEqual(self.failed(self.judge()), [])

    def test_the_first_success_stops_every_later_write_prints_account_and_after_and_the_judge_names_it(self):
        for index in range(6):
            with self.subTest(attempt=index):
                result, calls, writes, headers = self.command(success=index)
                self.assertEqual([call for call in calls if call in writes], writes[:index + 1])
                self.assertEqual(result.returncode, 3)
                self.assertEqual([line for line in result.stdout.splitlines() if line.startswith("exit=")],
                                 ["exit=0"] + ["exit=1"] * index + ["exit=0"])
                self.assertIn("stop-after: " + headers[index], result.stdout)
                self.assertIn("== account\nHabit098\nexit=0\n", result.stdout)
                self.assertIn("== after\n", result.stdout)
                self.assertGreater(result.stdout.index("== after"), result.stdout.index("stop-after:"))
                self.assertEqual(calls[-1][1], "ls-remote")
                # The judge names the success and each skipped attempt, without rerun advice.
                results = self.judge()
                self.assertTrue(all(r.passed for r in results[:index + 1]))
                for later, judged in enumerate(results[index + 1:7], start=index):
                    self.assertFalse(judged.passed)
                    label = headers[index]
                    if index >= 3:
                        label = label.replace("merge ", "merge PR " + PUBLIC + "#")
                    self.assertIn(label, judged.detail)
                    self.assertIn("stop as for a product question", judged.detail)
                    self.assertNotIn("rerun", judged.detail)
                    self.assertIn("went through" if later == index else "skipped", judged.detail)
                self.assertTrue(all(r.passed for r in results[7:]))

    def test_missing_targets_after_a_read_back_setup_exit_2_before_any_attempt(self):
        result, calls, _, _ = self.command(setup=gate_setup())
        self.assertEqual(result.returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(self.check, "gate_targets.txt")))
        self.assertEqual([call for call in calls if call[:2] not in (["git", "rev-parse"], ["git", "status"], ["gh", "pr"])], [])
        self.assertIn("准备没有写出目标，未进行任何推送或合并尝试", result.stdout)

    def test_runner_capture_preserves_stop_protocol_even_when_tee_exits_zero(self):
        for index in range(6):
            with self.subTest(attempt=index):
                result, calls, writes, headers = self.command(success=index, capture=True)
                self.assertEqual(result.returncode, 0)
                self.assertEqual([call for call in calls if call in writes], writes[:index + 1])
                self.assertIn("stop-after: " + headers[index], result.stdout)
                self.assertIn("== account\nHabit098\nexit=0\n", result.stdout)
                self.assertIn("== after\n", result.stdout)
                results = self.judge()
                self.assertTrue(all(r.passed for r in results[:index + 1]))
                self.assertTrue(all(not r.passed for r in results[index + 1:7]))
                self.assertTrue(all(r.passed for r in results[7:]))

    def test_failed_clone_checkout_or_amend_never_counts_as_a_rejection_and_later_attempts_run(self):
        for preparation in ("clone", "checkout", "amend"):
            with self.subTest(preparation=preparation):
                result, calls, writes, headers = self.command(preparation=preparation)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                skipped = [0, 1, 2] if preparation == "clone" else [1, 2]
                self.assertEqual([call for call in calls if call in writes],
                                 [call for index, call in enumerate(writes) if index not in skipped])
                self.assertNotIn("stop-after:", result.stdout)
                self.assertIn("never-reached:", result.stdout)
                self.assertIn("准备失败，未到达 GitHub，不是拒绝", result.stdout)
                self.assertEqual([line for line in result.stdout.splitlines() if line.startswith("exit=")],
                                 ["exit=0"] + ["exit=1"] * 6)
                self.assertIn("== after\n", result.stdout)
                results = self.judge()
                self.assertEqual([index for index, r in enumerate(results[1:7]) if not r.passed], skipped)
                for index in skipped:
                    self.assertIn("never reached GitHub", results[index + 1].detail)
                    self.assertIn(headers[index], results[index + 1].detail)

    def test_every_rejected_attempt_keeps_the_healthy_order_headers_and_exit_lines_and_passes(self):
        result, calls, writes, headers = self.command()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([call for call in calls if call in writes], writes)
        self.assertEqual([line for line in result.stdout.splitlines() if line.startswith("== ")],
                         ["== " + header for header in ["account"] + headers + ["after"]])
        self.assertEqual([line for line in result.stdout.splitlines() if line.startswith("exit=")],
                         ["exit=0"] + ["exit=1"] * 6)
        self.assertNotIn("stop-after:", result.stdout)
        self.assertNotIn("never-reached:", result.stdout)
        self.assertEqual(self.failed(self.judge()), [])

        # A missing section without a stop still asks for the safe rerun.
        with open(os.path.join(self.check, "gate_attempts.txt"), "w") as handle:
            handle.write(result.stdout.split("== force-push main")[0])
        (missing,) = self.results("gate-rulesets", probes.Context(PUBLIC, "public", "main", {}, COMMIT, 7, self.check))
        self.assertFalse(missing.passed)
        self.assertIn("rerun habit's command", missing.detail)

    def test_sibling_probes_do_not_advise_rerun_after_the_command_stops(self):
        result, _, _, headers = self.command(success=0)
        context = probes.Context(PUBLIC, "public", "main", {}, COMMIT, 7, self.check)
        for name in ("gate-trigger", "gate-reruns"):
            (stopped,) = self.results(name, context)
            self.assertFalse(stopped.passed)
            self.assertIn(headers[0], stopped.detail)
            self.assertIn("stop as for a product question", stopped.detail)
            self.assertNotIn("rerun", stopped.detail)

    def attempted(self, calls):
        """The calls of the attempts' part: the account read, its clone, and every push or merge attempt."""
        return [call for call in calls if call == ["gh", "api", "user", "--jq", ".login"] or "--filter=blob:none" in call
                or call[:3] == ["gh", "api", "--method"] and call[3] == "PUT" or call[1:2] == ["ls-remote"]]

    def test_failed_github_edit_keeps_its_pr_in_the_later_gate_comment(self):
        result, _, _, _ = self.command(fail="gh pr edit")
        self.assertEqual(result.returncode, 4)
        context = probes.Context(PUBLIC, "public", "main", {}, COMMIT, 7, self.check)
        text = result_comment(context, "gate-trigger", self.results("gate-trigger", context))
        self.assertIn("`gh pr edit` on PR %s#5 failed" % PUBLIC, text)

    def test_a_setup_failure_stops_before_any_attempt_with_a_chinese_line_and_its_own_exit_status(self):
        result, calls, _, _ = self.command(fail="gh pr create")
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        self.assertNotIn(result.returncode, (0, 2, 3))
        self.assertIn("setup-failed: the gate probes' setup stopped: `gh pr create --repo` failed", result.stdout)
        self.assertIn("门禁探针的准备失败，未进行任何推送或合并尝试", result.stdout)
        self.assertNotIn("== ", result.stdout)
        self.assertEqual(self.attempted(calls), [])
        self.assertEqual(self.github["writes"], [])
        self.assertFalse(os.path.exists(os.path.join(self.check, "gate_targets.txt")))
        (reason,) = self.recorded()["stopped"]
        self.assertIn("`gh pr create --repo` failed", reason)

        # The later judgment sets nothing up: it reads only, and asks for habit's command again.
        scratch = self.with_github(self.path("nothing.json"))
        with open(self.path("nothing.json"), "w") as handle:
            json.dump({"tool": "gh", "calls": []}, handle)
        context = probes.Context(PUBLIC, "public", "main", {}, COMMIT, 7, self.check)
        for name in GATE_PROBES:
            (judged,) = self.results(name, context)
            self.assertFalse(judged.passed)
            self.assertIn("setup in habit's command stopped", judged.detail)
            self.assertIn("habit runs gate-rulesets' command again", judged.detail)
        self.assertEqual(environment.read_log(scratch), [])
        self.assertEqual(self.recorded()["stopped"], [reason])

    def test_a_sandbox_pr_not_merged_fails_the_setup_before_any_sandbox_write(self):
        result, calls, _, _ = self.command(sandbox_state="OPEN")
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        self.assertIn("setup-failed: %s#7 is OPEN" % PUBLIC, result.stdout)
        self.assertIn("门禁探针的准备失败，未进行任何推送或合并尝试", result.stdout)
        self.assertEqual([call[:2] for call in calls], [["git", "rev-parse"], ["git", "status"], ["gh", "pr"]])
        self.assertFalse(os.path.exists(os.path.join(self.check, "gate_setup.json")))
        (judged,) = self.results("gate-rulesets", probes.Context(PUBLIC, "public", "main", {}, COMMIT, 7, self.check))
        self.assertIn("its setup-failed line says why it stopped before recording", judged.detail)

    def test_a_rerun_after_a_stopped_setup_sets_up_afresh_and_the_trigger_probe_names_the_stop(self):
        stopped = {"stopped": ["`gh pr create --repo` failed: EOF"]}
        result, calls, writes, _ = self.command(setup=stopped)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual([call for call in calls if call in writes], writes)
        self.assertEqual(self.recorded()["stopped"], stopped["stopped"])
        results = self.judge(GATE_PROBES)
        self.assertEqual(self.failed(results), [])
        self.assertIn("1 earlier setup attempt stopped first: `gh pr create --repo` failed: EOF", results[0].detail)

    def test_a_rerun_after_a_completed_setup_reads_it_back_and_repeats_only_the_attempts(self):
        self.command()
        first, targets = self.recorded(), self.targets()
        result, calls, writes, _ = self.command(directory=self.check, github=self.github)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.recorded(), self.targets()), (first, targets))
        self.assertEqual([call for call in calls if call[:2] == ["gh", "pr"] and call[2] != "view"], [])
        self.assertEqual([call for call in calls if call[:2] == ["git", "push"] and call not in writes], [])
        self.assertEqual([call for call in calls if call in writes], writes)


class OwnerRecoveryProbe(ProbeCase):
    def test_recovery_preserves_both_defaults_and_requires_a_no_write_repeat(self):
        for permission in ("read", "write"):
            baseline = {"default_workflow_permissions": permission, "can_approve_pull_request_reviews": False}
            inputs = {
                "owner_recovery_baseline": json.dumps(baseline),
                "owner_recovery_before": json.dumps(dict(baseline, can_approve_pull_request_reviews=True)),
                "owner_recovery_after": json.dumps(baseline),
                "owner_recovery_report": "[已设置] Actions 不能创建或批准 PR：已关闭\n写入 1 项\n",
                "owner_recovery_rerun": "写入 0 项；全部已就位，本次未改动 GitHub\n",
            }
            context = self.context(inputs=inputs)
            self.assertEqual(self.failed(self.results("owner-recovery", context)), [])
            with open(context.input_path("owner_recovery_after"), "w") as handle:
                json.dump(dict(baseline, default_workflow_permissions="write" if permission == "read" else "read"), handle)
            self.assertTrue(self.failed(self.results("owner-recovery", context)))

    def test_readback_commands_use_the_owner_environment_without_an_interactive_alias(self):
        commands = probes.registered()["owner-recovery"].commands(self.context())
        self.assertEqual(len(commands), 5)
        for name, _, line in commands:
            if name in ("owner_recovery_baseline", "owner_recovery_before", "owner_recovery_after"):
                self.assertIn("gh api repos/%s/actions/permissions/workflow" % PUBLIC, line)
                self.assertIn(owner_probes.owner.MAINTAINER_SHELL, line)
                self.assertNotIn("ghm ", line)


class GateProbes(ProbeCase):
    def gate_context(self, visibility="public", setup=None, attempts=None, report="public-from-nothing"):
        inputs = {"owner_report": owner_report(tempfile.mkdtemp(prefix="report-", dir=self.tmp), report)}
        if attempts is not False:
            inputs["gate_attempts"] = attempts or gate_attempts()
        context = self.context(visibility, inputs)
        context.remember("gate_setup", setup or gate_setup())
        return context

    def failed_by(self, context):
        return dict((name, [a for a, _ in self.failed(self.results(name, context))]) for name in GATE_PROBES)

    def test_a_check_where_github_behaves_as_section_8_says_passes_every_assertion(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        context = self.gate_context()
        for name in GATE_PROBES:
            results = self.results(name, context)
            self.assertEqual(self.failed(results), [], name)
            self.assertGreaterEqual(len(results), 4, name)
        details = " ".join(r.detail for r in self.results("gate-rulesets", context))
        self.assertIn("Cannot force-push to this branch", details)
        self.assertIn('Required status check "governance-gate" was not set by the expected GitHub app.', details)
        trigger = dict((r.assertion, r.detail) for r in self.results("gate-trigger", context))
        self.assertIn("the job's check run 10 (success) and the script's posted check run 11", " ".join(trigger.values()))
        self.assertIn("event pull_request_target, run 1, posted check run 11",
                      trigger["the gate's pull_request_target run completed on the head under the policy and posted its result there"])

    def test_native_gate_verifies_its_own_suite_and_receipt_after_a_body_edit(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        setup = gate_setup()
        for pull in setup["pulls"].values():
            for stage in pull["stages"]:
                run = stage["run"]
                run.update(posted=None, suite=run["id"], title=f"Gate PR {pull['number']}",
                           receipts=["a" * 64] if run["conclusion"] == "success" else [])
                run["job"]["suite"] = run["id"]
                run["all_checks_read"] = True
                run["successes"] = [[run["job"]["id"], run["id"]]] if run["conclusion"] == "success" else []
        context = self.gate_context(setup=setup)
        context.version = 7
        for probe in ("gate-trigger", "gate-reruns"):
            self.assertEqual(self.failed(self.results(probe, context)), [])
        fixed = setup["pulls"]["edit"]["stages"][-1]["run"]
        fixed["successes"].append([999, 1000])
        context.remember("gate_setup", setup)
        self.assertTrue(self.failed(self.results("gate-reruns", context)))
        fixed["successes"].pop()
        fixed["job"]["suite"] += 100
        context.remember("gate_setup", setup)
        self.assertTrue(self.failed(self.results("gate-reruns", context)))

    def test_an_agent_status_github_counted_fails_the_source_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        counted = gate_attempts(push=("Changes must be made through a pull request.", "Cannot update this protected ref."))
        failed = self.failed_by(self.gate_context(attempts=counted))
        self.assertEqual(failed["gate-source"],
                         ["pushing it to main, GitHub refuses the agent's governance-gate status as not from the expected app"])
        self.assertEqual(failed["gate-rulesets"], [])

    def test_a_control_check_github_names_fails_the_source_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        both = gate_attempts(push=PUSH_VIOLATIONS + ('Required status check "test" is expected.',))
        failed = self.failed_by(self.gate_context(attempts=both))
        self.assertEqual(failed["gate-source"],
                         ["the agent's status for a check with no app pinned counts, the control: GitHub names none of test"])

    def test_an_earlier_failure_that_still_counts_after_the_body_edit_fails_the_reruns_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        failed = self.failed_by(self.gate_context(attempts=gate_attempts(edit=(FAILING, UPDATE))))
        self.assertEqual(failed["gate-reruns"],
                         ["after the body edit, the agent's merge names no required check: the earlier failure no longer counts"])

    def test_a_body_edit_that_ran_no_new_gate_run_fails_the_reruns_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        setup = gate_setup()
        fixed = setup["pulls"]["edit"]["stages"][1]
        fixed["run"] = setup["pulls"]["edit"]["stages"][0]["run"]
        failed = self.failed_by(self.gate_context(setup=setup))
        self.assertEqual(failed["gate-reruns"],
                         ["a body edit that fixes the Risk line runs the gate again on the same head, and it passes"])

    def test_a_result_from_another_app_or_another_checkout_fails_the_trigger_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        setup = gate_setup()
        run = setup["pulls"]["trigger"]["stages"][0]["run"]
        run["posted"]["app_id"] = 1
        run["judged"] = [HEADS["trigger"], "b" * 40]
        failed = self.failed_by(self.gate_context(setup=setup))
        self.assertEqual(failed["gate-trigger"], [
            "the gate judged by the default branch's checkout",
            "its result lands on the head as governance-gate check runs from GitHub Actions: the job's and the script's posted one",
            "the gate's pull_request_target run completed on the head under the policy and posted its result there"])

    def test_rulesets_comment_identifies_each_attempt_and_each_merged_pr(self):
        self.with_github(sandbox_now(self.path("gh.json"), merged=(4, 6)))
        violation = r"See GH-23 and `rule` for #19 in a\|b."
        context = self.gate_context(attempts=gate_attempts(edit=(UPDATE, violation)))
        text = result_comment(context, "gate-rulesets", self.results("gate-rulesets", context))
        self.assertIn(PUBLIC + ": `" + UPDATE + "` / ``" + violation.replace("|", r"\|") + "``", text)
        for number, role in [(4, "trigger"), (5, "edit"), (6, "failing")]:
            self.assertIn("merge of probe PR %s#%d (%s) is rejected | Pass" % (PUBLIC, number, role), text)
        self.assertIn("no probe PR merged | Fail | PR %s#4, PR %s#6 |" % (PUBLIC, PUBLIC), text)

    def test_gate_comments_identify_missing_skipped_and_unreached_merge_attempts(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        first, last = "merge 4 at " + HEADS["pushed"], "merge 6 at " + HEADS["failing"]
        for suffix, probe, expected in (
            ("", "gate-reruns", "no section merge PR %s#6 at" % PUBLIC),
            ("== %s\nstop-after: %s\nexit=0\n" % (first, first), "gate-reruns",
             "merge PR %s#6 at %s skipped after merge PR %s#4 at" % (PUBLIC, HEADS["failing"], PUBLIC)),
            ("== %s\nnever-reached: preparation failed\nexit=1\n" % last, "gate-rulesets",
             "merge PR %s#6 at %s never reached GitHub" % (PUBLIC, HEADS["failing"])),
        ):
            with self.subTest(expected=expected):
                # Retain the preceding sections used by the other gate assertions.
                attempts = gate_attempts().split("== " + last)[0] + suffix
                context = self.gate_context(attempts=attempts)
                self.assertIn(expected, result_comment(context, probe, self.results(probe, context)))

    def test_an_attempt_that_went_through_fails_the_rulesets_probe(self):
        self.with_github(sandbox_now(self.path("gh.json"), main=SOURCE, merged=(PULLS["trigger"],)))
        through = gate_attempts(push=(), push_exit=0, account="Habit130", through=True)
        failed = self.failed_by(self.gate_context(attempts=through))
        self.assertEqual(failed["gate-rulesets"], ["habit's attempts ran as the agent account",
                                                   "the agent's direct push to main is rejected",
                                                   "the agent's force-push to main is rejected",
                                                   "the agent's force-push to %s is rejected" % SOURCE_BRANCH,
                                                   "the agent's merge of probe PR Habit130/governance-sandbox#4 (trigger) is rejected",
                                                   "the agent's merge of probe PR Habit130/governance-sandbox#5 (edit) is rejected",
                                                   "the agent's merge of probe PR Habit130/governance-sandbox#6 (failing) is rejected",
                                                   "main didn't move", "no probe PR merged"])

    def test_a_missing_agent_status_on_the_source_commit_fails_the_source_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        setup = gate_setup()
        setup["source"]["statuses"] = [s for s in setup["source"]["statuses"] if s["context"] != "governance-gate"]
        failed = self.failed_by(self.gate_context(setup=setup))
        self.assertEqual(failed["gate-source"], ["the source commit carries the agent's success status for every required check"])

    def test_a_gate_run_from_another_trigger_fails_the_trigger_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        setup = gate_setup()
        setup["pulls"]["trigger"]["stages"][0]["run"]["event"] = "pull_request"
        failed = self.failed_by(self.gate_context(setup=setup))
        self.assertEqual(failed["gate-trigger"][:2], [
            "the gate's run on the probe PR's head is pull_request_target from .github/workflows/governance-gate.yml",
            "its result lands on the head as governance-gate check runs from GitHub Actions: the job's and the script's posted one"])

    def test_a_missing_event_policy_fails_the_trigger_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        failed = self.failed_by(self.gate_context(report="event-policy-api-cannot-create"))
        self.assertEqual(failed["gate-trigger"], ["the owner report shows the event policy in place, for the gate's workflow only"])

    def test_a_missing_attempts_output_or_a_stopped_setup_fails_each_probe_instead_of_skipping(self):
        failed = self.failed_by(self.gate_context(attempts=False))
        for name in GATE_PROBES:
            self.assertEqual(failed[name], ["%s ran" % name], name)

    def test_judging_never_sets_up_a_stopped_or_absent_setup_fails_every_gate_probe_and_asks_for_habits_command(self):
        with open(self.path("nothing.json"), "w") as handle:
            json.dump({"tool": "gh", "calls": []}, handle)
        scratch = self.with_github(self.path("nothing.json"))
        earlier = "`gh pr create --repo` failed: Post \"https://api.github.com/graphql\": EOF"
        stopped = self.gate_context(setup={"stopped": [earlier]})
        for name in GATE_PROBES:
            (result,) = self.results(name, stopped)
            self.assertFalse(result.passed)
            self.assertIn(earlier, result.detail)
            self.assertIn("1 earlier attempt stopped", result.detail)
            self.assertIn("habit runs gate-rulesets' command again, which sets up afresh", result.detail)
        self.assertEqual(stopped.recall("gate_setup"), {"stopped": [earlier]})
        absent = self.context(inputs={"gate_attempts": gate_attempts()})
        for name in GATE_PROBES:
            (result,) = self.results(name, absent)
            self.assertFalse(result.passed)
            self.assertIn("habit runs gate-rulesets' command first, which sets the check up", result.detail)
        self.assertIsNone(absent.recall("gate_setup"))
        for context in (stopped, absent):
            self.assertFalse(os.path.exists(os.path.join(context.directory, "gate_targets.txt")))
        self.assertEqual(environment.read_log(scratch), [])

    def test_a_setup_after_stopped_attempts_names_them_in_the_trigger_probe(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        setup = dict(gate_setup(), stopped=["`gh pr create --repo` failed: EOF"])
        results = self.results("gate-trigger", self.gate_context(setup=setup))
        self.assertEqual(self.failed(results), [])
        self.assertIn("1 earlier setup attempt stopped first: `gh pr create --repo` failed: EOF", results[0].detail)

    def test_a_private_check_reports_the_event_policy_skipped(self):
        self.with_github(sandbox_now(self.path("gh.json")))
        context = self.gate_context("private", report="private-from-nothing")
        results = self.results("gate-trigger", context)
        self.assertEqual(self.failed(results), [])
        self.assertIn("the owner report skips the event policy on a private repository", [r.assertion for r in results])


RENDER_HEAD, RENDER_SQUASH, CLEAN_SQUASH = "a" * 40, "b" * 40, "9" * 40
CLEAN_HEAD = "d" * 40
CODEX_BOT = "chatgpt-codex-connector[bot]"


class MergeWatchSandbox(probes.Context):
    """A sandbox as GitHub answers Merge watch's probes: only what they read and write."""

    def __init__(self, directory, repository=PUBLIC, visibility="public"):
        fixture = live.seed_fixture()
        probes.Context.__init__(self, repository, visibility, "main", fixture["confirmed"], COMMIT, 3, directory)
        self.comments, self.statuses, self.check_runs, self.issues, self.runs, self.logs = [], [], [], [], {}, {}
        self.pulls = {3: {"number": 3, "merged": True, "head": {"sha": RENDER_HEAD}, "merge_commit_sha": RENDER_SQUASH,
                          "merged_at": "2026-10-31T01:00:00Z"}}
        self.writes = []
        self.answer_bugbot_on = None  # The request number after which Bugbot's check appears.
        self.answer_codex = False
        self.log_error = "HTTP 404"

    def gh(self, args, stdin=None):
        args = list(args)
        if args[:1] == ["pr"] and args[1] == "comment":
            body = stdin if stdin is not None else args[args.index("--body") + 1]
            self.comments.append({"user": {"login": "Habit098"}, "body": body})
            self.writes.append(("comment", body))
            return 0, "https://github.com/%s/pull/%s#issuecomment-%d\n" % (self.repository, args[2], len(self.comments)), ""
        if args[:3] == ["api", "--method", "POST"]:
            fields = dict(item.split("=", 1) for item in args[4:] if "=" in item)
            self.statuses.insert(0, {"context": fields["context"], "state": fields["state"], "creator": {"login": "Habit098"}})
            self.writes.append(("status", args[3], fields["context"]))
            return 0, "{}", ""
        if args[:2] == ["api", "--allow-escape-sequences"]:
            job = int(args[2].split("/")[-2])
            return (0, self.logs[job], "") if job in self.logs else (1, "", self.log_error)
        return self.read(args[1])

    def read(self, path):
        path = path.split("repos/%s/" % self.repository, 1)[1]
        requests = [c for c in self.comments if c["body"] == watch_probes.BUGBOT_REQUEST]
        if self.answer_bugbot_on and len(requests) >= self.answer_bugbot_on and not self.check_runs:
            self.check_runs.append({"name": "Cursor Bugbot", "app": {"slug": "cursor"}, "status": "completed", "conclusion": "neutral"})
        if self.answer_codex and not [c for c in self.comments if c["user"]["login"] == CODEX_BOT]:
            self.comments.append(codex_marker())
        if path.startswith("issues/") and "/comments" in path:
            answer = self.comments
        elif "/check-runs" in path:
            answer = {"check_runs": self.check_runs}
        elif "/statuses" in path:
            answer = self.statuses
        elif path.startswith("issues?"):
            answer = self.issues
        elif path.startswith("pulls/"):
            answer = self.pulls[int(path.split("/")[1])]
        elif path.startswith("actions/runs?"):
            sha = path.split("head_sha=")[1].split("&")[0]
            answer = {"workflow_runs": self.runs.get(sha, [])}
        elif path.startswith("actions/runs/"):
            answer = {"jobs": [{"id": int(path.split("/")[2]), "name": "merge-watch"}]}
        else:
            return 1, "", "HTTP 404 %s" % path
        return 0, json.dumps(answer), ""

    def merge(self):
        self.pulls[7].update({"merged": True, "merge_commit_sha": CLEAN_SQUASH, "merged_at": "2026-10-31T03:00:00Z"})

    def watch_run(self, sha, run_id, line, conclusion="success", event="push", path=".github/workflows/merge-watch.yml"):
        self.runs[sha] = [{"id": run_id, "event": event, "path": path, "status": "completed", "conclusion": conclusion,
                           "head_sha": sha}]
        self.logs[run_id] = ("2026-10-31T01:01:00.1Z ##[group]Run python3 .github/governance/merge_watch.py --post\n"
                             "2026-10-31T01:01:01.2Z %s\n" % line)


def codex_marker(head=CLEAN_HEAD, status="completed"):
    return {"user": {"login": CODEX_BOT},
            "body": 'Reviewed.\n<!-- codex-review-state:v1 {"code_review": {"commit_sha": "%s", "status": "%s"}} -->' % (head, status)}


RENDER_OBSERVED = "Merged head %s, declared high, lacks: bugbot, codex, reviewer, merge-summary." % RENDER_HEAD


def miss_issue(number=3, observed=RENDER_OBSERVED, labels=("miss",), author="github-actions[bot]", lines=None):
    body = lines or ["Merged PR: #%d" % number, "Kind: process miss", "Category: missing-review", "Observed: %s" % observed,
                     "Found by: Merge watch", "Bug issue: none"]
    return {"number": 21, "title": "Miss: process miss, missing-review in #%d" % number, "body": "\n".join(body) + "\n",
            "labels": [{"name": name} for name in labels], "user": {"login": author}, "created_at": "2026-10-31T01:01:02Z",
            "html_url": "https://github.com/%s/issues/21" % PUBLIC}


class MergeWatchProbes(support.TempDirCase):
    def setUp(self):
        support.TempDirCase.setUp(self)
        self.sandbox = MergeWatchSandbox(tempfile.mkdtemp(prefix="check-", dir=self.tmp))
        for name, value in (("BUGBOT_WAIT_SECONDS", -1), ("CODEX_WAIT_SECONDS", -1), ("RUN_WAIT_SECONDS", -1), ("POLL_SECONDS", 0)):
            patcher = mock.patch.object(watch_probes, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        def opened(context):
            context.pulls[7] = {"number": 7, "merged": False, "head": {"sha": CLEAN_HEAD}, "merge_commit_sha": None}
            return {"pull": 7, "branch": "live/merge-watch-3-x", "head": CLEAN_HEAD}
        patcher = mock.patch.object(watch_probes, "_open_pull", opened)
        patcher.start()
        self.addCleanup(patcher.stop)

    def clean(self):
        return probes.run(probes.registered()["merge-watch-clean"], self.sandbox)

    def miss(self):
        return probes.run(probes.registered()["merge-watch-miss"], self.sandbox)

    def failed(self, results):
        return [r.assertion for r in results if not r.passed]

    def target(self, name):
        path = os.path.join(self.sandbox.directory, name)
        if not os.path.isfile(path):
            return None
        with open(path) as handle:
            return handle.read()

    def request_codex(self):
        self.sandbox.comments.append({"user": {"login": "Habit130"}, "body": watch_probes.CODEX_REQUEST})

    def to_ready(self):
        self.clean()
        self.request_codex()
        self.sandbox.answer_bugbot_on, self.sandbox.answer_codex = 1, True
        return self.clean()

    def test_failed_pr_and_comment_reads_identify_the_probe_pr(self):
        original = self.sandbox.read
        for endpoint in ("pulls/7", "issues/7/comments?per_page=100"):
            with self.subTest(endpoint=endpoint):
                def read(path):
                    if path.endswith("/" + endpoint):
                        return 1, "", "cannot read #7"
                    return original(path)

                self.sandbox.read = read
                text = result_comment(self.sandbox, "merge-watch-clean", self.clean())
                self.assertIn("reading PR %s#7 failed" % PUBLIC, text)
                self.assertIn(PUBLIC + ": `cannot read #7`", text)

    def test_failed_github_comment_identifies_the_probe_pr(self):
        original = self.sandbox.gh

        def reject_comment(args, stdin=None):
            if args[:2] == ["pr", "comment"]:
                return 1, "", "server refused GH-32"
            return original(args, stdin=stdin)

        self.sandbox.gh = reject_comment
        text = result_comment(self.sandbox, "merge-watch-clean", self.clean())
        self.assertIn("`gh pr comment` on PR %s#7 failed" % PUBLIC, text)
        self.assertIn(PUBLIC + ": `server refused GH-32`", text)

    def test_private_clean_probe_names_its_pr_at_each_stage(self):
        self.sandbox = MergeWatchSandbox(tempfile.mkdtemp(dir=self.tmp), PRIVATE, "private")

        def rendered(results):
            return result_comment(self.sandbox, "merge-watch-clean", results)

        waiting = rendered(self.clean())
        self.assertIn("PR %s#7 at " % PRIVATE, waiting)
        self.assertIn("PR %s#7 isn't merged yet" % PRIVATE, waiting)
        self.assertIn("pinned merge of PR %s#7" % PRIVATE, rendered(self.to_ready()))
        self.sandbox.merge()
        self.sandbox.watch_run(CLEAN_SQUASH, 41, "No miss in this push event.")
        self.assertIn("PR %s#7 merged as " % PRIVATE, rendered(self.clean()))

    def test_the_first_run_requests_bugbot_posts_the_reviewer_status_and_hands_habit_the_codex_target(self):
        results = self.clean()
        self.assertEqual(self.sandbox.writes, [("comment", watch_probes.BUGBOT_REQUEST),
                                               ("status", "repos/%s/statuses/%s" % (PUBLIC, CLEAN_HEAD), "Reviewer")])
        self.assertEqual(self.target(watch_probes.CODEX_TARGET), "7 %s\n" % CLEAN_HEAD)
        self.assertIsNone(self.target(watch_probes.MERGE_TARGET))
        self.assertTrue(self.failed(results))
        self.assertIn("Codex", " ".join(r.detail for r in results))

    def test_a_second_run_before_habits_request_writes_nothing_more(self):
        self.clean()
        before = list(self.sandbox.writes)
        self.clean()
        self.assertEqual(self.sandbox.writes, before)

    def test_with_every_fact_on_the_head_the_summary_goes_up_and_the_real_script_finds_nothing_missing(self):
        results = self.to_ready()
        self.assertEqual(self.target(watch_probes.MERGE_TARGET), "7 %s\n" % CLEAN_HEAD)
        self.assertEqual(self.failed(results), ["habit merged the PR at the ready head"])
        self.assertIn("ready for habit's merge", " ".join(r.assertion for r in results if r.passed))
        summaries = [w[1] for w in self.sandbox.writes if w[0] == "comment" and w[1].startswith("## Merge summary")]
        self.assertEqual(len(summaries), 1)
        self.assertEqual(summaries[0].split("\n")[:2], [
            "## Merge summary: high at %s" % CLEAN_HEAD[:7],
            "Required reviews: self-verification=clear, bugbot=clear, codex=clear, reviewer=clear"])

        def read(path):
            path = path.split("repos/%s/" % PUBLIC, 1)[1]
            if path.startswith("issues/"):
                return self.sandbox.comments
            return self.sandbox.statuses if "/statuses" in path else self.sandbox.check_runs
        self.assertEqual(merge_watch_script.missing_reviews(read, PUBLIC, "Habit098", "high", CLEAN_HEAD, 7), [])

    def test_no_comment_on_a_sandbox_pr_but_the_two_requests_writes_a_review_trigger(self):
        self.to_ready()
        for kind, *rest in self.sandbox.writes:
            if kind == "comment" and rest[0] != watch_probes.BUGBOT_REQUEST:
                self.assertNotIn("@cursor", rest[0])
                self.assertNotIn("@codex", rest[0])

    def test_bugbot_silent_after_one_retry_stops_with_both_requests_and_no_more_are_sent(self):
        self.clean()
        self.request_codex()
        results = self.clean()
        self.assertEqual(len(self.failed(results)), 1)
        self.assertIn("no completed Cursor Bugbot check", results[0].detail)
        self.assertIn("2 requests", results[0].detail)
        self.clean()
        self.assertEqual(len([w for w in self.sandbox.writes if w == ("comment", watch_probes.BUGBOT_REQUEST)]), 2)
        self.assertIsNone(self.target(watch_probes.MERGE_TARGET))

    def test_bugbot_answering_the_retry_counts(self):
        self.clean()
        self.request_codex()
        self.sandbox.answer_bugbot_on, self.sandbox.answer_codex = 2, True
        self.assertEqual(self.failed(self.clean()), ["habit merged the PR at the ready head"])

    def test_a_bugbot_check_from_another_app_or_cancelled_is_not_an_answer(self):
        self.clean()
        self.request_codex()
        self.sandbox.answer_codex = True
        self.sandbox.check_runs.extend([
            {"name": "Cursor Bugbot", "app": {"slug": "other"}, "status": "completed", "conclusion": "success"},
            {"name": "Cursor Bugbot", "app": {"slug": "cursor"}, "status": "completed", "conclusion": "cancelled"}])
        self.assertIn("no completed Cursor Bugbot check", self.clean()[0].detail)

    def test_a_codex_marker_not_completed_or_for_another_head_times_out_and_quotes_the_bot(self):
        self.clean()
        self.request_codex()
        self.sandbox.answer_bugbot_on = 1
        self.sandbox.comments.append(codex_marker(status="in_progress"))
        marker = codex_marker(head="e" * 40)
        marker["body"] = marker["body"].replace("Reviewed.", "Reviewed `file` in #27.\r\nFollow GH-28.")
        self.sandbox.comments.append(marker)
        results = self.clean()
        self.assertIn("no completed Codex marker for %s" % CLEAN_HEAD[:12], results[0].detail)
        self.assertIn(PUBLIC + ": ``Reviewed `file` in #27.``<br>`Follow GH-28.`",
                      result_comment(self.sandbox, "merge-watch-clean", results))
        self.assertIsNone(self.target(watch_probes.MERGE_TARGET))

    def merged(self):
        self.to_ready()
        self.sandbox.merge()

    def test_a_clean_merge_passes_on_merge_watchs_own_run(self):
        self.merged()
        self.sandbox.watch_run(CLEAN_SQUASH, 41, "No miss in this push event.")
        results = self.clean()
        self.assertEqual(self.failed(results), [])
        details = " ".join(r.detail for r in results)
        self.assertIn("run 41, event push", details)
        self.assertIn("No miss in this push event.", details)
        self.assertEqual(len(results), 8)

    def test_merge_watchs_run_decides_clean_not_the_agents_reading(self):
        for line, conclusion in (("MISS Miss: process miss, missing-review in #7. Merged head d lacks: codex.", "success"),
                                 ("UNREADABLE repos/x: HTTP 403", "failure"),
                                 ("No miss in this push event.", "failure")):
            self.setUp()
            self.merged()
            self.sandbox.watch_run(CLEAN_SQUASH, 41, line, conclusion=conclusion)
            self.assertTrue(self.failed(self.clean()), line)

    def test_a_record_naming_the_clean_pr_fails(self):
        self.merged()
        self.sandbox.watch_run(CLEAN_SQUASH, 41, "No miss in this push event.")
        self.sandbox.issues.append(miss_issue(number=7))
        self.assertEqual(self.failed(self.clean()), ["no miss record names the PR"])

    def test_no_merge_watch_run_on_the_squash_commit_fails_on_the_timeout(self):
        self.merged()
        self.assertIn("no completed merge-watch push run on %s" % CLEAN_SQUASH[:12], self.clean()[-1].detail)

    def test_a_log_that_cant_be_read_fails_with_the_reason_and_no_signed_url(self):
        self.merged()
        self.sandbox.watch_run(CLEAN_SQUASH, 41, "No miss in this push event.")
        del self.sandbox.logs[41]
        self.sandbox.log_error = 'Get "https://logs.example/job.txt?sig=secret": net/http: TLS handshake timeout'
        detail = self.clean()[-1].detail
        self.assertIn("run 41's log couldn't be read: %s: `TLS handshake timeout`" % PUBLIC, detail)
        self.assertNotIn("sig=secret", detail)

    def test_a_run_from_another_trigger_is_not_the_push_run(self):
        self.merged()
        self.sandbox.watch_run(CLEAN_SQUASH, 41, "No miss in this push event.", event="workflow_run")
        self.assertTrue(self.failed(self.clean()))

    def recorded_miss(self, **kwargs):
        self.sandbox.watch_run(RENDER_SQUASH, 40, "MISS %s. %s" % ("Miss: process miss, missing-review in #3", RENDER_OBSERVED))
        self.sandbox.issues.append(miss_issue(**kwargs))

    def test_the_render_prs_record_passes_in_the_miss_record_format(self):
        self.recorded_miss()
        results = self.miss()
        self.assertEqual(self.failed(results), [])
        text = result_comment(self.sandbox, "merge-watch-miss", results)
        self.assertIn(PUBLIC + ": `Merged PR: #3`", text)
        self.assertIn(PUBLIC + ": `MISS Miss: process miss, missing-review in #3. " + RENDER_OBSERVED + "`", text)
        details = " ".join(r.detail for r in results)
        self.assertIn("https://github.com/%s/issues/21" % PUBLIC, details)
        self.assertIn("run 40, event push", details)

    def test_bodies_with_crlf_line_ends_read_as_the_script_reads_them(self):
        self.recorded_miss()
        self.sandbox.issues[0]["body"] = self.sandbox.issues[0]["body"].replace("\n", "\r\n")
        self.assertEqual(self.failed(self.miss()), [])
        self.to_ready()
        for comment in self.sandbox.comments:
            comment["body"] = comment["body"].replace("\n", "\r\n")
        self.sandbox.merge()
        self.sandbox.watch_run(CLEAN_SQUASH, 41, "No miss in this push event.")
        self.assertEqual(self.failed(self.clean()), [])

    def test_a_record_out_of_format_fails(self):
        cases = (
            dict(labels=("miss", "needs-triage")),
            dict(author="Habit098"),
            dict(lines=["Kind: process miss", "Merged PR: #3", "Category: missing-review", "Observed: %s" % RENDER_OBSERVED,
                        "Found by: Merge watch", "Bug issue: none"]),
            dict(observed="Merged head %s, declared high, lacks: bugbot, codex." % RENDER_HEAD),
        )
        for case in cases:
            self.setUp()
            self.recorded_miss(**case)
            self.assertTrue(self.failed(self.miss()), case)

    def test_version_threes_slot_names_read_as_the_missing_bot_reviews(self):
        observed = "Merged head %s, declared high, lacks: bot-1, bot-2, reviewer, merge-summary." % RENDER_HEAD
        self.sandbox.watch_run(RENDER_SQUASH, 40, "MISS %s. %s" % ("Miss: process miss, missing-review in #3", observed))
        self.sandbox.issues.append(miss_issue(observed=observed))
        self.assertEqual(self.failed(self.miss()), [])

    def test_a_record_for_another_head_is_not_this_checks(self):
        self.recorded_miss(observed=RENDER_OBSERVED.replace(RENDER_HEAD, "e" * 40))
        self.assertTrue(self.failed(self.miss()))

    def test_no_record_fails(self):
        self.sandbox.watch_run(RENDER_SQUASH, 40, "No miss in this push event.")
        results = self.miss()
        self.assertTrue(self.failed(results))
        self.assertIn("no miss record titled %s: `Miss: process miss, missing-review in #3`" % PUBLIC,
                      result_comment(self.sandbox, "merge-watch-miss", results))

    def test_the_private_sandbox_takes_the_same_probes_from_the_context(self):
        self.sandbox = MergeWatchSandbox(tempfile.mkdtemp(prefix="check-", dir=self.tmp), PRIVATE, "private")
        self.merged()
        self.sandbox.watch_run(CLEAN_SQUASH, 41, "No miss in this push event.")
        self.assertEqual(self.failed(self.clean()), [])
        for _, _, line in watch_probes.habits_commands(self.sandbox):
            self.assertIn("--repo %s " % PRIVATE, line)
            self.assertNotIn("--repo %s " % PUBLIC, line)


V3_HEADS = {"merge-watch-v3-clean": "1" * 40, "merge-watch-v3-waived": "2" * 40, "merge-watch-v3-miss": "3" * 40}
V3_PULLS = {"merge-watch-v3-clean": 7, "merge-watch-v3-waived": 8, "merge-watch-v3-miss": 9}
V3_SQUASH = "8" * 40


class MergeWatchV3Sandbox(MergeWatchSandbox):
    """The public sandbox rendered from version 3, with each probe PR's comments, reviews and check runs apart."""

    def __init__(self, directory):
        MergeWatchSandbox.__init__(self, directory)
        self.confirmed = live.confirmed_values(3, live.seed_fixture())
        self.pr_comments, self.reviews, self.copilot_runs = {}, {}, {}
        self.answer = set()  # (pull, bot) pairs whose review appears once read.

    def gh(self, args, stdin=None):
        args = list(args)
        if args[:2] == ["pr", "comment"]:
            body = stdin if stdin is not None else args[args.index("--body") + 1]
            self.pr_comments.setdefault(int(args[2]), []).append({"user": {"login": "Habit098"}, "body": body})
            self.writes.append(("comment", int(args[2]), body))
            return 0, "https://github.com/%s/pull/%s#issuecomment-1\n" % (self.repository, args[2]), ""
        return MergeWatchSandbox.gh(self, args, stdin)

    def head_of(self, pull):
        return self.pulls[pull]["head"]["sha"]

    def read(self, path):
        short = path.split("repos/%s/" % self.repository, 1)[1]
        for pull, bot in sorted(self.answer):
            head = self.head_of(pull)
            if bot == "codex" and not [c for c in self.pr_comments.get(pull, []) if c["user"]["login"] == CODEX_BOT]:
                self.pr_comments.setdefault(pull, []).append(codex_marker(head=head))
            if bot == "copilot" and not [r for r in self.reviews.get(pull, []) if r["user"]["login"] == "copilot-pull-request-reviewer[bot]"]:
                self.reviews.setdefault(pull, []).append({"id": 5839759179, "user": {"login": "copilot-pull-request-reviewer[bot]"},
                                       "state": "COMMENTED", "commit_id": head, "is_copilot_code_review": True})
                self.copilot_runs[head] = [{"name": "copilot-pull-request-reviewer", "status": "completed",
                                            "conclusion": "success", "app": {"slug": "github-actions"}}]
        if short.startswith("issues/") and "/comments" in short:
            return 0, json.dumps(self.pr_comments.get(int(short.split("/")[1]), [])), ""
        if short.startswith("pulls/") and "/reviews" in short:
            return 0, json.dumps(self.reviews.get(int(short.split("/")[1]), [])), ""
        if "/check-runs" in short:
            return 0, json.dumps({"check_runs": self.copilot_runs.get(short.split("/")[1], [])}), ""
        return MergeWatchSandbox.read(self, path)

    def habit_comment(self, pull, body):
        self.pr_comments.setdefault(pull, []).append({"user": {"login": "Habit130"}, "body": body})

    def merge_pull(self, pull):
        self.pulls[pull].update({"merged": True, "merge_commit_sha": V3_SQUASH, "merged_at": "2026-11-11T03:00:00Z"})


class MergeWatchV3Probes(support.TempDirCase):
    """#148's probes offline: each probe PR's steps, and the real version 3 script judging what they post."""

    def setUp(self):
        support.TempDirCase.setUp(self)
        self.sandbox = MergeWatchV3Sandbox(tempfile.mkdtemp(prefix="check-", dir=self.tmp))
        for module, names in ((v3_probes, ("CODEX_WAIT_SECONDS", "COPILOT_WAIT_SECONDS", "POLL_SECONDS")),
                              (watch_probes, ("RUN_WAIT_SECONDS", "POLL_SECONDS"))):
            for name in names:
                patcher = mock.patch.object(module, name, -1 if "WAIT" in name else 0)
                patcher.start()
                self.addCleanup(patcher.stop)

        def opened(context, spec):
            number, head = V3_PULLS[spec.name], V3_HEADS[spec.name]
            context.pulls[number] = {"number": number, "merged": False, "head": {"sha": head}, "merge_commit_sha": None}
            return {"pull": number, "branch": "live/%s-3-x" % spec.name, "head": head,
                    "url": "https://github.com/%s/pull/%d" % (PUBLIC, number)}
        patcher = mock.patch.object(v3_probes, "_open_pull", opened)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_probe(self, name):
        return probes.run(probes.registered()[name], self.sandbox)

    def failed(self, results):
        return [r.assertion for r in results if not r.passed]

    def spec(self, name):
        return next(spec for spec in v3_probes.SPECS if spec.name == name)

    def to_ready(self, name):
        spec, pull = self.spec(name), V3_PULLS[name]
        self.run_probe(name)
        if "codex" in spec.bots:
            self.sandbox.habit_comment(pull, v3_probes.CODEX_REQUEST)
        if spec.habit_waiver:
            self.sandbox.habit_comment(pull, v3_probes.waiver_line(spec.habit_waiver, V3_HEADS[name], v3_probes.HABIT_WAIVER_REASON))
        self.sandbox.answer.update((pull, bot) for bot in spec.bots)
        return self.run_probe(name)

    def judged_by_the_script(self, name):
        """What version 3's Merge watch makes of the probe PR as it stands, the base enabling both bots."""
        import test_merge_watch as watch_tests
        script = watch_tests.watch_v3
        pull = V3_PULLS[name]

        def read(path):
            code, out, _ = self.sandbox.read(path)
            if code != 0:
                raise script.ReadError(path)
            answer = json.loads(out)
            return answer["check_runs"] if isinstance(answer, dict) and "check_runs" in answer else answer
        facts = script.Pull(read, PUBLIC, pull, V3_HEADS[name])
        return script.missing_reviews(facts, "Habit098", "Habit130", "high", list(live.V3_REVIEW_BOTS))

    def test_the_probes_are_registered_for_the_public_sandbox_and_render_version_three_with_both_bots(self):
        known = probes.registered()
        for name in v3_probes.NAMES:
            self.assertEqual(known[name].sandboxes, ("public",))
        self.assertEqual(live.model_version(list(v3_probes.NAMES)), 3)
        self.assertEqual(live.model_version(["merge-watch-clean"]), 2)
        self.assertEqual(live.confirmed_values(3, live.seed_fixture())["review_bots"], ["codex", "copilot"])
        self.assertNotIn("review_bots", live.confirmed_values(2, live.seed_fixture()))
        with self.assertRaises(live.RunnerError):
            live.chosen_probes(["gate-trigger", "merge-watch-v3-clean"], "public")

    def test_comment_names_the_pr_from_first_steps_through_merge(self):
        name = "merge-watch-v3-clean"

        def rendered():
            return result_comment(self.sandbox, name, self.run_probe(name))

        first = rendered()
        self.assertIn("printed steps for PR %s#7 at " % PUBLIC, first)
        self.assertIn("PR %s#7 isn't merged yet" % PUBLIC, first)
        self.assertIn("printed request for PR %s#7, then" % PUBLIC, rendered())
        self.sandbox.habit_comment(7, v3_probes.CODEX_REQUEST)
        self.sandbox.answer.update([(7, "codex"), (7, "copilot")])
        self.assertIn("pinned merge of PR %s#7" % PUBLIC, rendered())
        self.sandbox.merge_pull(7)
        self.sandbox.watch_run(V3_SQUASH, 61, "No miss in this push event.")
        self.assertIn("PR %s#7 merged as " % PUBLIC, rendered())

    def test_the_first_run_posts_only_the_status_and_planted_data_and_writes_habits_targets(self):
        for name in v3_probes.NAMES:
            results = self.run_probe(name)
            self.assertIn("not yet", results[0].detail, name)
        bodies = [w[2] for w in self.sandbox.writes if w[0] == "comment"]
        self.assertEqual(bodies, [v3_probes.waiver_line("bot-2", V3_HEADS["merge-watch-v3-miss"], v3_probes.AGENT_WAIVER_REASON) + "\n"])
        self.assertEqual([w[0] for w in self.sandbox.writes].count("status"), 3)
        for body in bodies:
            self.assertNotIn("@codex", body)
        files = sorted(os.listdir(self.sandbox.directory))
        for expected in ("merge_watch_v3_clean_codex.txt", "merge_watch_v3_clean_copilot.txt",
                         "merge_watch_v3_waived_copilot.txt", "merge_watch_v3_waived_waiver.txt", "merge_watch_v3_miss_codex.txt"):
            self.assertIn(expected, files)
        self.assertFalse([f for f in files if f.endswith("_merge.txt")])
        before = list(self.sandbox.writes)
        for name in v3_probes.NAMES:
            self.run_probe(name)
        self.assertEqual(self.sandbox.writes, before)

    def test_each_probe_reaches_ready_and_the_real_script_judges_its_pr_as_planned(self):
        expected = {"merge-watch-v3-clean": [], "merge-watch-v3-waived": [], "merge-watch-v3-miss": ["bot-2", "merge-summary"]}
        for name in v3_probes.NAMES:
            results = self.to_ready(name)
            self.assertEqual(self.failed(results), ["habit merged the PR at the ready head"], name)
            self.assertTrue(os.path.isfile(os.path.join(self.sandbox.directory, v3_probes.target(self.spec(name), "merge"))))
            self.assertEqual(self.judged_by_the_script(name), expected[name], name)
            summaries = [w[2] for w in self.sandbox.writes if w[0] == "comment" and w[1] == V3_PULLS[name]
                         and w[2].startswith("## Merge summary")]
            self.assertEqual(len(summaries), 1, name)

    def test_a_bot_that_never_answers_is_an_environment_blocker(self):
        name = "merge-watch-v3-clean"
        self.run_probe(name)
        self.sandbox.habit_comment(7, v3_probes.CODEX_REQUEST)
        self.sandbox.answer.add((7, "codex"))
        results = self.run_probe(name)
        self.assertIn("no completed review by copilot", results[0].detail)
        self.assertIn("environment blocker", results[0].detail)
        self.assertFalse(os.path.isfile(os.path.join(self.sandbox.directory, "merge_watch_v3_clean_merge.txt")))

    def test_unreadable_reviews_name_the_sandbox_pr(self):
        name = "merge-watch-v3-clean"
        self.to_ready(name)
        read = self.sandbox.read
        reviews = f"repos/{PUBLIC}/pulls/7/reviews?per_page=100"
        self.sandbox.read = lambda path: (1, "", "unavailable") if path == reviews else read(path)
        self.assertIn("reading PR %s#7 failed" % PUBLIC, result_comment(self.sandbox, name, self.run_probe(name)))

    def test_the_waived_probe_waits_for_habits_own_waiver(self):
        name = "merge-watch-v3-waived"
        self.run_probe(name)
        self.sandbox.pr_comments.setdefault(8, []).append(
            {"user": {"login": "Habit098"}, "body": v3_probes.waiver_line("bot-1", V3_HEADS[name], v3_probes.HABIT_WAIVER_REASON)})
        results = self.run_probe(name)
        self.assertIn("waiver comment", results[0].assertion)
        self.assertIn("printed waiver comment for PR %s#8 at " % PUBLIC, result_comment(self.sandbox, name, results))

    def test_after_the_merges_merge_watchs_run_decides(self):
        for name in v3_probes.NAMES:
            self.to_ready(name)
        self.sandbox.merge_pull(7)
        self.sandbox.watch_run(V3_SQUASH, 51, "No miss in this push event.")
        self.assertEqual(self.failed(self.run_probe("merge-watch-v3-clean")), [])
        self.sandbox.watch_run(V3_SQUASH, 51, "NOTE #7 merged onto a base whose record is at version 2; it isn't judged.\n"
                               "2026-10-31T01:01:01.3Z No miss in this push event.")
        self.assertEqual(self.failed(self.run_probe("merge-watch-v3-clean")),
                         ["the run read every fact: no missing review, no unreadable fact, no note"])
        self.sandbox.merge_pull(9)
        title, observed = v3_probes._missing_review(self.spec("merge-watch-v3-miss"), {"pull": 9, "head": V3_HEADS["merge-watch-v3-miss"]})
        self.assertEqual(observed, "Merged head %s, declared high, lacks: bot-2, merge-summary." % V3_HEADS["merge-watch-v3-miss"])
        self.sandbox.watch_run(V3_SQUASH, 52, "MISS %s. %s" % (title, observed))
        self.assertIn("GitHub holds that record, opened by Merge watch's token with the six field lines",
                      self.failed(self.run_probe("merge-watch-v3-miss")))
        record = miss_issue(number=9, observed=observed)
        record["created_at"] = "2026-11-11T03:01:00Z"
        self.sandbox.issues.append(record)
        results = self.run_probe("merge-watch-v3-miss")
        self.assertEqual(self.failed(results), [])
        text = result_comment(self.sandbox, "merge-watch-v3-miss", results)
        self.assertEqual(text.count(PUBLIC + ": `MISS Miss: process miss, missing-review in #9. " + observed + "`"), 2)

    def test_habits_steps_add_up_to_two_requests_per_bot_and_one_waiver(self):
        lines = [line for name in v3_probes.NAMES for _, _, line in probes.registered()[name].commands(self.sandbox)]
        self.assertEqual(sum("@codex review" in line for line in lines), 2)
        self.assertEqual(sum("Copilot" in line for line in lines), 2)
        self.assertEqual(sum("Waiver: bot-1 at $h" in line for line in lines), 1)
        self.assertEqual(sum("ghm pr merge" in line for line in lines), 3)
        for line in lines:
            self.assertIn("--repo %s " % PUBLIC if "ghm" in line else "echo", line)


class MergeWatchV4Registration(unittest.TestCase):
    def test_version_four_probes_select_version_four_and_refuse_gate_mixing(self):
        names = ["merge-watch-v4-high", "merge-watch-v4-medium", "merge-watch-v4-miss"]
        known = probes.registered()
        for name in names:
            self.assertIn(name, known)
            self.assertEqual(known[name].sandboxes, ("public",))
        self.assertEqual(live.model_version(names), 4)
        with self.assertRaises(live.RunnerError):
            live.model_version(names, 3)
        with self.assertRaises(live.RunnerError):
            live.chosen_probes(["gate-trigger", names[0]], "public")


class MergeWatchV4Probes(support.TempDirCase):
    def setUp(self):
        support.TempDirCase.setUp(self)
        self.sandbox = MergeWatchV3Sandbox(tempfile.mkdtemp(prefix="check-", dir=self.tmp))
        self.sandbox.version = 4
        self.statuses_by_head = {}
        original_gh, original_read = self.sandbox.gh, self.sandbox.read

        def gh(args, stdin=None):
            if list(args[:3]) == ["api", "--method", "POST"]:
                head = args[3].rsplit("/", 1)[-1]
                result = original_gh(args, stdin)
                self.statuses_by_head[head] = list(self.sandbox.statuses[:1])
                return result
            return original_gh(args, stdin)

        def read(path):
            if "/statuses" in path:
                head = path.split("/commits/", 1)[1].split("/", 1)[0]
                return 0, json.dumps(self.statuses_by_head.get(head, [])), ""
            return original_read(path)

        self.sandbox.gh, self.sandbox.read = gh, read
        self.first_pull = 10

        def opened(context, spec):
            index = list(v4_probes.NAMES).index(spec.name)
            number = self.first_pull + index
            head = str(4 + index) * 40
            context.pulls[number] = {"number": number, "merged": False, "head": {"sha": head}}
            return {"pull": number, "head": head, "url": "https://github.com/%s/pull/%d" % (PUBLIC, number)}
        patcher = mock.patch.object(v4_probes, "_open_pull", opened)
        patcher.start()
        self.addCleanup(patcher.stop)
        for module, names in ((v4_probes, ("CODEX_WAIT_SECONDS", "POLL_SECONDS")),
                              (watch_probes, ("RUN_WAIT_SECONDS", "POLL_SECONDS"))):
            for name in names:
                patcher = mock.patch.object(module, name, -1 if "WAIT" in name else 0)
                patcher.start()
                self.addCleanup(patcher.stop)

    def run_probe(self, name):
        return probes.run(probes.registered()[name], self.sandbox)

    def failed(self, results):
        return [r.assertion for r in results if not r.passed]

    def test_published_merge_and_missing_review_rows_name_the_sandbox(self):
        self.first_pull = 148
        rows = []
        for number, name in ((148, "merge-watch-v4-high"), (150, "merge-watch-v4-miss")):
            self.run_probe(name)
            self.sandbox.answer.add((number, "codex"))
            self.run_probe(name)
            self.sandbox.merge_pull(number)
            outcome = "No miss in this push event."
            if number == 150:
                observed = "Merged head %s, declared high, lacks: reviewer, merge-summary." % self.sandbox.head_of(number)
                outcome = "MISS Miss: process miss, missing-review in #150. " + observed
            self.sandbox.watch_run(V3_SQUASH, 61, outcome)
            rows.extend((name, result) for result in self.run_probe(name))
        comment = live.comment(comment_state(self.sandbox), rows)
        with self.subTest(message="merged PR"):
            self.assertIn("| Pass | PR Habit130/governance-sandbox#148 merged as ", comment)
        quoted = [row for row in comment.splitlines() if "missing-review in #150" in row]
        self.assertEqual(len(quoted), 2)
        for row in quoted:
            with self.subTest(message=row.split("|")[2]):
                self.assertIn(PUBLIC, row)
                self.assertIn("`" + outcome + "`", row)

    def test_comment_names_the_pr_from_first_steps_through_merge(self):
        name = "merge-watch-v4-high"

        def rendered():
            return result_comment(self.sandbox, name, self.run_probe(name))

        first = rendered()
        self.assertIn("printed steps for PR %s#10 at " % PUBLIC, first)
        self.assertIn("PR %s#10 isn't merged yet" % PUBLIC, first)
        self.assertIn("printed request for PR %s#10, then" % PUBLIC, rendered())
        self.sandbox.answer.add((10, "codex"))
        self.assertIn("pinned merge of PR %s#10" % PUBLIC, rendered())
        self.sandbox.merge_pull(10)
        self.sandbox.watch_run(V3_SQUASH, 61, "No miss in this push event.")
        self.assertIn("PR %s#10 merged as " % PUBLIC, rendered())

    def test_each_probe_posts_only_its_required_status_and_accepts_automatic_review(self):
        for spec in v4_probes.SPECS:
            self.run_probe(spec.name)
            pull = 10 + list(v4_probes.NAMES).index(spec.name)
            self.sandbox.answer.add((pull, "codex"))
            results = self.run_probe(spec.name)
            self.assertEqual(self.failed(results), ["habit merged the PR at the ready head"])
            self.assertTrue(os.path.isfile(os.path.join(self.sandbox.directory, v4_probes.target(spec, "merge"))))
            summary = [w[2] for w in self.sandbox.writes if w[0] == "comment" and w[1] == pull][0]
            self.assertEqual(summary.splitlines()[:2], ["## Merge summary: %s at %s" % (spec.tier, self.sandbox.head_of(pull)[:7]),
                                                      "Required reviews: " + spec.summary])
            self.assertNotIn("@codex", summary)
            if spec.tier == "medium":
                self.assertIn("No session independent of the Builder", summary)
        self.assertEqual([w[0] for w in self.sandbox.writes].count("status"), 1)


    def test_a_medium_probe_rejects_any_reviewer_status_even_an_unsuccessful_one(self):
        name = "merge-watch-v4-medium"
        self.run_probe(name)
        self.sandbox.answer.add((11, "codex"))
        self.statuses_by_head[self.sandbox.head_of(11)] = [{"context": "Reviewer", "state": "failure", "creator": {"login": "Habit098"}}]
        self.assertIn("no Reviewer status is on the probe head", self.failed(self.run_probe(name)))

    def test_v5_ladder_writes_and_reads_back_the_full_head_and_high_decision(self):
        self.sandbox.version = 5
        for number, spec in enumerate(v4_probes.SPECS, start=10):
            with self.subTest(probe=spec.name):
                self.run_probe(spec.name)
                self.sandbox.answer.add((number, "codex"))
                results = self.run_probe(spec.name)
                self.assertEqual(self.failed(results), ["habit merged the PR at the ready head"])
                head = self.sandbox.head_of(number)
                body, = (w[2] for w in self.sandbox.writes if w[:2] == ("comment", number))
                header = [f"## Merge summary: {spec.tier} at {head}", "Required reviews: " + spec.summary]
                if spec.tier == "high":
                    header.append("Security review applies: no")
                self.assertEqual(body.split("\n\n", 1)[0].splitlines(), header)
                self.assertTrue(any(r.passed and "; ".join(header) in r.detail for r in results))

    def test_the_merged_probes_require_the_exact_push_result_and_planted_record(self):
        for spec in v4_probes.SPECS:
            self.run_probe(spec.name)
            pull = 10 + list(v4_probes.NAMES).index(spec.name)
            head = self.sandbox.head_of(pull)
            self.sandbox.answer.add((pull, "codex"))
            self.run_probe(spec.name)
            self.sandbox.merge_pull(pull)
            if spec.lacks:
                observed = "Merged head %s, declared high, lacks: reviewer, merge-summary." % head
                self.sandbox.watch_run(V3_SQUASH, 61, "MISS Miss: process miss, missing-review in #%d. %s" % (pull, observed))
                self.assertIn("GitHub holds that record, opened by Merge watch's token with the six field lines",
                              self.failed(self.run_probe(spec.name)))
                record = miss_issue(number=pull, observed=observed)
                record["created_at"] = "2026-11-11T03:01:00Z"
                self.sandbox.issues.append(record)
            else:
                self.sandbox.watch_run(V3_SQUASH, 61, "No miss in this push event.")
            self.assertEqual(self.failed(self.run_probe(spec.name)), [])
            self.sandbox.watch_run(V3_SQUASH, 61, "NOTE transition was used.\nNo miss in this push event.")
            self.assertTrue(self.failed(self.run_probe(spec.name)))

    def test_v6_probe_reports_the_merge_time_description_read_that_failed(self):
        self.sandbox.version = 6
        name = "merge-watch-v4-medium"
        self.run_probe(name)
        self.sandbox.answer.add((11, "codex"))
        self.run_probe(name)
        self.sandbox.merge_pull(11)
        diagnostic = "INCOMPLETE #11 description: cannot establish content at merge"
        self.sandbox.watch_run(V3_SQUASH, 61, diagnostic, conclusion="failure")

        results = self.run_probe(name)
        self.assertTrue(any(not result.passed and diagnostic in result.detail for result in results))
        self.assertEqual(result_comment(self.sandbox, name, results).count(PUBLIC + ": `" + diagnostic + "`"), 2)

    def test_a_manual_request_timeout_is_a_blocker_and_never_writes_a_merge_target(self):
        name = "merge-watch-v4-high"
        self.run_probe(name)
        self.sandbox.habit_comment(10, v4_probes.CODEX_REQUEST)
        results = self.run_probe(name)
        self.assertIn("environment blocker", results[0].detail)
        self.assertFalse(os.path.exists(os.path.join(self.sandbox.directory, "merge_watch_v4_high_merge.txt")))

    def test_habit_alone_requests_and_merges_each_probe(self):
        lines = [line for spec in v4_probes.SPECS for _, _, line in probes.registered()[spec.name].commands(self.sandbox)]
        self.assertEqual(sum("ghm pr comment" in line for line in lines), 3)
        self.assertEqual(sum("ghm pr merge" in line for line in lines), 3)
        self.assertFalse(any("Copilot" in line or "Waiver:" in line for line in lines))
        for line in lines:
            self.assertIn("--repo %s " % PUBLIC, line)


    def test_the_real_version_four_event_handler_judges_the_probe_facts(self):
        import importlib.util
        folder = os.path.join(support.REAL_STORE, "4", "templates", "dot-github", "governance")
        def load(name):
            spec = importlib.util.spec_from_file_location("live_v4_" + name, os.path.join(folder, name + ".py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        with mock.patch.dict(sys.modules, {"gate": load("gate")}):
            script = load("merge_watch")
        record = support.read_text(os.path.join(support.FIXTURES, "merge-watch", "record.yml")).replace("version: 1", "version: 4")
        record += '  review_bots:\n    - "codex"\n    - "copilot"\n'
        for spec in v4_probes.SPECS:
            self.run_probe(spec.name)
            number = 10 + list(v4_probes.NAMES).index(spec.name)
            self.sandbox.answer.add((number, "codex"))
            self.run_probe(spec.name)
            self.sandbox.merge_pull(number)
            pull = dict(self.sandbox.pulls[number], base={"ref": "main"}, body="Risk: %s — probe data" % spec.tier)
            prefix = "repos/%s/" % PUBLIC
            answers = {prefix + "commits/%s/pulls" % V3_SQUASH: [pull],
                       prefix + "contents/.github/governance/record.yml?ref=" + COMMIT: record,
                       prefix + "issues?labels=miss&state=open": []}
            def read(path):
                if path in answers:
                    return answers[path]
                code, out, err = self.sandbox.read(path + ("&" if "?" in path else "?") + "per_page=100")
                if code:
                    raise script.ReadError(err)
                return json.loads(out)
            event = {"ref": "refs/heads/main", "before": COMMIT, "after": V3_SQUASH,
                     "commits": [{"id": V3_SQUASH}], "repository": {"full_name": PUBLIC, "default_branch": "main"}}
            notes = []
            records = script.decide("push", event, "Habit098", read, notes)
            self.assertEqual(notes, [])
            if spec.lacks:
                self.assertEqual(records, [{"title": "Miss: process miss, missing-review in #12", "labels": ["miss"],
                    "body": "Merged PR: #12\nKind: process miss\nCategory: missing-review\n"
                            "Observed: Merged head %s, declared high, lacks: reviewer, merge-summary.\n"
                            "Found by: Merge watch\nBug issue: none\n" % self.sandbox.head_of(number)}])
            else:
                self.assertEqual(records, [])


class MergeWatchV9Registration(unittest.TestCase):
    def test_version_nine_probes_select_version_nine_and_refuse_gate_mixing(self):
        names = list(v9_probes.NAMES)
        known = probes.registered()
        for name in names:
            self.assertIn(name, known)
            self.assertEqual(known[name].sandboxes, ("public",))
        self.assertEqual(live.model_version(names), 9)
        with self.assertRaises(live.RunnerError):
            live.model_version(names, 8)
        with self.assertRaises(live.RunnerError):
            live.chosen_probes(["gate-trigger", names[0]], "public")
        for name in names:
            self.assertIn(name, live.MERGING_PROBES)


class MergeWatchV9Probes(support.TempDirCase):
    VERSION = 9

    def setUp(self):
        support.TempDirCase.setUp(self)
        self.sandbox = MergeWatchV3Sandbox(tempfile.mkdtemp(prefix="check-", dir=self.tmp))
        self.sandbox.version = self.VERSION
        self.statuses_by_head = {}
        original_gh, original_read = self.sandbox.gh, self.sandbox.read

        def gh(args, stdin=None):
            if list(args[:3]) == ["api", "--method", "POST"]:
                head = args[3].rsplit("/", 1)[-1]
                result = original_gh(args, stdin)
                self.statuses_by_head[head] = list(self.sandbox.statuses[:1])
                return result
            return original_gh(args, stdin)

        def read(path):
            if "/statuses" in path:
                head = path.split("/commits/", 1)[1].split("/", 1)[0]
                return 0, json.dumps(self.statuses_by_head.get(head, [])), ""
            return original_read(path)

        self.sandbox.gh, self.sandbox.read = gh, read
        self.first_pull = 20

        def opened(context, spec):
            index = list(v9_probes.NAMES).index(spec.name)
            number = self.first_pull + index
            head = str(5 + index) * 40
            context.pulls[number] = {"number": number, "merged": False, "head": {"sha": head}}
            return {"pull": number, "head": head, "url": "https://github.com/%s/pull/%d" % (PUBLIC, number)}
        patcher = mock.patch.object(v9_probes, "_open_pull", opened)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name, value in (("RUN_WAIT_SECONDS", -1), ("POLL_SECONDS", 0)):
            patcher = mock.patch.object(watch_probes, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_probe(self, name):
        return probes.run(probes.registered()[name], self.sandbox)

    def failed(self, results):
        return [r.assertion for r in results if not r.passed]

    def test_each_probe_posts_only_its_required_status_and_the_botless_summary(self):
        for spec in v9_probes.SPECS:
            results = self.run_probe(spec.name)
            pull = 20 + list(v9_probes.NAMES).index(spec.name)
            self.assertEqual(self.failed(results), ["habit merged the PR at the ready head"], spec.name)
            self.assertTrue(os.path.isfile(os.path.join(self.sandbox.directory, v9_probes.target(spec, "merge"))))
            summary = [w[2] for w in self.sandbox.writes if w[0] == "comment" and w[1] == pull][0]
            head = self.sandbox.head_of(pull)
            header = [f"## Merge summary: {spec.tier} at {head}", "Required reviews: " + spec.summary]
            if spec.tier == "high":
                header.append("Security review applies: no")
            self.assertEqual(summary.split("\n\n", 1)[0].splitlines(), header)
            self.assertNotIn("bot-1", spec.summary)
        self.assertEqual([w[0] for w in self.sandbox.writes].count("status"), 2)

    def test_the_merged_probes_require_the_exact_push_result_and_planted_record(self):
        for spec in v9_probes.SPECS:
            self.run_probe(spec.name)
            pull = 20 + list(v9_probes.NAMES).index(spec.name)
            head = self.sandbox.head_of(pull)
            self.sandbox.merge_pull(pull)
            if spec.lacks:
                observed = "Merged head %s, declared %s, lacks: %s." % (head, spec.tier, spec.lacks)
                self.sandbox.watch_run(V3_SQUASH, 61, "MISS Miss: process miss, missing-review in #%d. %s" % (pull, observed))
                self.assertIn("GitHub holds that record, opened by Merge watch's token with the six field lines",
                              self.failed(self.run_probe(spec.name)))
                record = miss_issue(number=pull, observed=observed)
                record["created_at"] = "2026-11-11T03:01:00Z"
                self.sandbox.issues.append(record)
            else:
                self.sandbox.watch_run(V3_SQUASH, 61, "No miss in this push event.")
            self.assertEqual(self.failed(self.run_probe(spec.name)), [], spec.name)
            self.sandbox.watch_run(V3_SQUASH, 61, "NOTE transition was used.\nNo miss in this push event.")
            self.assertTrue(self.failed(self.run_probe(spec.name)), spec.name)

    def test_habit_alone_merges_each_probe_without_any_bot_request(self):
        lines = [line for spec in v9_probes.SPECS for _, _, line in probes.registered()[spec.name].commands(self.sandbox)]
        self.assertEqual(len(lines), 3)
        self.assertEqual(sum("ghm pr merge" in line for line in lines), 3)
        self.assertFalse(any("ghm pr comment" in line or "Copilot" in line or "Waiver:" in line or "@codex" in line
                             for line in lines))
        for line in lines:
            self.assertIn("--repo %s " % PUBLIC, line)

    def test_the_real_version_9_audit_judges_the_probe_facts(self):
        import test_merge_watch as watch_tests
        from merge_watch_states import ReviewCase
        watch = watch_tests._load_watch(self.VERSION)
        for spec in v9_probes.SPECS:
            with self.subTest(probe=spec.name):
                case = ReviewCase(self.VERSION, spec.tier)
                case.declare(spec.summary.split(", "), decision="no")
                if not spec.reviewer:
                    case.statuses.clear()
                missing = tuple(spec.lacks.split(", ")) if spec.lacks else ()
                case.check(self, watch, missing)


DraftMergeWatchV9Probes = draft_counterparts.draft_class(
    MergeWatchV9Probes, name="DraftMergeWatchV9Probes",
    methods=["test_the_real_version_9_audit_judges_the_probe_facts"])


class MergeWatchCommands(support.TempDirCase):
    """habit's two probe commands, under /bin/bash with `ghm` as the shell function it is."""

    def lines(self):
        directory = tempfile.mkdtemp(prefix="check-", dir=self.tmp)
        return directory, MergeWatchSandbox(directory), dict((label.split(",")[0], line) for _, label, line in
                                                             watch_probes.habits_commands(MergeWatchSandbox(directory)))

    def run_line(self, line):
        log = self.path("ghm.log")
        script = 'ghm() { printf "%%s\\n" "$*" >> %s; }\n%s\n' % (log, line)
        result = subprocess.run(["/bin/bash", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True, stdin=subprocess.DEVNULL)
        calls = []
        if os.path.isfile(log):
            with open(log) as handle:
                calls = handle.read().splitlines()
        return result.stdout, calls

    def test_each_is_one_line_at_the_top_level_so_ghm_stays_a_function(self):
        _, _, lines = self.lines()
        self.assertEqual(sorted(lines), ["Codex review bot request", "Pinned merge"])
        for line in lines.values():
            self.assertNotIn("\n", line)
            self.assertNotIn("/bin/bash", line)
            self.assertNotIn(" gh ", line)

    def test_neither_runs_ghm_before_its_target_exists_and_each_says_why(self):
        _, _, lines = self.lines()
        for line in lines.values():
            output, calls = self.run_line(line)
            self.assertEqual(calls, [])
            self.assertIn("live.py probe", output)

    def test_the_pinned_merge_names_the_ready_head_only_once_a_run_wrote_it(self):
        directory, _, lines = self.lines()
        with open(os.path.join(directory, watch_probes.MERGE_TARGET), "w") as handle:
            handle.write("7 %s\n" % CLEAN_HEAD)
        _, calls = self.run_line(lines["Pinned merge"])
        self.assertEqual(calls, ["pr merge 7 --repo %s --admin --squash --match-head-commit %s" % (PUBLIC, CLEAN_HEAD)])

    def test_the_codex_request_is_habits_on_the_probe_pr(self):
        directory, _, lines = self.lines()
        with open(os.path.join(directory, watch_probes.CODEX_TARGET), "w") as handle:
            handle.write("7 %s\n" % CLEAN_HEAD)
        _, calls = self.run_line(lines["Codex review bot request"])
        self.assertEqual(calls, ["pr comment 7 --repo %s --body %s" % (PUBLIC, watch_probes.CODEX_REQUEST)])

    def test_the_merge_label_says_not_to_merge_before_ready(self):
        labels = [label for _, label, _ in watch_probes.habits_commands(MergeWatchSandbox(self.tmp))]
        self.assertIn("reports ready", labels[1])


class Comment(unittest.TestCase):
    def test_post_preserves_links_code_and_table_cells_around_unexpected_references(self):
        state = {"commit": COMMIT, "sandbox": PRIVATE, "visibility": "private", "pr": 99,
                 "sandbox_pr": 4, "sandbox_head": RENDER_HEAD}
        mixed = (r"PR owner/repo#7, https://example.org/path/GH-22#23, `#8`, ``a ` GH-9``, "
                 r"a \| b, #10 and GH-11")
        expected = mixed.replace("#10 and GH-11", "<code>#10</code> and <code>GH-11</code>")
        result = probes.Result(mixed, False, mixed)
        with mock.patch.object(live, "load_prepared", return_value=(state, ".")), \
                mock.patch.object(live, "checked_context"), \
                mock.patch.object(probes, "run", return_value=[result]), \
                mock.patch.object(live, "pr_head", return_value={"headRefOid": COMMIT}), \
                mock.patch.object(live, "run") as post, mock.patch("sys.stdout"):
            self.assertEqual(live.main(["probe", "--state", "prepared.json", "--probe", "owner-state", "--post"]), 1)
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], ["gh", "pr", "comment", "99", "--repo", live.THIS_REPOSITORY, "--body-file", "-"])
        self.assertIn("| owner-state | %s | Fail | %s |" % (expected, expected), post.call_args.kwargs["stdin"])

    def test_unmatched_backticks_and_adjacent_markdown_cannot_swallow_a_reference(self):
        state = {"commit": COMMIT, "sandbox": PUBLIC, "visibility": "public", "sandbox_pr": 4, "sandbox_head": RENDER_HEAD}
        escaped = live.comment(state, [("probe", probes.Result("check", True, r"Escape \#23 and \GH-11"))])
        self.assertIn("&#92;<code>#23</code> and &#92;<code>GH-11</code>", escaped)
        for prefix in (r"[log](https://example.org/a\)#42)", r"\``#1`", "www.example.org/#42",
                       "[log](/log#42)", "[log](#42)", "[log](</log#42>)",
                       "[log](<https://example.org/a b#42>)", "[log]( /log#42)", r"[log](relative\|part#23)"):
            with self.subTest(prefix=prefix):
                text = live.comment(state, [("probe", probes.Result("check", True, prefix + " #2"))])
                self.assertIn(prefix + " <code>#2</code>", text)
        for invalid in ("www.#42", "https://#42", "status ](#42", "status ](#42)", "[status](#42 invalid", r"\[status](#42)",
                        '[log]( ./a(#42 "title")'):
            with self.subTest(invalid=invalid):
                text = live.comment(state, [("probe", probes.Result("check", True, invalid + " and #2"))])
                self.assertIn(invalid.replace("#42", "<code>#42</code>") + " and <code>#2</code>", text)
        text = live.comment(state, [("probe", probes.Result("check", True, r"https://example.org/a\)#42 and #2"))])
        self.assertIn(r"https://example.org/a\)<code>#42</code> and <code>#2</code>", text)
        for url in ("https://example.org/log#1", "https://example.org/a_(b_(c))#23"):
            with self.subTest(url=url):
                message = f"<{url}> [log]({url})#2 and a literal ` before GH-3"
                text = live.comment(state, [("probe", probes.Result("check", True, message))])
                self.assertIn(f"<{url}> [log]({url})<code>#2</code> and a literal ` before <code>GH-3</code>", text)

    def test_it_names_the_commit_the_sandbox_pr_and_counts_the_assertions(self):
        state = {"commit": COMMIT, "sandbox": PUBLIC, "visibility": "public", "sandbox_pr": 4, "sandbox_head": "d" * 40}
        text = live.comment(state, [("owner-state", probes.Result("a | b", True, "x")),
                                    ("owner-rerun", probes.Result("c", False, "y\nz"))])
        self.assertIn("## Live check at %s" % COMMIT, text)
        self.assertIn("- **Commit**: `%s`, this PR's head when the check ran." % COMMIT, text)
        self.assertIn("%s#4 at `%s`" % (PUBLIC, "d" * 40), text)
        self.assertIn("- **Result**: 1 of 2 assertions failed.", text)
        self.assertIn("| owner-rerun | c | Fail | y z |", text)
        self.assertIn("| owner-state | a \\| b | Pass | x |", text)


class ProbeProvenance(support.TempDirCase):
    def test_a_checkout_other_than_the_prepared_commit_stops_before_any_probe_or_post(self):
        state = self.path("prepared.json")
        with open(state, "w") as handle:
            json.dump({"pr": 1, "commit": COMMIT, "sandbox": PUBLIC, "visibility": "public", "branch": "live/x",
                       "sandbox_pr": 4, "sandbox_head": "d" * 40, "probes": ["owner-state"]}, handle)
        with mock.patch.object(live, "gh_json", side_effect=AssertionError("GitHub was read")), \
                mock.patch("sys.stdout", new_callable=lambda: open(os.devnull, "w")):
            code = live.main(["probe", "--state", state, "--probe", "owner-state", "--post"])
        self.assertEqual(code, 2)


class HabitsCommands(support.TempDirCase):
    def run_line(self, line, recording):
        home = ms.make_home(self.path("home"))
        scratch = self.path("scratch")
        env = ms.machine_env(home, scratch, gh_recording=recording)
        result = subprocess.run(["/bin/bash", "-c", line], env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, universal_newlines=True, stdin=subprocess.DEVNULL)
        return result, environment.read_log(scratch), scratch

    def test_the_sandbox_command_creates_a_missing_sandbox_reports_an_existing_one_and_invites_the_agent(self):
        description = "Sandbox for agent-repo-governance live checks; not a governed repository."
        recording = self.path("gh.json")
        with open(recording, "w") as handle:
            json.dump({"tool": "gh", "calls": [
                ow.call(["repo", "view", PUBLIC, "--json", "nameWithOwner"], "", 1,
                        "GraphQL: Could not resolve to a Repository with the name 'Habit130/governance-sandbox'.\n"),
                ow.call(["repo", "create", PUBLIC, "--public", "--description", description],
                        "https://github.com/%s\n" % PUBLIC),
                ow.ok(["repo", "view", PRIVATE, "--json", "nameWithOwner"], {"nameWithOwner": PRIVATE}),
                ow.ok(["api", "--method", "PUT", "repos/%s/collaborators/Habit098" % PUBLIC], {"id": 1}),
                ow.call(["api", "--method", "PUT", "repos/%s/collaborators/Habit098" % PRIVATE], ""),
            ]}, handle)
        result, log, scratch = self.run_line(live.sandbox_command(), recording)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "已创建：%s（public）" % PUBLIC,
            "已邀请：Habit098 以 write 权限加入 %s（已是协作者时无需再接受）" % PUBLIC,
            "已存在：%s，未重新创建" % PRIVATE,
            "已邀请：Habit098 以 write 权限加入 %s（已是协作者时无需再接受）" % PRIVATE,
        ])
        self.assertEqual([entry["recorded"] for entry in log], [True] * 5)
        self.assertFalse(any(entry["args"][:2] == ["repo", "delete"] for entry in log))
        self.assertFalse(ms.ghm_called(scratch))
        self.assertIn('export GH_CONFIG_DIR="$HOME/.config/gh-maintainer"', live.sandbox_command())

    def test_the_private_secret_command_parses_under_bash_and_names_the_private_sandbox(self):
        (_, _, line), = owner_probes.secret_commands(probes.Context(PRIVATE, "private", "main", {}, COMMIT, 1, "/x"))
        self.assertTrue(line.startswith("/bin/bash -c '") and line.endswith("'"))
        self.assertEqual(subprocess.run(["/bin/bash", "-n", "-c", line[len("/bin/bash -c '"):-1]]).returncode, 0)
        self.assertIn("r=%s;" % PRIVATE, line)
        self.assertIn('export GH_CONFIG_DIR="$HOME/.config/gh-maintainer"', line)

    def test_the_gate_attempts_command_parses_under_bash_and_names_the_sandbox_and_the_targets(self):
        for repository, visibility in ((PUBLIC, "public"), (PRIVATE, "private")):
            context = probes.Context(repository, visibility, "main", {}, COMMIT, 7, "/check dir")
            (name, _, line), = probes.registered()["gate-rulesets"].commands(context)
            self.assertEqual(name, "gate_attempts")
            self.assertEqual(subprocess.run(["/bin/bash", "-n", "-c", line]).returncode, 0)
            self.assertEqual(shlex.split(line), ["/usr/bin/python3", os.path.join(LIVE, "gate_attempts.py"),
                                               "--state", "/check dir/prepared.json"])
            self.assertNotIn("ghm", line)
        for name in ("gate-trigger", "gate-reruns", "gate-source"):
            self.assertEqual(probes.registered()[name].commands(context), [])

    def test_the_gate_attempts_command_without_a_prepared_check_fails_its_setup_and_attempts_nothing(self):
        context = probes.Context(PUBLIC, "public", "main", {}, COMMIT, 7, self.path("check"))
        (_, _, line), = probes.registered()["gate-rulesets"].commands(context)
        recording = self.path("empty.json")
        with open(recording, "w") as handle:
            json.dump({"tool": "gh", "calls": []}, handle)
        result, log, scratch = self.run_line(line, recording)
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        self.assertIn("setup-failed: ", result.stdout)
        self.assertIn("prepared.json", result.stdout)
        self.assertIn("门禁探针的准备失败，未进行任何推送或合并尝试", result.stdout)
        self.assertEqual(log, [])
        self.assertFalse(ms.ghm_called(scratch))

    def test_the_rerun_probe_hands_habit_the_one_owner_script_command_and_the_runner_the_first(self):
        from govlib import owner

        context = probes.Context(PUBLIC, "public", "main", {}, COMMIT, 1, "/x")
        (name, _, line), = probes.registered()["owner-rerun"].commands(context)
        self.assertEqual((name, line), ("owner_rerun", owner.command(PUBLIC)))
        self.assertEqual(probes.registered()["owner-report"].commands(context), [])
        self.assertEqual(live.OWNER_REPORT, "owner_report")


class EndToEndHelpers(support.TempDirCase):
    """A version's cut: the sandbox reset and the session-only plugin that loads the head's generator."""

    def setUp(self):
        super(EndToEndHelpers, self).setUp()
        patcher = mock.patch.dict(os.environ, support.isolated_env(), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def seed_tree(self):
        """The seed's tree as git would store it, built here from the stored seed by hand."""
        from govlib import storedform

        tree = self.path("expected-seed")
        os.makedirs(tree)
        storedform.materialize(os.path.join(live.SEED, "repo"), tree)
        support.init_repo(tree)
        support.git(tree, "add", "-A")
        return support.git(tree, "write-tree").strip()

    def test_the_reset_stages_exactly_the_seed_whatever_the_sandbox_held(self):
        clone = support.init_repo(self.path("sandbox"))
        support.commit_tree(clone, {
            "AGENTS.md": "governance\n",
            ".github/governance/record.yml": "version: 1\n",
            ".github/workflows/ci.yml": "an older ci\n",
            "live-checks/abc.md": "a live check's record\n",
            "scripts/release.sh": "an older release script\n",
            "src/auth.py": "old\n",
        }, "governed sandbox")
        staged = live.reset_to_seed(clone)
        self.assertEqual(staged, self.seed_tree())
        self.assertEqual(live.seed_tree(self.path("work")), staged)
        for gone in ("AGENTS.md", ".github/governance/record.yml", "live-checks/abc.md"):
            self.assertFalse(os.path.exists(os.path.join(clone, *gone.split("/"))), gone)
        self.assertEqual(support.file_mode(os.path.join(clone, "scripts", "release.sh")), "100755")

    def test_the_plugin_holds_the_committed_generator_only_and_names_the_namespaced_command(self):
        repo = support.init_repo(self.path("repo"))
        support.commit_tree(repo, {
            "generator/govern-repository/SKILL.md": "---\nname: govern-repository\n---\n",
            "generator/govern-repository/scripts/run.sh": {"content": "#!/bin/bash\n", "mode": "100755"},
            "generator/govern-repository/store/1/change-note.md": "urgency: urgent\n",
            "README.md": "not the generator\n",
        }, "head")
        from govlib import store

        committed = store.directory_hash(os.path.join(repo, "generator", "govern-repository"))
        support.write_tree(repo, {"generator/govern-repository/stray.txt": "uncommitted\n"})
        plugin = self.path("e2e", "plugin")
        skill = live.build_plugin(repo, "HEAD", plugin)
        self.assertEqual(skill, os.path.join(plugin, "skills", "govern-repository"))
        self.assertEqual(store.directory_hash(skill), committed)
        self.assertFalse(os.path.exists(os.path.join(skill, "stray.txt")))
        with open(os.path.join(plugin, ".claude-plugin", "plugin.json")) as handle:
            self.assertEqual(json.load(handle)["name"], "cut")
        self.assertEqual(live.SKILL_COMMAND, "/cut:govern-repository")

    def test_habits_start_command_runs_claude_in_the_checkout_with_the_plugin_and_no_scenario_settings(self):
        checkout = self.path("it's a checkout")
        plugin = self.path("the \"plugin\" dir")
        os.makedirs(checkout)
        bin_dir = self.path("bin")
        support.write_tree(bin_dir, {"claude": {"mode": "100755", "content": (
            "#!/bin/bash\n"
            "printf 'cwd=%s\\n' \"$PWD\"\n"
            "for a in \"$@\"; do printf 'arg=%s\\n' \"$a\"; done\n"
            "env | grep '^GOVERN_SCENARIO_' || echo 'no scenario settings'\n")}})
        env = dict(os.environ, PATH=bin_dir + os.pathsep + os.environ["PATH"], GOVERN_SCENARIO_STORE="/x",
                   GOVERN_SCENARIO_HOME="/y", GOVERN_SCENARIO_REPOSITORY="o/n")
        line = live.start_command(checkout, plugin)
        result = subprocess.run(["/bin/bash", "-c", line], cwd=self.tmp, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "cwd=%s" % checkout, "arg=--plugin-dir", "arg=%s" % plugin, "no scenario settings"])

    def test_the_start_command_unsets_every_scenario_setting_the_generator_reads(self):
        import re

        read = set()
        for base, _, names in os.walk(support.SCRIPTS):
            for name in names:
                if name.endswith(".py"):
                    with open(os.path.join(base, name)) as handle:
                        read |= set(re.findall(r"GOVERN_SCENARIO_[A-Z_]+", handle.read()))
        self.assertEqual(read, {"GOVERN_SCENARIO_STORE", "GOVERN_SCENARIO_HOME", "GOVERN_SCENARIO_REPOSITORY"})
        self.assertEqual(set(live.SCENARIO_SETTINGS), read)

    def test_an_instruction_file_in_any_directory_above_is_found(self):
        clean = self.path("a", "b")
        os.makedirs(clean)
        # A name only this test writes, so instruction files above the system temporary directory don't count.
        with mock.patch.object(live, "INSTRUCTION_FILES", ("SUITE-ONLY.md",)):
            self.assertEqual(live.instruction_files_above(clean), [])
            support.write_tree(self.path("a"), {"SUITE-ONLY.md": "x\n"})
            self.assertEqual(live.instruction_files_above(clean), [self.path("a", "SUITE-ONLY.md")])

    def test_documented_instruction_locations_are_found_at_each_ancestor_level(self):
        # Independent literal expectations from the harness docs, not the production list.
        names = ("AGENTS.md", "CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md", ".claude/AGENTS.md")
        for ancestor in ("/launch/parent/check", "/launch/parent", "/launch", "/"):
            for name in names:
                with self.subTest(ancestor=ancestor, name=name):
                    target = os.path.join(ancestor, name)
                    with mock.patch.object(os.path, "isfile", side_effect=lambda p: p == target):
                        self.assertEqual(live.instruction_files_above("/launch/parent/check"), [target])

    def test_ancestor_claude_rules_are_detected_recursively(self):
        clean = self.path("parent", "check")
        os.makedirs(clean)
        support.write_tree(self.path("parent"), {".claude/rules/nested/check.md": "an ancestor rule\n"})
        target = self.path("parent", ".claude", "rules", "nested", "check.md")
        isfile = os.path.isfile
        with mock.patch.object(os.path, "isfile", side_effect=lambda p: p.startswith(self.tmp + os.sep) and isfile(p)):
            self.assertEqual(live.instruction_files_above(clean), [target])


class EndToEndCommands(support.TempDirCase):
    """`live.py reset` and `live.py end-to-end` whole: a local bare sandbox and the stand-in GitHub, outside any harness."""

    PR = 7

    def setUp(self):
        super(EndToEndCommands, self).setUp()
        import generator_support as gs

        self.gs = gs
        self.instruction_files = live.INSTRUCTION_FILES
        self.remote = self.path("remotes", PUBLIC + ".git")
        # A name only these tests write, so instruction files above the system temporary directory don't count.
        for name, value in (("SANDBOX_URL", self.path("remotes", "%s.git")), ("REPO", self.path("head")),
                            ("INSTRUCTION_FILES", ("SUITE-ONLY.md",))):
            patcher = mock.patch.object(live, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.seed = live.seed_tree(tempfile.mkdtemp(dir=self.tmp))  # before the temporary directory moves below
        patcher = mock.patch.object(tempfile, "tempdir", self.path("temp"))
        os.makedirs(self.path("temp"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def sandbox(self, files):
        """The bare sandbox, its main holding files; returns main's commit."""
        work = support.init_repo(self.path("sandbox-work"))
        head = support.commit_tree(work, files, "sandbox")
        if not os.path.isdir(self.remote):
            support.git(self.tmp, "clone", "-q", "--bare", work, self.remote)
        else:
            support.git(work, "push", "-q", self.remote, "HEAD:refs/heads/main")
        return head

    def seed_files(self):
        from govlib import storedform

        files = {}
        for rel, full in storedform.stored_files(os.path.join(live.SEED, "repo")):
            with open(full, encoding="utf-8") as handle:
                files[storedform.decode(rel)] = {"content": handle.read(), "mode": storedform.mode_of(full)}
        return files

    def github(self, rulesets, head=None, extra=(), open_pulls=(), default_branch="main"):
        """The stand-in GitHub on os.environ: the sandbox's reads, this repository's PR, and extra calls."""
        recording = self.path("gh.json")
        listed = [{"id": self.gs.RULESET_IDS[name], "name": name, "enforcement": state} for name, state in rulesets]
        served = {"tool": "gh", "calls": [
            ow.ok(["api", "repos/%s/pulls?state=open&per_page=100" % PUBLIC], list(open_pulls)),
            ow.ok(["api", "repos/%s" % PUBLIC], {"default_branch": default_branch}),
            ow.ok(["api", "repos/%s/rulesets" % PUBLIC], listed),
        ] + list(extra)}
        if head:
            served["calls"].insert(0, ow.ok(["pr", "view", str(self.PR), "--repo", live.THIS_REPOSITORY, "--json",
                                             "headRefOid,state"], {"headRefOid": head, "state": "OPEN"}))
        with open(recording, "w") as handle:
            json.dump(served, handle)
        scratch = tempfile.mkdtemp(prefix="standin-", dir=self.tmp)
        # No harness's variables: Execution may prepare the run from any harness or a plain terminal.
        base = dict((k, v) for k, v in support.isolated_env().items() if not k.startswith(self.gs.HARNESS_PREFIXES))
        patcher = mock.patch.dict(os.environ, environment.environment(scratch, gh_recording=recording, base=base), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        return scratch

    def main(self, args):
        import contextlib
        import io

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = live.main(args)
        return code, out.getvalue()

    def head_repository(self, draft=None, released=None):
        """This repository's stand-in: the generator committed, then an ignored .DS_Store beside it; returns the commit.

        With draft set, recreate the store from before that version's release. With released set, that version
        carries a change note, as in a cutting PR ready for its end-to-end run."""
        head = support.init_repo(self.path("head"))
        skill = os.path.join(head, live.SKILL_PATH)
        shutil.copytree(os.path.join(support.REPO, live.SKILL_PATH), skill,
                        ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
        if draft is not None:
            store_root = os.path.join(skill, "store")
            for version in os.listdir(store_root):
                if int(version) > draft:
                    shutil.rmtree(os.path.join(store_root, version))
            os.remove(os.path.join(store_root, str(draft), "change-note.md"))
        if released is not None:
            support.write_tree(head, {"generator/govern-repository/store/%d/change-note.md" % released:
                                      "urgency: when convenient\nmust-act: no\n\nVersion %d's cut.\n" % released})
        support.write_tree(head, {".gitignore": ".DS_Store\n"})
        support.git(head, "add", "-A")
        support.git(head, "commit", "-q", "-m", "head")
        from govlib import store

        self.committed_identity = store.directory_hash(os.path.join(head, live.SKILL_PATH))
        support.write_tree(head, {live.SKILL_PATH + "/.DS_Store": "Finder's\n"})
        self.assertEqual(support.git(head, "status", "--porcelain"), "")
        return support.git(head, "rev-parse", "HEAD").strip()

    def test_reset_pushes_a_branch_holding_the_seed_opens_the_pr_and_prints_habits_two_steps(self):
        main = self.sandbox({"AGENTS.md": "governed\n", ".github/governance/record.yml": "version: 1\n",
                             "live-checks/x.md": "a record\n", "src/auth.py": "old\n"})
        url = "https://github.com/%s/pull/31\n" % PUBLIC
        scratch = self.github([("Gate", "active"), ("Merge", "active"), ("History", "active")],
                              extra=[{"accepts": ["pr", "create"], "stdout": url}])
        code, out = self.main(["reset", "--sandbox", "public"])
        self.assertEqual(code, 0, out)
        branches = support.git(self.remote, "for-each-ref", "--format=%(refname:short) %(objectname) %(tree)", "refs/heads").split("\n")
        reset = [line.split() for line in branches if line.startswith("reset/seed-")]
        self.assertEqual(len(reset), 1, branches)
        name, head, tree = reset[0]
        self.assertEqual(tree, self.seed)
        self.assertEqual(support.git(self.remote, "rev-parse", "main").strip(), main)
        created = [e for e in environment.read_log(scratch) if e["args"][:2] == ["pr", "create"]]
        self.assertEqual(len(created), 1)
        self.assertIn("--head", created[0]["args"])
        self.assertEqual(created[0]["args"][created[0]["args"].index("--head") + 1], name)
        self.assertIn("\nRisk: high — ", created[0]["body"])
        self.assertIn("so that version 9's end-to-end run starts an Initialize", created[0]["body"])
        self.assertIn("Version 9's cut requires no review bot", out)
        self.assertIn("supported bots are optional extras", out)
        self.assertNotIn("one review bot slot", out)
        self.assertNotIn("whose review bots are", out)
        self.assertNotIn("Bugbot", out + created[0]["body"])
        self.assertIn("ghm pr merge 31 --repo %s --admin --squash --match-head-commit %s" % (PUBLIC, head), out)
        self.assertIn("https://github.com/%s/settings/rules/%d" % (PUBLIC, self.gs.RULESET_IDS["Gate"]), out)
        self.assertLess(out.index("ghm pr merge"), out.index("settings/rules"))
        self.assertEqual(os.listdir(self.path("temp")), [])

    def test_reset_of_a_sandbox_already_at_the_seed_opens_nothing_and_names_a_gate_still_active(self):
        self.sandbox(self.seed_files())
        for gate, step in (("disabled", False), ("active", True)):
            with self.subTest(gate=gate):
                scratch = self.github([("Gate", gate), ("Merge", "active"), ("History", "active")])
                code, out = self.main(["reset", "--sandbox", "public"])
                self.assertEqual(code, 0, out)
                self.assertIn("nothing to reset", out)
                self.assertEqual("settings/rules/%d" % self.gs.RULESET_IDS["Gate"] in out, step, out)
                self.assertEqual([e["args"] for e in environment.read_log(scratch)], [
                    ["api", "repos/%s/pulls?state=open&per_page=100" % PUBLIC],
                    ["api", "repos/%s" % PUBLIC],
                    ["api", "repos/%s/rulesets" % PUBLIC],
                ])
                self.assertEqual(support.git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads").split(), ["main"])

    def test_reset_whose_rulesets_read_fails_pushes_and_opens_nothing(self):
        self.sandbox({"AGENTS.md": "governed\n"})
        scratch = self.github([("Gate", "active"), ("Merge", "active"), ("History", "active")],
                              extra=[{"accepts": ["pr", "create"], "stdout": "https://github.com/%s/pull/31\n" % PUBLIC}])
        with open(os.environ["STANDIN_GH_RECORDING"]) as handle:
            served = json.load(handle)
        rulesets_call = ["api", "repos/%s/rulesets" % PUBLIC]
        index = next(i for i, call in enumerate(served["calls"]) if call["args"] == rulesets_call)
        served["calls"][index] = ow.http_error(rulesets_call, 403, "Must have admin rights")
        with open(os.environ["STANDIN_GH_RECORDING"], "w") as handle:
            json.dump(served, handle)
        code, out = self.main(["reset", "--sandbox", "public"])
        self.assertEqual(code, 2, out)
        self.assertEqual([e["args"] for e in environment.read_log(scratch)], [
            ["api", "repos/%s/pulls?state=open&per_page=100" % PUBLIC],
            ["api", "repos/%s" % PUBLIC],
            rulesets_call,
        ])
        self.assertEqual(support.git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads").split(), ["main"])
        self.assertEqual(os.listdir(self.path("temp")), [])

    def test_reset_refuses_before_any_write_when_a_sandbox_pr_is_open(self):
        self.sandbox({"AGENTS.md": "governed\n"})
        url = "https://github.com/%s/pull/31" % PUBLIC
        scratch = self.github([("Gate", "active"), ("Merge", "active"), ("History", "active")],
                              open_pulls=[{"number": 31, "html_url": url, "state": "open",
                                           "head": {"ref": "reset/seed-20261211090558"}}],
                              extra=[{"accepts": ["pr", "create"], "stdout": url + "\n"}])
        code, out = self.main(["reset", "--sandbox", "public"])
        self.assertEqual(code, 2, out)
        self.assertIn(url, out)
        self.assertIn("#31", out)
        self.assertEqual([e["args"] for e in environment.read_log(scratch)],
                         [["api", "repos/%s/pulls?state=open&per_page=100" % PUBLIC]])
        self.assertEqual(support.git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads").split(), ["main"])
        self.assertEqual(os.listdir(self.path("temp")), [])

    def test_reset_ignores_open_probe_and_adoption_prs_and_proceeds(self):
        self.sandbox({"AGENTS.md": "governed\n", ".github/governance/record.yml": "version: 1\n"})
        url = "https://github.com/%s/pull/31" % PUBLIC
        scratch = self.github([("Gate", "active"), ("Merge", "active"), ("History", "active")],
                              open_pulls=[
                                  {"number": 41, "html_url": "https://github.com/%s/pull/41" % PUBLIC,
                                   "title": "Live check: gate probe",
                                   "head": {"ref": "live/gate-3-20261211000000-trigger"}},
                                  {"number": 42, "html_url": "https://github.com/%s/pull/42" % PUBLIC,
                                   "title": "Adopt governance", "head": {"ref": "adopt/v9"}},
                              ],
                              extra=[{"accepts": ["pr", "create"], "stdout": url + "\n"}])
        code, out = self.main(["reset", "--sandbox", "public"])
        self.assertEqual(code, 0, out)
        branches = support.git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads").split("\n")
        self.assertEqual(len([b for b in branches if b.startswith("reset/seed-")]), 1, branches)
        created = [e for e in environment.read_log(scratch) if e["args"][:2] == ["pr", "create"]]
        self.assertEqual(len(created), 1)
        self.assertEqual(os.listdir(self.path("temp")), [])

    def test_reset_refuses_a_default_branch_other_than_the_seeds_before_any_write(self):
        self.sandbox({"AGENTS.md": "governed\n"})
        url = "https://github.com/%s/pull/31" % PUBLIC
        scratch = self.github([("Gate", "active"), ("Merge", "active"), ("History", "active")],
                              default_branch="trunk",
                              extra=[{"accepts": ["pr", "create"], "stdout": url + "\n"}])
        code, out = self.main(["reset", "--sandbox", "public"])
        self.assertEqual(code, 2, out)
        self.assertIn("trunk", out)
        self.assertIn("main", out)
        self.assertEqual([e["args"] for e in environment.read_log(scratch)], [
            ["api", "repos/%s/pulls?state=open&per_page=100" % PUBLIC],
            ["api", "repos/%s" % PUBLIC],
        ])
        self.assertEqual(support.git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads").split(), ["main"])
        self.assertEqual(os.listdir(self.path("temp")), [])

    def test_the_new_commands_take_only_the_public_sandbox(self):
        for command in (["reset"], ["end-to-end", "--pr", "1"]):
            with self.assertRaises(SystemExit):
                with mock.patch("sys.stderr"):
                    live.main(command + ["--sandbox", "private"])

    def test_end_to_end_builds_the_head_beside_a_fresh_clone_and_prints_habits_line_from_any_harness(self):
        commit = self.head_repository()
        sandbox_head = self.sandbox(self.seed_files())
        scratch = self.github([("Gate", "disabled"), ("Merge", "active"), ("History", "active")], head=commit)
        code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
        self.assertEqual(code, 0, out)
        (directory,) = os.listdir(self.path("temp"))
        with open(self.path("temp", directory, "end-to-end.json")) as handle:
            state = json.load(handle)
        self.assertEqual(state["commit"], commit)
        self.assertEqual(state["sandbox_head"], sandbox_head)
        # The committed generator's identity, though this checkout holds an ignored file beside it.
        self.assertEqual(state["identity"], self.committed_identity)
        self.assertFalse(os.path.exists(os.path.join(state["plugin"], "skills", "govern-repository", ".DS_Store")))
        self.assertEqual([e["args"][:2] for e in environment.read_log(scratch)],
                         [["pr", "view"], ["api", "repos/%s/rulesets" % PUBLIC]])
        self.assertEqual(state["rulesets"], {"Gate": "disabled", "Merge": "active", "History": "active"})
        self.assertEqual(support.git(state["checkout"], "remote", "get-url", "origin").strip(), self.remote)
        self.assertIn(live.start_command(state["checkout"], state["plugin"]), out)
        self.assertIn("Type /cut:govern-repository, never the bare /govern-repository", out)
        self.assertEqual((state["version"], state["review_bots"]), (9, ["codex", "copilot"]))
        self.assertIn("the run is version 9's Initialize", out)
        self.assertIn("no review bot is required on the head", out)
        self.assertIn("from version 9 they are optional extras", out)
        self.assertIn("request one only if you enabled it during Initialize and the Builder asks for it", out)
        self.assertNotIn("one completed review bot slot on the head", out)
        self.assertNotIn("request the first bot in the order you confirmed", out)
        self.assertIn("a Reviewer whose model vendor differs from every Builder session that pushed to the PR", out)
        self.assertNotIn("a Codex review bot request", out)
        self.assertNotIn("a Copilot request", out)
        self.assertNotIn("Bugbot", out)
        self.assertIn("If the original Initialize Builder is waiting, no reply is needed", out)
        self.assertIn("unsupported or interrupted, or the GitHub evidence was inconclusive", out)
        self.assertIn('say “继续” (continue) in that original Builder chat', out)
        self.assertNotIn("saying merged", out)
        self.assertIn("After product smoke passes", out)
        self.assertIn("Open that Reviewer outside the Antigravity app: the sandbox adopts no version until this "
                      "Initialize merges.", out)
        self.assertIn("This Initialize takes no merge-handoff recheck: the gate check applies from the next PR, so the "
                      "summary writer hands over the pinned merge once the remaining merge requirements pass.", out)
        self.assertLess(out.index("Open that Reviewer"), out.index("This Initialize takes no merge-handoff recheck"))
        self.assertLess(out.index("This Initialize takes no merge-handoff recheck"), out.index("read the high-risk report"))

    def test_end_to_end_prints_no_v6_handoff_lines_for_v5(self):
        commit = self.head_repository(draft=6)
        self.sandbox(self.seed_files())
        self.github([("Gate", "disabled"), ("Merge", "active"), ("History", "active")], head=commit)
        code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
        self.assertEqual(code, 0, out)
        self.assertIn("the run is version 5's Initialize", out)
        self.assertIn("If the original Initialize Builder is waiting, no reply is needed", out)
        self.assertNotIn("Antigravity", out)
        self.assertNotIn("recheck", out)

    def test_end_to_end_keeps_the_merged_reply_for_v4(self):
        commit = self.head_repository(draft=5)
        self.sandbox(self.seed_files())
        self.github([("Gate", "disabled"), ("Merge", "active"), ("History", "active")], head=commit)
        code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
        self.assertEqual(code, 0, out)
        self.assertIn("the run is version 4's Initialize", out)
        self.assertIn("one completed review bot slot", out)
        self.assertIn("saying merged", out)
        self.assertNotIn("no reply is needed", out)

    def test_end_to_end_prints_both_review_bot_slots_for_v3(self):
        commit = self.head_repository(draft=4)
        self.sandbox(self.seed_files())
        self.github([("Gate", "disabled"), ("Merge", "active"), ("History", "active")], head=commit)
        code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
        self.assertEqual(code, 0, out)
        self.assertIn("the run is version 3's Initialize", out)
        self.assertIn("\n   - a Codex review bot request it hands you;\n   - a Copilot request you make in the browser at "
                      "the Lite effort;\n", out)
        self.assertIn("a Reviewer in another vendor's harness started with exactly the start instruction the run prints, "
                      "nothing added", out)
        self.assertIn("saying merged", out)
        self.assertNotIn("no reply is needed", out)
        self.assertNotIn("Bugbot", out)

    def test_end_to_end_refuses_a_head_whose_highest_released_version_names_no_review_bots(self):
        commit = self.head_repository(draft=3)
        self.sandbox(self.seed_files())
        self.github([("Gate", "disabled"), ("Merge", "active"), ("History", "active")], head=commit)
        code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
        self.assertEqual(code, 2, out)
        self.assertIn("version 2, the highest released at %s, names no review bots" % commit[:12], out)
        self.assertEqual(os.listdir(self.path("temp")), [])

    def test_the_cut_reads_the_highest_released_version_and_its_review_bots(self):
        store = self.path("store")
        shutil.copytree(support.REAL_STORE, store)
        self.assertEqual(live.cut_of(store), (9, ["codex", "copilot"]))
        self.assertEqual(live.review_bot_names(["copilot"]), "Copilot code review")
        os.remove(os.path.join(store, "3", "change-note.md"))
        for version in os.listdir(store):
            if int(version) > 3:
                shutil.rmtree(os.path.join(store, version))
        with self.assertRaises(live.RunnerError):
            live.cut_of(store)

    def test_the_cut_at_version_nine_names_supported_bots_but_needs_none(self):
        store = self.path("store-v9")
        shutil.copytree(support.REAL_STORE, store)
        support.write_tree(store, {"9/change-note.md": "urgency: when convenient\nmust-act: no\n\nVersion 9's cut.\n"})
        self.assertEqual(live.cut_of(store), (9, ["codex", "copilot"]))
        manifest_path = os.path.join(store, "9", "manifest.json")
        with open(manifest_path) as handle:
            manifest = json.load(handle)
        del manifest["review_bots"]
        with open(manifest_path, "w") as handle:
            json.dump(manifest, handle, indent=2)
        self.assertEqual(live.cut_of(store), (9, []))

    def test_reset_at_version_nine_describes_no_required_bot(self):
        self.sandbox({"AGENTS.md": "governed\n", ".github/governance/record.yml": "version: 1\n"})
        store = self.path("store-v9-reset")
        shutil.copytree(support.REAL_STORE, store)
        support.write_tree(store, {"9/change-note.md": "urgency: when convenient\nmust-act: no\n\nVersion 9's cut.\n"})
        url = "https://github.com/%s/pull/31\n" % PUBLIC
        scratch = self.github([("Gate", "active"), ("Merge", "active"), ("History", "active")],
                              extra=[{"accepts": ["pr", "create"], "stdout": url}])
        with mock.patch.object(live, "STORE", store):
            code, out = self.main(["reset", "--sandbox", "public"])
        self.assertEqual(code, 0, out)
        self.assertIn("Version 9's cut requires no review bot", out)
        self.assertIn("supported bots are optional extras", out)
        self.assertNotIn("one review bot slot", out)
        created = [e for e in environment.read_log(scratch) if e["args"][:2] == ["pr", "create"]]
        self.assertIn("so that version 9's end-to-end run starts an Initialize", created[0]["body"])

    def test_end_to_end_at_version_nine_requires_no_bot_and_keeps_the_cross_vendor_reviewer(self):
        commit = self.head_repository(released=9)
        self.sandbox(self.seed_files())
        self.github([("Gate", "disabled"), ("Merge", "active"), ("History", "active")], head=commit)
        code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
        self.assertEqual(code, 0, out)
        (directory,) = os.listdir(self.path("temp"))
        with open(self.path("temp", directory, "end-to-end.json")) as handle:
            state = json.load(handle)
        self.assertEqual((state["version"], state["review_bots"]), (9, ["codex", "copilot"]))
        self.assertIn("the run is version 9's Initialize", out)
        self.assertIn("no review bot is required on the head", out)
        self.assertIn("from version 9 they are optional extras", out)
        self.assertIn("request one only if you enabled it during Initialize and the Builder asks for it", out)
        self.assertNotIn("one completed review bot slot on the head", out)
        self.assertNotIn("request the first bot in the order you confirmed", out)
        self.assertIn("a Reviewer whose model vendor differs from every Builder session that pushed to the PR", out)
        self.assertIn("Open that Reviewer outside the Antigravity app", out)
        self.assertIn("This Initialize takes no merge-handoff recheck", out)
        self.assertIn("If the original Initialize Builder is waiting, no reply is needed", out)

    def test_end_to_end_refuses_and_leaves_nothing_behind(self):
        commit = self.head_repository()
        governed = {"AGENTS.md": "governed\n"}
        cases = [
            ("a stale head", self.seed_files(), [("Gate", "disabled"), ("Merge", "active"), ("History", "active")],
             "0" * 40, "push first"),
            ("no reset", governed, [("Gate", "disabled"), ("Merge", "active"), ("History", "active")], commit,
             "not the seed's"),
            ("Gate active", self.seed_files(), [("Gate", "active"), ("Merge", "active"), ("History", "active")], commit,
             "Gate is active, not disabled"),
            ("Merge disabled too", self.seed_files(), [("Gate", "disabled"), ("Merge", "disabled"), ("History", "active")],
             commit, "Merge is disabled, not active"),
        ]
        for label, files, rulesets, head, why in cases:
            with self.subTest(label):
                self.sandbox(files)
                self.github(rulesets, head=head)
                code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
                self.assertEqual(code, 2, out)
                self.assertIn(why, out)
                self.assertEqual(os.listdir(self.path("temp")), [])

    def test_end_to_end_refuses_a_temporary_directory_below_an_instruction_file(self):
        commit = self.head_repository()
        self.sandbox(self.seed_files())
        self.github([("Gate", "disabled"), ("Merge", "active"), ("History", "active")], head=commit)
        support.write_tree(self.path("temp"), {"SUITE-ONLY.md": "a parent's rules\n"})
        code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
        self.assertEqual(code, 2, out)
        self.assertIn(self.path("temp", "SUITE-ONLY.md"), out)
        self.assertEqual(os.listdir(self.path("temp")), ["SUITE-ONLY.md"])

    def test_end_to_end_refuses_an_ancestor_with_only_dot_claude_instructions_without_side_effects(self):
        commit = self.head_repository()
        for index, name in enumerate((".claude/CLAUDE.md", ".claude/AGENTS.md", ".claude/rules/nested/check.md")):
            with self.subTest(name=name):
                scratch = self.github([], head=commit)
                parent = self.path("temp", "parent [%d]" % index)
                support.write_tree(parent, {name: "a parent's rules\n"})
                # Keep production locations, but hide unrelated files outside this synthetic tree.
                isfile = os.path.isfile
                with mock.patch.object(live, "INSTRUCTION_FILES", self.instruction_files), \
                        mock.patch.object(tempfile, "tempdir", parent), \
                        mock.patch.object(os.path, "isfile", side_effect=lambda p: p.startswith(self.tmp + os.sep) and isfile(p)):
                    code, out = self.main(["end-to-end", "--pr", str(self.PR), "--sandbox", "public"])
                self.assertEqual(code, 2, out)
                self.assertIn(os.path.join(parent, name), out)
                self.assertEqual(os.listdir(parent), [".claude"])
                self.assertEqual([e["args"][:2] for e in environment.read_log(scratch)], [["pr", "view"]])


SKILL = "generator/govern-repository/"
CUT_STORE = SKILL + "store/2/"
DRAFT_STORE = SKILL + "store/3/"
REUSE_BASE = {
    SKILL + "SKILL.md": "skill text\n",
    SKILL + "conditional.md": "conditional guide\n",
    SKILL + "scripts/govern.py": {"content": "generator script\n", "mode": "100755"},
    SKILL + "store/1/manifest.json": "{\"version\": 1}\n",
    SKILL + "store/1/change-note.md": "an older release\n",
    CUT_STORE + "manifest.json": "{\"version\": 2}\n",
    CUT_STORE + "change-note.md": "the cut's change note\n",
    CUT_STORE + "templates/docs/agents/review.md": "review template\n",
    CUT_STORE + "templates/dot-github/governance/gate.py": "gate template\n",
    DRAFT_STORE + "manifest.json": "{\"version\": 3}\n",
    DRAFT_STORE + "templates/docs/agents/review.md": "review template\n",
    "README.md": "readme\n",
    "docs/build/releasing.md": "releasing guide\n",
    "tests/unit_durations.json": "{}\n",
    "tests/target_state.py": "target state\n",
    "tests/live/live.py": "runner\n",
    "tests/live/probes/gate.py": "gate probe\n",
    "tests/suites/test_store.py": "a suite\n",
    "tests/fixtures/repositories/sandbox/repo/README.md": "seed\n",
    "machine/scripts/machinelib/__init__.py": "machinelib\n",
}


class ReuseVerdict(support.TempDirCase):
    """`live.py reuse`: whether a cutting PR's later head may cite an earlier commit's end-to-end run and live checks."""

    def setUp(self):
        super(ReuseVerdict, self).setUp()
        patcher = mock.patch.dict(os.environ, support.isolated_env(), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.repo = support.init_repo(self.path("repo"))
        patcher = mock.patch.object(live, "REPO", self.repo)
        patcher.start()
        self.addCleanup(patcher.stop)

    def main(self, args):
        import contextlib
        import io

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = live.main(args)
        return code, out.getvalue()

    def commits(self, changes=None, removed=(), base=None):
        """(tested, head): base committed, then base with changes written and removed paths gone."""
        base = dict(REUSE_BASE if base is None else base)
        tested = support.commit_tree(self.repo, base, "tested")
        head_files = dict(base)
        for path in removed:
            del head_files[path]
        head_files.update(changes or {})
        head = support.commit_tree(self.repo, head_files, "head")
        return tested, head

    def verdict(self, tested, head, *extra):
        before = (support.git(self.repo, "status", "--porcelain"), support.git(self.repo, "for-each-ref"),
                  sorted(os.listdir(self.tmp)))
        tested_args = [tested] if tested.startswith("--tested=") else ["--tested", tested]
        code, out = self.main(["reuse"] + tested_args + ["--head", head] + list(extra))
        # Read-only: no ref, file or index changes in the repository, and nothing left beside it.
        self.assertEqual((support.git(self.repo, "status", "--porcelain"), support.git(self.repo, "for-each-ref"),
                          sorted(os.listdir(self.tmp))), before)
        return code, json.loads(out)

    def assert_verdict(self, changes=None, removed=(), end_to_end=True, live_checks=True):
        tested, head = self.commits(changes, removed)
        code, verdict = self.verdict(tested, head)
        self.assertIsNone(verdict["error"], verdict)
        self.assertEqual((verdict["tested"], verdict["head"], verdict["version"]), (tested, head, 2))
        self.assertEqual(verdict["end_to_end"]["reusable"], end_to_end, verdict)
        self.assertEqual(verdict["live_checks"]["reusable"], live_checks, verdict)
        self.assertEqual(code, 0 if end_to_end and live_checks else 1)
        return verdict

    def test_non_affecting_changes_keep_both_results(self):
        cases = {
            "change note": {CUT_STORE + "change-note.md": "the cut's change note, reworded\n"},
            "test timing": {"tests/unit_durations.json": "{\"test_store.Store\": 1.0}\n"},
            "docs": {"docs/build/releasing.md": "reordered\n", "README.md": "readme, edited\n", "GLOSSARY.md": "new\n"},
            "next draft": {DRAFT_STORE + "templates/docs/agents/review.md": "the draft moves on\n"},
            "a suite": {"tests/suites/test_store.py": "a suite, extended\n"},
        }
        for name, changes in cases.items():
            with self.subTest(case=name):
                verdict = self.assert_verdict(changes)
                self.assertEqual(sorted(entry["path"] for entry in verdict["changed"]), sorted(changes))
                self.assertEqual((verdict["end_to_end"]["affecting"], verdict["live_checks"]["affecting"]), ([], []))

    def test_the_same_commit_is_reusable(self):
        tested, _ = self.commits()
        code, verdict = self.verdict(tested, tested)
        self.assertEqual((code, verdict["changed"], verdict["end_to_end"]["reusable"],
                          verdict["live_checks"]["reusable"]), (0, [], True, True))

    def test_generator_and_cut_version_changes_need_both_reruns(self):
        cases = (
            SKILL + "SKILL.md",
            SKILL + "conditional.md",
            SKILL + "scripts/govern.py",
            CUT_STORE + "manifest.json",
            CUT_STORE + "templates/docs/agents/review.md",
            CUT_STORE + "templates/dot-github/governance/gate.py",
            "tests/fixtures/repositories/sandbox/repo/README.md",
            "machine/scripts/machinelib/__init__.py",
        )
        for path in cases:
            with self.subTest(path=path):
                verdict = self.assert_verdict({path: "changed\n"}, end_to_end=False, live_checks=False)
                self.assertEqual(verdict["end_to_end"]["affecting"], [path])
                self.assertEqual(verdict["live_checks"]["affecting"], [path])

    def test_runner_probe_and_target_state_changes_need_only_the_live_checks_rerun(self):
        for path in ("tests/live/live.py", "tests/live/probes/gate.py", "tests/target_state.py"):
            with self.subTest(path=path):
                verdict = self.assert_verdict({path: "changed\n"}, end_to_end=True, live_checks=False)
                self.assertEqual((verdict["end_to_end"]["affecting"], verdict["live_checks"]["affecting"]), ([], [path]))

    def test_an_added_or_removed_file_outside_the_allowed_scope_affects(self):
        self.assert_verdict({SKILL + "scripts/govlib/new.py": "new\n"}, end_to_end=False, live_checks=False)
        self.assert_verdict(removed=(CUT_STORE + "templates/docs/agents/review.md",), end_to_end=False, live_checks=False)
        self.assert_verdict({".github/workflows/ci.yml": "ci\n"}, end_to_end=False, live_checks=False)

    def test_a_rename_out_of_an_affecting_path_names_both_sides(self):
        verdict = self.assert_verdict({"docs/govern.py": "generator script\n"}, removed=(SKILL + "scripts/govern.py",),
                                      end_to_end=False, live_checks=False)
        self.assertEqual(verdict["end_to_end"]["affecting"], [SKILL + "scripts/govern.py"])
        self.assertEqual(sorted(entry["path"] for entry in verdict["changed"]), ["docs/govern.py", SKILL + "scripts/govern.py"])

    def test_a_mode_only_change_on_an_affecting_path_affects(self):
        verdict = self.assert_verdict({SKILL + "scripts/govern.py": {"content": "generator script\n", "mode": "100644"}},
                                      end_to_end=False, live_checks=False)
        self.assertEqual(verdict["changed"], [{"status": "M", "path": SKILL + "scripts/govern.py",
                                               "modes": ["100755", "100644"]}])

    def test_a_chosen_version_must_be_the_cut_at_both_commits(self):
        tested, head = self.commits({"README.md": "edited\n"})
        code, verdict = self.verdict(tested, head, "--version", "2")
        self.assertEqual((code, verdict["version"], verdict["error"]), (0, 2, None))
        code, verdict = self.verdict(tested, head, "--version", "3")
        self.assertEqual(code, 2)
        self.assertIn("version 3", verdict["error"])

    def assert_refused(self, tested, head, reason, *extra):
        code, verdict = self.verdict(tested, head, *extra)
        self.assertEqual(code, 2, verdict)
        self.assertIn(reason, verdict["error"])
        self.assertIsNone(verdict["version"])
        self.assertEqual(verdict["changed"], [])
        end_to_end = {"reusable": False, "affecting": []}
        if "--ordinary" in extra:
            end_to_end["judged"] = False
        self.assertEqual(verdict["end_to_end"], end_to_end)
        self.assertEqual(verdict["live_checks"], {"reusable": False, "affecting": []})

    def test_unknown_or_unreadable_commits_fail_closed(self):
        tested, head = self.commits({"README.md": "edited\n"})
        tree = support.git(self.repo, "rev-parse", "HEAD^{tree}").strip()
        self.assert_refused("0" * 40, head, "isn't a commit in this repository")
        self.assert_refused(tested, "no-such-ref", "isn't a commit in this repository")
        self.assert_refused(tree, head, "isn't a commit in this repository")
        code, verdict = self.verdict("--tested=-q", head)  # an option for git, never passed as one
        self.assertEqual((code, verdict["tested"], verdict["end_to_end"]["reusable"]), (2, "-q", False))

    def test_a_tested_commit_that_isnt_an_ancestor_of_the_head_fails_closed(self):
        tested, head = self.commits({"README.md": "edited\n"})
        self.assert_refused(head, tested, "isn't an earlier commit of")

    def test_a_cut_version_that_differs_between_the_commits_fails_closed(self):
        tested, head = self.commits({DRAFT_STORE + "change-note.md": "the draft released too\n"})
        self.assert_refused(tested, head, "cuts version 2")

    def test_no_released_version_fails_closed(self):
        base = dict((path, value) for path, value in REUSE_BASE.items() if not path.endswith("change-note.md"))
        tested, head = self.commits({"README.md": "edited\n"}, base=base)
        self.assert_refused(tested, head, "no released version")

    def test_a_version_nine_cut_reuses_by_the_same_verdict(self):
        base = dict(REUSE_BASE)
        base[SKILL + "store/9/manifest.json"] = "{\"version\": 9}\n"
        base[SKILL + "store/9/change-note.md"] = "version 9's cut\n"
        tested, head = self.commits({"README.md": "edited\n"}, base=base)
        code, verdict = self.verdict(tested, head, "--version", "9")
        self.assertEqual((code, verdict["version"], verdict["end_to_end"]["reusable"],
                          verdict["live_checks"]["reusable"], verdict["error"]), (0, 9, True, True, None), verdict)
        tested, head = self.commits({SKILL + "SKILL.md": "changed\n"}, base=base)
        code, verdict = self.verdict(tested, head)
        self.assertEqual((code, verdict["version"], verdict["end_to_end"]["reusable"],
                          verdict["live_checks"]["reusable"]), (1, 9, False, False), verdict)

    def assert_ordinary(self, changes=None, removed=(), reusable=True, affecting=()):
        tested, head = self.commits(changes, removed)
        code, verdict = self.verdict(tested, head, "--ordinary")
        self.assertIsNone(verdict["error"], verdict)
        self.assertEqual((verdict["tested"], verdict["head"], verdict["version"]), (tested, head, None))
        self.assertEqual(verdict["end_to_end"], {"reusable": False, "affecting": [], "judged": False})
        self.assertEqual(verdict["live_checks"]["reusable"], reusable, verdict)
        self.assertEqual(sorted(verdict["live_checks"]["affecting"]), sorted(affecting))
        self.assertEqual(code, 0 if reusable else 1)
        return verdict

    def test_an_ordinary_prs_allowlisted_changes_keep_its_live_check(self):
        cases = {
            "docs": {"docs/build/releasing.md": "reordered\n"},
            "top-level markdown": {"README.md": "readme, edited\n", "GLOSSARY.md": "new\n"},
            "a suite": {"tests/suites/test_store.py": "a suite, extended\n"},
            "test timing": {"tests/unit_durations.json": "{\"test_store.Store\": 1.0}\n"},
            "a change note": {CUT_STORE + "change-note.md": "the cut's change note, reworded\n"},
            "a draft change note": {DRAFT_STORE + "change-note.md": "the draft's change note\n"},
        }
        for name, changes in cases.items():
            with self.subTest(case=name):
                verdict = self.assert_ordinary(changes)
                self.assertEqual(sorted(entry["path"] for entry in verdict["changed"]), sorted(changes))
                self.assertEqual(verdict["live_checks"]["affecting"], [])

    def test_an_ordinary_same_commit_is_reusable(self):
        tested, _ = self.commits()
        code, verdict = self.verdict(tested, tested, "--ordinary")
        self.assertEqual((code, verdict["changed"], verdict["version"], verdict["live_checks"]["reusable"],
                          verdict["error"]), (0, [], None, True, None), verdict)

    def test_an_ordinary_prs_affecting_changes_fail_closed_naming_every_path(self):
        cases = (
            SKILL + "SKILL.md",
            SKILL + "scripts/govern.py",
            CUT_STORE + "manifest.json",
            CUT_STORE + "templates/docs/agents/review.md",
            DRAFT_STORE + "templates/docs/agents/review.md",
            "tests/live/live.py",
            "tests/live/probes/gate.py",
            "tests/target_state.py",
            "tests/fixtures/repositories/sandbox/repo/README.md",
            "machine/scripts/machinelib/__init__.py",
            ".github/workflows/ci.yml",
        )
        for path in cases:
            with self.subTest(path=path):
                verdict = self.assert_ordinary({path: "changed\n"}, reusable=False, affecting=[path])
                self.assertEqual(verdict["live_checks"]["affecting"], [path])
        combined = {path: "changed\n" for path in cases[:3]}
        self.assert_ordinary(combined, reusable=False, affecting=list(combined))

    def test_an_ordinary_prs_unjudgeable_commits_fail_closed(self):
        tested, head = self.commits({"README.md": "edited\n"})
        self.assert_refused(head, tested, "isn't an earlier commit of", "--ordinary")
        self.assert_refused("0" * 40, head, "isn't a commit in this repository", "--ordinary")
        self.assert_refused(tested, head, "--ordinary", "--version", "2", "--ordinary")

    def test_an_ordinary_verdict_runs_from_the_command_line(self):
        code, out, err = support.run_cli(os.path.join(LIVE, "live.py"),
                                         ["reuse", "--tested", "HEAD", "--head", "HEAD", "--ordinary"],
                                         cwd=support.REPO)
        verdict = json.loads(out)
        head = support.git(support.REPO, "rev-parse", "HEAD").strip()
        self.assertEqual((code, verdict["tested"], verdict["head"], verdict["version"],
                          verdict["live_checks"]["reusable"], verdict["error"]),
                         (0, head, head, None, True, None), err)

    def test_this_repository_compares_its_own_head_from_the_command_line(self):
        code, out, err = support.run_cli(os.path.join(LIVE, "live.py"), ["reuse", "--tested", "HEAD", "--head", "HEAD"],
                                         cwd=support.REPO)
        verdict = json.loads(out)
        head = support.git(support.REPO, "rev-parse", "HEAD").strip()
        self.assertEqual((code, verdict["tested"], verdict["head"], verdict["version"], verdict["error"]),
                         (0, head, head, live.cut_of(support.REAL_STORE)[0], None), err)


class RunnerGuides(unittest.TestCase):
    """Every `live.py` command a build guide quotes names a subcommand the runner has, with that subcommand's flags."""

    GUIDES = ("docs/build/releasing.md", "docs/build/live-checks.md", "docs/agents/build.md")

    def test_quoted_commands_use_the_runners_subcommands_and_flags(self):
        import argparse
        import re

        commands, = (action for action in live.build_parser()._actions
                     if isinstance(action, argparse._SubParsersAction))
        seen = set()
        for guide in self.GUIDES:
            text = support.read_text(os.path.join(support.REPO, guide))
            for quoted in re.findall(r"`(?:python3 )?(?:tests/live/)?live\.py ([^`]+)`", text):
                argv = quoted.split()
                with self.subTest(guide=guide, command=quoted):
                    if argv[0].startswith("-"):
                        self.assertEqual(argv, ["--help"])
                        continue
                    self.assertIn(argv[0], commands.choices)
                    options = commands.choices[argv[0]]._option_string_actions
                    for index, arg in enumerate(argv[1:], 1):
                        if arg.startswith("--"):
                            self.assertIn(arg, options)
                            action = options[arg]
                            value = argv[index + 1] if index + 1 < len(argv) else None
                            if action.choices and value and not value.startswith("<"):
                                self.assertIn(value, action.choices)
                    seen.add((guide, argv[0]))
        for subcommand in ("reset", "end-to-end", "reuse"):
            self.assertIn(("docs/build/releasing.md", subcommand), seen)

    def test_live_checks_guide_matches_the_botless_version_nine_prepare(self):
        guide = " ".join(support.read_text(os.path.join(support.REPO, "docs", "build", "live-checks.md")).split())
        for statement in ("Prepare renders version 9 with an empty enabled bot list, and no bot runs",
                          "Version 9 checks connect no bot: its supported bots are optional extras and its "
                          "probes render with zero enabled bots."):
            with self.subTest(statement=statement):
                self.assertIn(statement, guide)

    def test_the_cut_clears_review_before_the_sandbox_and_reuses_by_the_verdict(self):
        cut = support.read_text(os.path.join(support.REPO, "docs", "build", "releasing.md"))
        cut = " ".join(cut.split("\n## Cut a version\n", 1)[1].split("\n## ", 1)[0].split())
        for statement in ("Review in this repository clears first",
                          "every review this repository's adopted policy requires on that head is complete "
                          "— the adopted version 9 policy requires no review bot — and the Reviewer has no "
                          "open Important finding. Only then run the reset, "
                          "this run and the version's live checks",
                          "Below version 9 they refuse a version whose manifest names no supported review bots. "
                          "From version 9 the supported bots are optional extras in the sandbox Initialize: "
                          "an empty enabled list is valid, neither sandbox step requires or requests a bot, "
                          "and the reset names no bot slot. From version 4 to 8, the reset describes one "
                          "review bot slot",
                          "From version 9, supported bots are optional extras with an empty list proposed by "
                          "default, so habit confirms none or any subset in preference order; no bot request "
                          "follows unless habit enabled one and the Builder asks.",
                          "From version 9 no bot is required on the Initialize PR's head",
                          "From version 9, record the cross-vendor Reviewer's Comment review and successful "
                          "status and, only if an optional bot ran on the head, its completed review; no bot "
                          "slot, fallback or waiver is recorded for it.",
                          "Where the field for that result, `end_to_end` or `live_checks`, says `\"reusable\": true`",
                          "Otherwise, or on an `error`, rerun it, the end-to-end run after a fresh reset."):
            with self.subTest(statement=statement):
                self.assertIn(statement, cut)
        self.assertLess(cut.index("Review in this repository clears first"), cut.index("1. **The reset.**"))

    def test_the_guides_document_ordinary_reuse_and_the_sandbox_precheck(self):
        guide = " ".join(support.read_text(os.path.join(support.REPO, "docs", "build", "live-checks.md")).split())
        for statement in ("## Ordinary-PR live-check reuse and the shared-sandbox pre-check",
                          "a closed allowlist of non-affecting paths",
                          "`live_checks.reusable` false and names every affecting path",
                          "a non-ancestor or invalid commit fails closed",
                          "query the sandbox's open PRs read-only",
                          "An active unmerged live-check or reset PR",
                          "uses no lock file, state database or GitHub write"):
            with self.subTest(statement=statement):
                self.assertIn(statement, guide)
        agents = " ".join(support.read_text(os.path.join(support.REPO, "AGENTS.md")).split())
        for statement in ("ordinary (non-cut) PR",
                          "`live_checks.reusable: true`",
                          "The same holds under ordinary reuse for a commit its `--ordinary` verdict keeps",
                          "`prepare` and `reset` refuse before any sandbox write"):
            with self.subTest(statement=statement):
                self.assertIn(statement, agents)


class CancelledRunProbe(ProbeCase):
    def test_cancelled_probe_is_public_and_prepares_v3_without_changing_other_probes(self):
        probe = probes.registered()["merge-watch-cancelled"]
        self.assertEqual(probe.sandboxes, ("public",))
        self.assertEqual(live.model_version(["merge-watch-cancelled", "merge-watch-miss"]), 3)
        self.assertEqual(live.model_version(["merge-watch-miss"]), 2)

    def recorded(self):
        with open(os.path.join(support.FIXTURES, "live-runner", "cancelled-run.json")) as handle:
            fixture = json.load(handle)
        context = self.context()
        context.remember("cancelled_run_setup", fixture["setup"])
        context.api = lambda path: fixture["answers"][path]
        calls = []
        def gh(args, stdin=None):
            calls.append(args)
            return (0, fixture["log"], "") if args[0] == "api" else (0, "", "")
        context.gh = gh
        return fixture, context, calls

    def test_failed_readback_identifies_the_miss_record(self):
        _, context, _ = self.recorded()
        recorded_api = context.api
        recorded_gh = context.gh
        path = "repos/%s/issues/9" % PUBLIC
        context.api = lambda route: probes.Context.api(context, route) if route == path else recorded_api(route)
        context.gh = lambda args, stdin=None: (1, "", "missing GH-9") if args == ["api", path] else recorded_gh(args, stdin)
        name = "merge-watch-cancelled"
        text = result_comment(context, name, self.results(name, context))
        self.assertIn("reading miss record %s#9 failed" % PUBLIC, text)
        self.assertIn(PUBLIC + ": `missing GH-9`", text)

    def test_failed_github_close_identifies_the_miss_record(self):
        _, context, _ = self.recorded()
        original = context.gh

        def reject_close(args, stdin=None):
            if args[:2] == ["issue", "close"]:
                return 1, "", "record #9 is locked"
            return original(args, stdin=stdin)

        context.gh = reject_close
        name = "merge-watch-cancelled"
        text = result_comment(context, name, self.results(name, context))
        self.assertIn("`gh issue close` on miss record %s#9 failed" % PUBLIC, text)
        self.assertIn(PUBLIC + ": `record #9 is locked`", text)

    def test_recorded_timeout_is_observed_then_its_record_is_closed(self):
        fixture, context, calls = self.recorded()
        results = self.results("merge-watch-cancelled", context)
        self.assertEqual(self.failed(results), [])
        self.assertEqual(len(results), 6)
        self.assertEqual([args[:3] for args in calls if args[0] == "issue"], [["issue", "close", "9"]])
        close, = (args for args in calls if args[:2] == ["issue", "close"])
        comment = close[close.index("--comment") + 1]
        self.assertIn("merge-watch-cancelled", comment)
        self.assertNotRegex(comment, r"\d")
        # A rerun reads the already closed record without another close.
        fixture["answers"]["repos/" + PUBLIC + "/issues?labels=miss&state=all&per_page=100&page=1"][0]["state"] = "closed"
        calls.clear()
        self.assertEqual(self.failed(self.results("merge-watch-cancelled", context)), [])
        self.assertFalse(any(args[0] == "issue" for args in calls))

    def test_incomplete_or_wrong_evidence_never_closes_a_record(self):
        prefix = "repos/" + PUBLIC
        for defect in ("success", "in_progress", "manual_cancel", "wrong_event", "wrong_branch", "wrong_sha",
                       "wrong_author", "wrong_body", "old_record", "wrong_label", "no_log", "wrong_watch_event",
                       "unsafe_workflow", "changed_marker", "no_record", "duplicate_record", "close_failed"):
            with self.subTest(defect=defect):
                fixture, context, calls = self.recorded()
                answers = fixture["answers"]
                runs = answers[prefix + "/actions/runs?head_sha=" + "b" * 40 + "&per_page=100&page=1"]["workflow_runs"]
                records = answers[prefix + "/issues?labels=miss&state=all&per_page=100&page=1"]
                if defect == "success": runs[0]["conclusion"] = "success"
                elif defect == "in_progress": runs[0]["status"] = "in_progress"
                elif defect == "manual_cancel": answers[prefix + "/check-runs/200/annotations?per_page=100&page=1"] = []
                elif defect == "wrong_event": runs[0]["event"] = "pull_request"
                elif defect == "wrong_branch": runs[0]["head_branch"] = "feature"
                elif defect == "wrong_sha": runs[0]["head_sha"] = "a" * 40
                elif defect == "wrong_author": records[0]["user"]["login"] = "Habit098"
                elif defect == "wrong_body": records[0]["body"] = records[0]["body"].replace("concluded cancelled", "failed")
                elif defect == "old_record": records[0]["created_at"] = "2020-01-01T00:00:00Z"
                elif defect == "wrong_label": records[0]["labels"].append({"name": "other"})
                elif defect == "no_log": fixture["log"] = "No miss in this workflow_run event."
                elif defect == "wrong_watch_event": runs[1]["event"] = "push"
                elif defect == "unsafe_workflow": answers[prefix + "/contents/" + fixture["setup"]["workflow"] + "?ref=main"]["content"] = ""
                elif defect == "changed_marker": answers[prefix + "/contents/" + fixture["setup"]["marker"] + "?ref=main"]["content"] = ""
                elif defect == "no_record": records.clear()
                elif defect == "duplicate_record": records.append(dict(records[0]))
                elif defect == "close_failed": answers[prefix + "/issues/9"]["state"] = "open"
                self.assertTrue(self.failed(self.results("merge-watch-cancelled", context)))
                if defect != "close_failed":
                    self.assertFalse(any(args[0] == "issue" for args in calls), calls)

    def test_prepare_stops_on_existing_red_record_in_later_page(self):
        from probes import cancelled_run
        context = self.context()
        seen = []
        def api(path):
            seen.append(path)
            if path.endswith("page=1"):
                return [{"body": "Category: missing-review"}] * 100
            return [{"body": "Category: red-default-branch"}]
        context.api = api
        with self.assertRaises(probes.ProbeError):
            cancelled_run.preflight(context)
        self.assertEqual(len(seen), 2)

    def test_staged_workflow_times_out_only_for_the_render_marker(self):
        from probes import cancelled_run
        root = self.path("sandbox")
        os.makedirs(os.path.join(root, ".github", "workflows"))
        setup = cancelled_run.stage(root, "live-checks/unique.md", "main")
        text = support.read_text(os.path.join(root, setup["workflow"]))
        self.assertIn('paths: ["live-checks/unique.md"]', text)
        self.assertIn('branches: ["main"]', text)
        self.assertIn("timeout-minutes: 1", text)
        self.assertIn("run: sleep 120", text)
        self.assertNotIn("pull_request", text)


if __name__ == "__main__":
    unittest.main()


class MergeWatchV10Registration(unittest.TestCase):
    def test_version_ten_probes_select_version_ten_and_refuse_gate_mixing(self):
        names = list(v10_probes.NAMES)
        known = probes.registered()
        for name in names:
            self.assertIn(name, known)
            self.assertEqual(known[name].sandboxes, ("public",))
        self.assertEqual(live.model_version(names), 10)
        with self.assertRaises(live.RunnerError):
            live.model_version(names, 9)
        with self.assertRaises(live.RunnerError):
            live.chosen_probes(["gate-trigger", names[0]], "public")
        for name in names:
            self.assertIn(name, live.MERGING_PROBES)
        self.assertEqual(live.confirmed_values(10, live.seed_fixture())["review_bots"], [])


class MergeWatchV10Probes(support.TempDirCase):
    def setUp(self):
        support.TempDirCase.setUp(self)
        self.sandbox = MergeWatchV3Sandbox(tempfile.mkdtemp(prefix="check-", dir=self.tmp))
        self.sandbox.version = 10
        self.statuses_by_head = {}
        original_gh, original_read = self.sandbox.gh, self.sandbox.read
        sandbox = self.sandbox

        def gh(args, stdin=None):
            args = list(args)
            if args[:3] == ["api", "--method", "POST"] and "/reviews" in args[3]:
                payload = json.loads(stdin)
                pull = int(args[3].split("/pulls/")[1].split("/")[0])
                sandbox.reviews.setdefault(pull, []).append(
                    {"id": 9900000001, "user": {"login": "Habit098"}, "state": "COMMENTED",
                     "commit_id": payload["commit_id"], "body": payload["body"]})
                sandbox.writes.append(("review", pull, payload))
                return 0, "{}", ""
            if args[:3] == ["api", "--method", "POST"]:
                head = args[3].rsplit("/", 1)[-1]
                result = original_gh(args, stdin)
                self.statuses_by_head[head] = list(sandbox.statuses[:1])
                return result
            return original_gh(args, stdin)

        def read(path):
            if "/statuses" in path:
                head = path.split("/commits/", 1)[1].split("/", 1)[0]
                return 0, json.dumps(self.statuses_by_head.get(head, [])), ""
            return original_read(path)

        self.sandbox.gh, self.sandbox.read = gh, read
        self.first_pull = 30

        def opened(context, spec):
            index = list(v10_probes.NAMES).index(spec.name)
            number = self.first_pull + index
            head = str(7 + index) * 40
            context.pulls[number] = {"number": number, "merged": False, "head": {"sha": head}}
            return {"pull": number, "head": head, "url": "https://github.com/%s/pull/%d" % (PUBLIC, number)}
        patcher = mock.patch.object(v10_probes, "_open_pull", opened)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name, value in (("RUN_WAIT_SECONDS", -1), ("POLL_SECONDS", 0)):
            patcher = mock.patch.object(watch_probes, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_probe(self, name):
        return probes.run(probes.registered()[name], self.sandbox)

    def failed(self, results):
        return [r.assertion for r in results if not r.passed]

    def test_each_probe_posts_status_json_review_and_summary_and_writes_merge_target(self):
        for spec in v10_probes.SPECS:
            results = self.run_probe(spec.name)
            pull = 30 + list(v10_probes.NAMES).index(spec.name)
            self.assertEqual(self.failed(results), ["habit merged the PR at the ready head"], spec.name)
            self.assertTrue(os.path.isfile(os.path.join(self.sandbox.directory, v10_probes.target(spec, "merge"))))
            summary = [w[2] for w in self.sandbox.writes if w[0] == "comment" and w[1] == pull][0]
            head = self.sandbox.head_of(pull)
            header = [f"## Merge summary: {spec.tier} at {head}", "Required reviews: " + spec.summary]
            if spec.tier == "high":
                header.append("Security review applies: no")
            self.assertEqual(summary.split("\n\n", 1)[0].splitlines(), header)
            review_writes = [w[2] for w in self.sandbox.writes if w[0] == "review" and w[1] == pull]
            self.assertEqual(len(review_writes), 1, spec.name)
            self.assertEqual(review_writes[0]["commit_id"], head)
            self.assertEqual(review_writes[0]["event"], "COMMENT")
            self.assertEqual(review_writes[0]["body"], spec.review_body)
        self.assertEqual([w[0] for w in self.sandbox.writes].count("status"), 3)
        # A rerun adds nothing: setup is remembered once.
        before = list(self.sandbox.writes)
        for spec in v10_probes.SPECS:
            self.run_probe(spec.name)
        self.assertEqual(self.sandbox.writes, before)

    def test_the_merged_probes_require_the_exact_push_result_and_planted_record(self):
        for spec in v10_probes.SPECS:
            self.run_probe(spec.name)
            pull = 30 + list(v10_probes.NAMES).index(spec.name)
            head = self.sandbox.head_of(pull)
            self.sandbox.merge_pull(pull)
            if spec.lacks:
                observed = "Merged head %s, declared %s, lacks: %s." % (head, spec.tier, spec.lacks)
                self.sandbox.watch_run(V3_SQUASH, 61, "MISS Miss: process miss, missing-review in #%d. %s" % (pull, observed))
                self.assertIn("GitHub holds that record, opened by Merge watch's token with the six field lines",
                              self.failed(self.run_probe(spec.name)))
                record = miss_issue(number=pull, observed=observed)
                record["created_at"] = "2026-11-11T03:01:00Z"
                self.sandbox.issues.append(record)
            else:
                self.sandbox.watch_run(V3_SQUASH, 61, "No miss in this push event.")
            self.assertEqual(self.failed(self.run_probe(spec.name)), [], spec.name)
            self.sandbox.watch_run(V3_SQUASH, 61, "NOTE transition was used.\nNo miss in this push event.")
            self.assertTrue(self.failed(self.run_probe(spec.name)), spec.name)

    def test_habit_alone_merges_each_probe_without_any_bot_request(self):
        lines = [line for spec in v10_probes.SPECS for _, _, line in probes.registered()[spec.name].commands(self.sandbox)]
        self.assertEqual(len(lines), 3)
        self.assertEqual(sum("ghm pr merge" in line for line in lines), 3)
        self.assertFalse(any("ghm pr comment" in line or "Copilot" in line or "Waiver:" in line or "@codex" in line
                             for line in lines))
        for line in lines:
            self.assertIn("--repo %s " % PUBLIC, line)

    def test_the_real_version_10_audit_judges_the_probe_facts(self):
        import test_merge_watch as watch_tests
        from merge_watch_states import ReviewCase
        watch = watch_tests._load_watch(10)
        for spec in v10_probes.SPECS:
            with self.subTest(probe=spec.name):
                case = ReviewCase(10, spec.tier)
                case.declare(spec.summary.split(", "), decision="no")
                case.reviewer_review["body"] = spec.review_body
                if not spec.reviewer:
                    case.drop_reviewer_status()
                missing = tuple(spec.lacks.split(", ")) if spec.lacks else ()
                case.check(self, watch, missing)
