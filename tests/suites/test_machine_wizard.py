"""The account wizard (#44 §8, #48), run through `machine.py wizard` in a throwaway home.

Every `gh` call reaches the stand-in GitHub, whose logins take effect in the throwaway home:
a login writes `standin-account` into the `GH_CONFIG_DIR` it ran under, a file real gh never
reads, and the next status read answers from it. `gh auth setup-git` appends gh's credential
section to the home's `~/.gitconfig`. Every `git` call goes through a logging shim to the
real git, whose global file is the home's. So the call log shows each step's calls, and a
second run finds the state the first one left.

Every answer the wizard reads carries a planted credential-shaped value, in fields it ignores
as well, and no test runs `ghm` or any `gh` inside a login shell: the macOS login
profile reorders PATH, and a real gh there could reach the keychain.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import time
import unittest
from unittest import mock

import credential_plants as plants
import machine_support as ms
import support
from standins import environment
from machinelib import wizard as wizard_module
from machinelib.home import Home

AGENT, MAINTAINER, OTHER = "Habit098", "Habit130", "SomeoneElse"
IDS = {AGENT: ms.AGENT_ID, MAINTAINER: 2468, OTHER: 1357}
AGENT_SCOPES = "repo,read:org,gist,workflow"
HOST = ["--hostname", "github.com"]
STATUS = ["auth", "status"] + HOST + ["--active", "--json", "hosts"]
AGENT_LOGIN = ["auth", "login"] + HOST + ["--git-protocol", "https", "--web", "--scopes", AGENT_SCOPES]
MAINTAINER_LOGIN = ["auth", "login"] + HOST + ["--git-protocol", "https", "--web"]
SETUP_GIT = ["auth", "setup-git"] + HOST
UP_TO_MAINTAINER = [STATUS, AGENT_LOGIN, STATUS, SETUP_GIT, ["api", "user"], STATUS]
ALL_ACTING = ["agent account 登录", "git credential", "git commit 身份", "maintainer 配置", "ghm"]
STATE = "${GH_CONFIG_DIR}/standin-account"
ATTACHED = "stand-in login ran attached"
GH_HELPER = "!/opt/homebrew/bin/gh auth git-credential"


def credential_section(helper=GH_HELPER):
    """What `gh auth setup-git` writes for github.com: an empty reset, then gh's helper."""
    return '[credential "https://github.com"]\n\thelper = \n\thelper = %s\n' % helper


WIZARD = os.path.join(ms.MACHINE, "wizard.sh")
REAL_GIT = shutil.which("git", path="/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin")


def status_entry(login, scopes="gist, read:org, repo, workflow", source="keyring", state="success"):
    return {"state": state, "active": True, "host": "github.com", "login": login, "tokenSource": source,
            "scopes": scopes, "gitProtocol": "https", "error": plants.FIELD, "token": plants.FIELD}


def recording(path, agent_login=AGENT, maintainer_login=MAINTAINER, agent_exit=0, maintainer_exit=0, extra=(),
              helper=GH_HELPER):
    """The stand-in GitHub for the wizard: which account each login yields, or its failure."""
    calls = list(extra)
    calls.append({"args": STATUS, "when": [{"path": STATE, "absent": True}], "exit": 0,
                  "stdout": json.dumps({"hosts": {}, "note": plants.FIELD}) + "\n",
                  "stderr": "You are not logged into any accounts on github.com %s\n" % plants.FIELD})
    for login in (AGENT, MAINTAINER, OTHER):
        when = [{"path": STATE, "contains": login + "\n"}]
        calls.append({"args": STATUS, "when": when, "exit": 0, "stderr": plants.FIELD,
                      "stdout": json.dumps({"hosts": {"github.com": [status_entry(login)]}}) + "\n"})
        calls.append({"args": ["api", "user"], "when": when, "exit": 0, "stderr": plants.FIELD,
                      "stdout": json.dumps({"login": login, "id": IDS[login], "bio": plants.FIELD, "name": plants.FIELD}) + "\n"})
    for args, login, code in ((AGENT_LOGIN, agent_login, agent_exit), (MAINTAINER_LOGIN, maintainer_login, maintainer_exit)):
        call = {"args": args, "exit": code, "stdout": "%s\n" % ATTACHED, "stderr": ""}
        if code == 0:
            call["effects"] = [{"path": STATE, "write": login + "\n"}]
        calls.append(call)
    calls.append({"args": SETUP_GIT, "exit": 0, "stdout": plants.FIELD, "stderr": plants.FIELD,
                  "effects": [{"path": "${HOME}/.gitconfig", "append": credential_section(helper)}]})
    with open(path, "w") as handle:
        json.dump({"description": "The account wizard's stand-in GitHub, written by test_machine_wizard.py.",
                   "tool": "gh", "calls": calls}, handle)
    return path


class WizardCase(support.TempDirCase):
    def setUp(self):
        super(WizardCase, self).setUp()
        self.home = ms.make_home(self.path("home"))
        self.runs = 0
        self.recording = recording(self.path("gh.json"))

    def env(self, path=None, extra=None):
        self.scratches = getattr(self, "scratches", 0) + 1
        scratch = self.path("scratch-%d" % self.scratches)
        env = ms.machine_env(self.home, scratch, gh_recording=self.recording, extra=extra)
        # The default gh configuration is the home's, as gh resolves it without the variable.
        env["GH_CONFIG_DIR"] = os.path.join(self.home, ".config", "gh")
        env.update(extra or {})  # after the stand-in environment, which drops token variables
        git_bin = os.path.join(scratch, "git-bin")
        os.makedirs(git_bin)
        shim = os.path.join(git_bin, "git")
        with open(shim, "w") as handle:
            handle.write(
                "#!/bin/bash\n\"$STANDIN_PYTHON\" -c 'import json, os, sys; "
                "open(os.environ[\"STANDIN_LOG\"], \"a\").write(json.dumps({\"tool\": \"git\", \"args\": sys.argv[1:], "
                "\"recorded\": True}) + \"\\n\")' \"$@\"\nexec '%s' \"$@\"\n" % REAL_GIT
            )
        os.chmod(shim, 0o755)
        tripwire, rest = env["PATH"].split(os.pathsep, 1)
        env["PATH"] = os.pathsep.join([tripwire, git_bin, rest]) if path is None else path(tripwire, git_bin, rest)
        return scratch, env

    def wizard(self, path=None, extra=None):
        """Run the wizard; return (exit code, stdout, the calls it made)."""
        self.runs += 1
        scratch, env = self.env(path, extra)
        code, out, err = ms.run_machine(["wizard", "--home", self.home], env)
        plants.assert_no_values(self, out, err)
        self.assertEqual(err, "", "the wizard wrote to stderr")
        self.assertFalse(ms.ghm_called(scratch), "the wizard called ghm")
        calls = environment.read_log(scratch)
        plants.assert_absent(self, json.dumps(calls), "wizard stand-in log")
        for call in calls:
            self.assertTrue(call["recorded"], "a call no recording answers: %r" % call)
            self.assertNotEqual(call["args"][:2], ["auth", "logout"])
            self.assertNotEqual(call["args"][:2], ["auth", "token"])
            self.assertNotIn("--insecure-storage", call["args"])
        return code, out, calls

    def gh_calls(self, calls):
        return [call["args"] for call in calls if call["tool"] == "gh"]

    def git_writes(self, calls):
        return [call["args"] for call in calls if call["tool"] == "git" and not any(a.startswith("--get") or a == "--list" for a in call["args"])]

    def steps(self, out):
        return [(status, subject) for status, subject, _ in ms.lines(out)]

    def read(self, rel):
        with open(os.path.join(self.home, rel)) as handle:
            return handle.read()


class Walkthrough(WizardCase):
    def test_a_fresh_home_ends_set_up_and_names_the_install(self):
        code, out, calls = self.wizard()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.steps(out), [
            ("通过", "前提"),
            ("已完成", "agent account 登录"),
            ("已完成", "git credential"),
            ("已完成", "git commit 身份"),
            ("已完成", "maintainer 配置"),
            ("已完成", "ghm"),
            ("通过", "identity"),
        ])
        self.assertEqual(self.gh_calls(calls), [
            STATUS, AGENT_LOGIN, STATUS, SETUP_GIT, ["api", "user"], STATUS, MAINTAINER_LOGIN, STATUS,
            ["api", "user"],
        ])
        # The logins ran attached: their output reached the terminal, in order, uncaptured.
        self.assertEqual(out.count(ATTACHED), 2)
        self.assertEqual(self.git_writes(calls), [
            ["config", "--global", "user.email", ms.NOREPLY],
            ["config", "--global", "user.name", AGENT],
        ])
        # The last message names the install and quotes the ready command.
        with open(ms.READY) as handle:
            ready = handle.read().splitlines()[-1]
        last = out.rstrip("\n").splitlines()
        self.assertIn("install", last[-2])
        self.assertEqual(last[-1], ready)
        with open(os.path.join(self.home, ".config", "gh", "standin-account")) as handle:
            self.assertEqual(handle.read(), AGENT + "\n")
        with open(os.path.join(self.home, ".config", "gh-maintainer", "standin-account")) as handle:
            self.assertEqual(handle.read(), MAINTAINER + "\n")

    def test_the_end_state_passes_the_machine_checks_identity_item(self):
        self.assertEqual(self.wizard()[0], 0)
        scratch, env = self.env()
        code, out, _ = ms.run_machine(["check", "--home", self.home], env)
        self.assertEqual(ms.statuses(out, "machine check")["identity"], "通过", out)
        self.assertFalse(ms.ghm_called(scratch))

    def test_ghm_takes_19s_form_and_the_profile_holds_no_token(self):
        self.assertEqual(self.wizard()[0], 0)
        profile = self.read(".zshrc")
        plants.assert_absent(self, profile, "wizard-written shell profile")
        self.assertIn('GH_CONFIG_DIR="$HOME/.config/gh-maintainer"', profile)
        self.assertEqual(profile.count("gh auth token"), 1)
        definition = re.search(r"^ghm\(\) \{\n(.*?)^\}\n", profile, re.S | re.M)
        self.assertIsNotNone(definition, profile)
        self.assertIn("gh auth token --user Habit130", definition.group(1))
        self.assertIn('"$@"', definition.group(1))
        self.assertNotRegex(profile, r"gh[pousr]_[A-Za-z0-9]{36}")
        # zsh reads the block and names ghm a function, without running it.
        result = subprocess.run(["/bin/zsh", "-f", "-c", "source %s; whence -w ghm" % os.path.join(self.home, ".zshrc")],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                env={"HOME": self.home, "PATH": "/bin"})
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "ghm: function\n", ""))


class Command(WizardCase):
    """The one line habit runs (`machine/wizard.sh`), quoted in README.md."""

    def line(self):
        with open(WIZARD) as handle:
            lines = [line for line in handle.read().splitlines() if line and not line.startswith("#")]
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_readme_quotes_the_command_and_build_links_its_source(self):
        line = self.line()
        self.assertIn(line, support.read_text(os.path.join(support.REPO, "README.md")))
        guide = support.read_text(os.path.join(support.REPO, "docs", "agents", "build.md"))
        self.assertIn("(../../machine/wizard.sh)", guide)
        self.assertTrue(line.startswith("/bin/bash -c '") and line.endswith("'"))
        result = subprocess.run(["/bin/bash", "-n", "-c", line[len("/bin/bash -c '"):-1]], stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(os.path.exists("/usr/bin/python3"), "the command runs /usr/bin/python3, as on macOS")
    def test_it_runs_the_wizard_from_a_fresh_clone_of_origin(self):
        source = self.path("source")
        ms.build_source(source)
        bare = self.path("origin.git")
        # Use the Git transport because the source commit can still be repacking loose objects.
        subprocess.run(["git", "clone", "-q", "--bare", "--no-local", source, bare],
                       check=True, env=support.isolated_env())
        # The clone's URL goes to the local origin, through an include the home's own gitconfig
        # carries, so the wizard's global writes still land in the home.
        support.write_tree(self.home, {".gitconfig": "[include]\n\tpath = %s\n" % self.path("redirect")})
        with open(self.path("redirect"), "w") as handle:
            handle.write('[url "%s"]\n\tinsteadOf = https://github.com/Habit130/agent-repo-governance.git\n' % bare)
        scratch, env = self.env()
        result = subprocess.run(["/bin/bash", "-c", self.line()], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True, stdin=subprocess.DEVNULL)
        plants.assert_no_values(self, result.stdout, result.stderr)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(result.stdout.startswith("== account wizard\n"), result.stdout)
        self.assertIn("下一步：install", result.stdout)
        self.assertEqual([n for n in os.listdir(os.path.join(self.home, "tmp")) if n.startswith("tmp")], [],
                         "the cloned tree was not removed")
        self.assertIn(["clone", "--quiet", "--depth", "1", "https://github.com/Habit130/agent-repo-governance.git"],
                      [call["args"][:5] for call in environment.read_log(scratch) if call["tool"] == "git"])


class Rerun(WizardCase):
    def test_a_second_run_finds_every_step_in_place_and_changes_nothing(self):
        self.assertEqual(self.wizard()[0], 0)
        before = ms.snapshot(self.home)
        code, out, calls = self.wizard()
        self.assertEqual(code, 0, out)
        self.assertEqual(ms.snapshot(self.home), before)
        self.assertEqual(self.steps(out), [
            ("通过", "前提"),
            ("已就绪", "agent account 登录"),
            ("已就绪", "git credential"),
            ("已就绪", "git commit 身份"),
            ("已就绪", "maintainer 配置"),
            ("已就绪", "ghm"),
            ("通过", "identity"),
        ])
        # Only reads: no login, no setup-git, no git write.
        self.assertEqual(self.gh_calls(calls), [STATUS, ["api", "user"], STATUS, ["api", "user"]])
        self.assertEqual(self.git_writes(calls), [])
        self.assertNotIn(ATTACHED, out)


class Stops(WizardCase):
    """CRIT-6: each stop names its step, made only the calls listed, and the next run picks up."""

    def assert_stops(self, step, gh_calls, fragment, **kwargs):
        code, out, calls = self.wizard(**kwargs)
        self.assertEqual(code, 1, out)
        status, subject, detail = ms.lines(out)[-1]
        self.assertEqual((status, subject), ("停止", step), out)
        self.assertIn(fragment, detail)
        self.assertEqual(self.gh_calls(calls), gh_calls)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".agents")), "the wizard installed something")
        self.assertNotIn("下一步", out)
        return out, calls

    def assert_picks_up(self, done_now):
        self.recording = recording(self.path("gh-fixed.json"))
        code, out, _ = self.wizard()
        self.assertEqual(code, 0, out)
        done = [subject for status, subject in self.steps(out) if status == "已完成"]
        self.assertEqual(done, done_now)
        return out

    def write_account(self, config, login):
        support.write_tree(self.home, {".config/%s/standin-account" % config: login + "\n"})

    def test_gh_missing(self):
        _, calls = self.assert_stops("前提", [], "找不到 gh",
                                     path=lambda tripwire, git_bin, rest: os.pathsep.join([tripwire, git_bin, "/usr/bin", "/bin"]))
        self.assertEqual(calls, [])
        self.assert_picks_up(ALL_ACTING)

    def test_git_missing(self):
        _, calls = self.assert_stops("前提", [], "找不到 git",
                                     path=lambda tripwire, git_bin, rest: os.pathsep.join([tripwire, environment.BIN]))
        self.assertEqual(calls, [])
        self.assert_picks_up(ALL_ACTING)

    def test_a_token_variable_in_the_environment(self):
        self.assert_stops("前提", [], "GH_TOKEN", extra={"GH_TOKEN": plants.FIELD})
        self.assert_picks_up(ALL_ACTING)

    def test_the_default_login_held_by_another_account(self):
        self.write_account("gh", OTHER)
        self.assert_stops("agent account 登录", [STATUS], "gh auth logout --hostname github.com --user %s" % OTHER)
        os.remove(os.path.join(self.home, ".config", "gh", "standin-account"))  # habit logs it out
        self.assert_picks_up(ALL_ACTING)

    def test_the_agent_login_signed_in_as_the_maintainer_in_the_browser(self):
        self.recording = recording(self.path("gh-wrong.json"), agent_login=MAINTAINER)
        self.assert_stops("agent account 登录", [STATUS, AGENT_LOGIN, STATUS], "不是 Habit098")
        os.remove(os.path.join(self.home, ".config", "gh", "standin-account"))
        self.assert_picks_up(ALL_ACTING)

    def test_the_maintainer_configurations_login_held_by_another_account(self):
        self.recording = recording(self.path("gh-wrong.json"), maintainer_login=AGENT)
        self.assert_stops(
            "maintainer 配置", UP_TO_MAINTAINER + [MAINTAINER_LOGIN, STATUS],
            'GH_CONFIG_DIR="$HOME/.config/gh-maintainer" gh auth logout --hostname github.com --user Habit098')
        os.remove(os.path.join(self.home, ".config", "gh-maintainer", "standin-account"))
        self.assert_picks_up(["maintainer 配置", "ghm"])

    def test_the_maintainer_configuration_already_held_by_another_account(self):
        self.write_account("gh-maintainer", OTHER)
        self.assert_stops("maintainer 配置", UP_TO_MAINTAINER,
                          'GH_CONFIG_DIR="$HOME/.config/gh-maintainer" gh auth logout --hostname github.com --user %s' % OTHER)
        os.remove(os.path.join(self.home, ".config", "gh-maintainer", "standin-account"))
        self.assert_picks_up(["maintainer 配置", "ghm"])

    def test_a_maintainer_token_outside_the_keychain_names_the_maintainer_configuration(self):
        self.recording = recording(self.path("gh-plain.json"), extra=[
            {"args": STATUS, "when": [{"path": STATE, "contains": MAINTAINER + "\n"}],
             "stdout": json.dumps({"hosts": {"github.com": [status_entry(MAINTAINER, source="/x/hosts.yml")]}}) + "\n"},
        ])
        self.write_account("gh-maintainer", MAINTAINER)
        self.assert_stops("maintainer 配置", UP_TO_MAINTAINER,
                          'GH_CONFIG_DIR="$HOME/.config/gh-maintainer" gh auth logout --hostname github.com --user Habit130')

    def test_a_failing_identity_item_names_what_it_expects_and_never_what_it_found(self):
        # gh answers the agent account to the wizard's own read, then a planted login to the check's.
        self.recording = recording(self.path("gh-check.json"), extra=[
            {"args": ["api", "user"], "once": True, "when": [{"path": STATE, "contains": AGENT + "\n"}],
             "stdout": json.dumps({"login": AGENT, "id": ms.AGENT_ID}) + "\n"},
            {"args": ["api", "user"], "when": [{"path": STATE, "contains": AGENT + "\n"}], "exit": 1,
             "stdout": "", "stderr": "gh: Bad credentials %s\n" % plants.FIELD},
        ])
        code, out, _ = self.wizard()  # wizard() asserts no plant in the output
        self.assertEqual(code, 1, out)
        self.assertIn("[失败] identity：gh 应以 agent account Habit098 操作", out)
        self.assertNotIn("下一步", out)

    def test_habit_declines_the_agent_login(self):
        self.recording = recording(self.path("gh-declined.json"), agent_exit=1)
        self.assert_stops("agent account 登录", [STATUS, AGENT_LOGIN], "没有完成")
        self.assertFalse(os.path.exists(os.path.join(self.home, ".gitconfig")))
        self.assert_picks_up(ALL_ACTING)

    def test_the_maintainer_login_fails(self):
        self.recording = recording(self.path("gh-failed.json"), maintainer_exit=1)
        self.assert_stops("maintainer 配置", UP_TO_MAINTAINER + [MAINTAINER_LOGIN], "没有完成")
        self.assertFalse(os.path.exists(os.path.join(self.home, ".zshrc")))
        self.assert_picks_up(["maintainer 配置", "ghm"])

    def test_a_login_shell_other_than_zsh(self):
        self.assert_stops("ghm", UP_TO_MAINTAINER + [MAINTAINER_LOGIN, STATUS], "不是 zsh", extra={"SHELL": "/bin/bash"})
        self.assertFalse(os.path.exists(os.path.join(self.home, ".zshrc")))
        self.assert_picks_up(["ghm"])

    def test_an_edited_ghm_block(self):
        self.assertEqual(self.wizard()[0], 0)
        support.write_tree(self.home, {".zshrc": self.read(".zshrc").replace('command gh "$@"', "command gh")})
        before = ms.snapshot(self.home)
        self.assert_stops("ghm", [STATUS, ["api", "user"], STATUS], "被改过")
        self.assertEqual(ms.snapshot(self.home), before)

    def test_another_ghm_definition(self):
        support.write_tree(self.home, {".zshrc": "alias ghm='gh'\n"})
        self.assert_stops("ghm", UP_TO_MAINTAINER + [MAINTAINER_LOGIN, STATUS], "别的 ghm 定义")
        self.assertEqual(self.read(".zshrc"), "alias ghm='gh'\n")


class CredentialRoute(WizardCase):
    """A1: git takes every matching helper in config order, an empty value clearing the list,
    and asks them in turn. The step is done only when that list is exactly gh's helper.

    Each case asks the real git, in the throwaway home, which helper answers github.com. Every
    helper is test-local: gh's is a fake gh printing the agent account, the others print the
    maintainer account and leave a mark, so no real gh, keychain or credential is reached.
    """

    def setUp(self):
        super(CredentialRoute, self).setUp()
        fake = self.path("fake-gh-bin", "gh")
        support.write_tree(self.path("fake-gh-bin"), {"gh": (
            "#!/bin/bash\ncat >/dev/null\n[ \"$*\" = 'auth git-credential get' ] && "
            "printf 'username=Habit098\\npassword=agent-marker\\n'\nexit 0\n")})
        os.chmod(fake, 0o755)
        self.gh_helper = "!%s auth git-credential" % fake
        self.recording = recording(self.path("gh-route.json"), helper=self.gh_helper)
        self.other_mark = self.path("other-helper-ran")
        # A helper that supplies a complete credential for the maintainer account, and a planted value.
        self.other = "!f() { cat >/dev/null; touch '%s'; echo username=Habit130; echo %s; }; f" % (
            self.other_mark, shlex.quote("password=" + plants.FIELD))

    def after_setup_git(self, text):
        """Have the stand-in's setup-git leave text after gh's section, where its reset can't clear it."""
        with open(self.recording) as handle:
            calls = json.load(handle)
        calls["calls"][-1]["effects"][0]["append"] += text
        with open(self.recording, "w") as handle:
            json.dump(calls, handle)

    def fill(self, extra=None):
        """(username git's credential fill gets for github.com, whether the other helper ran)."""
        _, env = self.env(extra=extra)
        env["GIT_TERMINAL_PROMPT"] = "0"
        for name in ("GIT_ASKPASS", "SSH_ASKPASS"):
            env.pop(name, None)
        work = self.path("fill-%d" % self.scratches)
        os.makedirs(work)
        result = subprocess.run([REAL_GIT, "credential", "fill"], input="protocol=https\nhost=github.com\n\n", cwd=work,
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        names = [line[len("username="):] for line in result.stdout.splitlines() if line.startswith("username=")]
        ran = os.path.exists(self.other_mark)
        if ran:
            os.remove(self.other_mark)
        return (names[0] if names else None), ran

    def assert_routed_through_gh_alone(self, extra=None):
        code, out, calls = self.wizard(extra=extra)
        self.assertEqual(code, 0, out)
        self.assertIn(("已完成", "git credential"), self.steps(out))
        self.assertIn(SETUP_GIT, self.gh_calls(calls))
        self.assertEqual(self.fill(extra), (AGENT, False))
        before = ms.snapshot(self.home)
        code, out, calls = self.wizard(extra=extra)
        self.assertEqual(code, 0, out)
        self.assertIn(("已就绪", "git credential"), self.steps(out))
        self.assertNotIn(SETUP_GIT, self.gh_calls(calls))
        self.assertEqual(ms.snapshot(self.home), before)

    def test_an_earlier_helper_before_a_trailing_gh_helper_without_its_reset(self):
        # Acceptance's A1: the last github.com helper is gh's, but nothing clears the one before it.
        support.write_tree(self.home, {".gitconfig": (
            "[credential]\n\thelper = \"%s\"\n[credential \"https://github.com\"]\n\thelper = %s\n"
            % (self.other, self.gh_helper))})
        self.assertEqual(self.fill()[0], MAINTAINER)  # before: the earlier helper answers
        self.assert_routed_through_gh_alone()

    def test_a_system_helper_such_as_the_keychains(self):
        system = self.path("system-gitconfig")
        with open(system, "w") as handle:
            handle.write("[credential]\n\thelper = \"%s\"\n" % self.other)
        extra = {"GIT_CONFIG_SYSTEM": system, "GIT_CONFIG_NOSYSTEM": "0"}
        self.assertEqual(self.fill(extra)[0], MAINTAINER)
        self.assert_routed_through_gh_alone(extra)

    def test_a_username_qualified_reset_cannot_hide_an_earlier_helper(self):
        support.write_tree(self.home, {".gitconfig": (
            '[credential]\n\thelper = "%s"\n[credential "https://OtherUser@github.com"]\n'
            '\thelper = \n\thelper = %s\n' % (self.other, self.gh_helper))})
        self.assertEqual(self.fill(), (MAINTAINER, True))
        self.assert_routed_through_gh_alone()

    def test_an_alternate_port_reset_cannot_hide_an_earlier_helper(self):
        support.write_tree(self.home, {".gitconfig": (
            '[credential]\n\thelper = "%s"\n[credential "https://github.com:8443"]\n'
            '\thelper = \n\thelper = %s\n' % (self.other, self.gh_helper))})
        self.assertEqual(self.fill(), (MAINTAINER, True))
        self.assert_routed_through_gh_alone()

    def test_an_uncertain_reset_never_erases_a_helper_from_the_safety_check(self):
        # All were previously approximated as matches, including parse failures. None may
        # prove a safe route by clearing the helper before it. A later canonical reset can.
        for url in ("https://[", "https://*", "https://GITHUB.COM", "https://github.com?x",
                    "https://github.com#x", "https://github.com:443", "https://github.com/repo/..",
                    "https://%67ithub.com"):
            with self.subTest(url=url):
                support.write_tree(self.home, {".gitconfig": (
                    '[credential]\n\thelper = "%s"\n[credential "%s"]\n'
                    '\thelper = \n\thelper = %s\n' % (self.other, url, self.gh_helper))})
                self.assert_routed_through_gh_alone()

    def test_an_uncertain_reset_after_an_extra_helper_cannot_report_success(self):
        # A parse-error reset used to erase this known helper from the modeled chain.
        # The canonical reset is before it, so setup-git cannot repair this ordering.
        self.after_setup_git('[credential]\n\thelper = "%s"\n'
                             '[credential "https://["]\n\thelper = \n\thelper = %s\n'
                             % (self.other, self.gh_helper))
        code, out, calls = self.wizard()
        self.assertEqual(code, 1, out)
        self.assertEqual(ms.lines(out)[-1][:2], ("停止", "git credential"))
        self.assertEqual(self.git_writes(calls), [])

    def test_a_normalized_hostname_cannot_hide_an_earlier_helper(self):
        support.write_tree(self.home, {".gitconfig": (
            '[credential "https://github.com."]\n\thelper = "%s"\n'
            '[credential "https://github.com"]\n\thelper = %s\n' % (self.other, self.gh_helper))})
        self.assertEqual(self.fill(), (MAINTAINER, True))
        self.assert_routed_through_gh_alone()

    def test_a_helper_after_gh_that_setup_git_leaves_in_place_stops_the_step(self):
        # Applied after gh's reset, it would also receive every credential git approves.
        self.after_setup_git("[credential]\n\thelper = \"%s\"\n" % self.other)
        code, out, made = self.wizard()  # wizard() asserts no plant in the output
        self.assertEqual(code, 1, out)
        status, subject, detail = ms.lines(out)[-1]
        self.assertEqual((status, subject), ("停止", "git credential"))
        self.assertIn("仍不只是 gh 的", detail)
        self.assertEqual(self.git_writes(made), [])

    def test_a_helper_for_every_https_host_after_gh_stops_the_step(self):
        # Bugbot on 2aec3b6: an empty host is a pattern git applies to github.com too.
        self.after_setup_git('[credential "https://"]\n\thelper = "%s"\n' % self.other)
        code, out, _ = self.wizard()
        self.assertEqual(code, 1, out)
        self.assertEqual(ms.lines(out)[-1][:2], ("停止", "git credential"))
        # git itself applies it: reject runs every helper for github.com, and the other one leaves its mark.
        _, env = self.env()
        work = self.path("reject")
        os.makedirs(work)
        for name in ("GIT_ASKPASS", "SSH_ASKPASS"):
            env.pop(name, None)
        subprocess.run([REAL_GIT, "credential", "reject"], input="protocol=https\nhost=github.com\nusername=x\npassword=y\n\n",
                       cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertTrue(os.path.exists(self.other_mark), "git didn't apply the empty-host helper to github.com")

    def test_a_conditional_include_is_named_as_unchecked(self):
        support.write_tree(self.home, {".gitconfig": '[includeIf "gitdir:~/work/"]\n\tpath = ~/.gitconfig-work\n'})
        code, out, _ = self.wizard()
        self.assertEqual(code, 0, out)
        detail = [d for _, subject, d in ms.lines(out) if subject == "git credential"][0]
        self.assertIn("includeIf", detail)

    def test_uncertain_service_guidance_identifies_source_without_deleting_helpers(self):
        other_config = self.path("other-service.config")
        text = '[credential "https://GitLab.com"]\n\thelper = "%s"\n' % self.other
        with open(other_config, "w") as handle:
            handle.write(text)
        self.after_setup_git('[include]\n\tpath = %s\n' % other_config)
        code, out, calls = self.wizard()
        self.assertEqual(code, 1, out)
        self.assertIn("credential.https://GitLab.com.helper", out)
        self.assertIn(other_config, out)
        self.assertIn("单独授权", out)
        self.assertNotIn("找出其余的设置并删掉", out)
        self.assertNotIn("--get-regexp", out)
        self.assertFalse(self.other in out, "helper contents in wizard output")
        self.assertEqual(self.git_writes(calls), [])
        with open(other_config) as handle:
            self.assertTrue(handle.read() == text, "wizard changed its input configuration")

    def test_conditional_guidance_lists_each_condition_and_source_as_unverified(self):
        conditions = ('gitdir:~/work/', 'hasconfig:remote.*.url:https://example.invalid/**',
                      'onbranch:work/**')
        included = self.path("conditional.config")
        text = ''.join('[includeIf "%s"]\n\tpath = ~/unused.config\n' % c for c in conditions)
        with open(included, "w") as handle:
            handle.write(text)
        support.write_tree(self.home, {".gitconfig": '[include]\n\tpath = %s\n' % included})
        code, out, _ = self.wizard()
        self.assertEqual(code, 0, out)
        for condition in conditions:
            self.assertIn(condition, out)
        self.assertIn(included, out)
        self.assertIn("仓库内路由尚未验证", out)
        self.assertIn("单独授权", out)
        self.assertIn("当前分支", out)
        self.assertIn("remote", out)
        self.assertIn("系统、全局、仓库", out)
        self.assertNotIn("请 habit 自己确认", out)
        self.assertNotIn("--get-regexp", out)
        with open(included) as handle:
            self.assertEqual(handle.read(), text)

    def test_diagnostic_metadata_redacts_credentials_and_quotes_control_characters(self):
        # Non-token-shaped URL passwords need protection as well as known secret shapes.
        password = plants.URL_PARTS["password"] + " synthetic password not a token"
        # File names can carry each recognized shape. The URL fields live inside the file.
        directory = self.path(*(plants.SAMPLES[kind] for kind in plants.SHAPE_PLANTS))
        with ms.diagnostic_fixture():
            os.makedirs(directory)
        origin = os.path.join(directory, "source.config")
        url = "https://someone:%s@GitLab.com:8443/project" % password
        text = ('[credential "%s"]\n\thelper = "%s"\n'
                '[includeIf "hasconfig:remote.*.url:%s"]\n\tpath = ~/unused.config\n'
                '[includeIf "gitdir:~/line\x1bforged/"]\n\tpath = ~/unused.config\n' %
                (url, self.other, url))
        text += '[credential "someone:%s@GitLab.com"]\n\thelper = store\n' % password
        with ms.diagnostic_fixture(), open(origin, "w") as handle:
            handle.write(text)
        self.after_setup_git('[include]\n\tpath = "%s"\n' % origin)
        code, out, _ = self.wizard()
        self.assertEqual(code, 1, out)
        self.assertFalse("synthetic" in out, "URL password leaked in diagnostic metadata")
        self.assertIn("GitLab.com:8443/project", out)
        self.assertIn("<已隐藏>@", out)
        self.assertIn("仓库内路由尚未验证", out)
        self.assertNotIn("\x1b", out)
        self.assertIn("line\\u001bforged/", out)
        with ms.diagnostic_fixture(), open(origin) as handle:
            self.assertTrue(handle.read() == text, "wizard changed its input configuration")

    def test_path_provenance_preserves_url_punctuation_outside_url_fields(self):
        origin = self.path("team@work", "config?#local")
        conditions = ('gitdir:~/team@work/repo?#/', 'onbranch:topic@work?#')
        text = '[credential "https://GitLab.com"]\n\thelper = "%s"\n' % self.other
        text += ''.join('[includeIf "%s"]\n\tpath = ~/unused.config\n' % c for c in conditions)
        support.write_tree(os.path.dirname(origin), {os.path.basename(origin): text})
        self.after_setup_git('[include]\n\tpath = "%s"\n' % origin)
        code, out, _ = self.wizard()
        self.assertEqual(code, 1, out)
        self.assertIn(origin, out)
        for condition in conditions:
            self.assertIn(condition, out)
        self.assertFalse(self.other in out, "helper contents in wizard output")
        with open(origin) as handle:
            self.assertTrue(handle.read() == text, "wizard changed its input configuration")

    def test_url_tails_are_withheld_before_userinfo_in_both_diagnostics(self):
        origin = self.path("url-tails.config")
        self.after_setup_git('[include]\n\tpath = "%s"\n' % origin)
        for field in ("credential", "remote-condition"):
            for delimiter in ("?", "#"):
                with self.subTest(field=field, delimiter=delimiter):
                    marker = plants.URL_PARTS["query" if delimiter == "?" else "fragment"]
                    url = "https://GitLab.com%signored@%s" % (delimiter, marker)
                    text = '[credential "%s"]\n\thelper = "%s"\n' % (
                        url if field == "credential" else "https://GitLab.com", self.other)
                    if field == "remote-condition":
                        text += '[includeIf "hasconfig:remote.*.url:%s"]\n\tpath = ~/unused.config\n' % url
                    with open(origin, "w") as handle:
                        handle.write(text)
                    code, out, _ = self.wizard()
                    self.assertEqual(code, 1)
                    self.assertFalse(marker in out, "private URL tail leaked in diagnostic metadata")
                    self.assertIn(origin, out)
                    self.assertIn("<已隐藏>", out)
                    with open(origin) as handle:
                        self.assertTrue(handle.read() == text, "wizard changed its input configuration")

    def test_a_key_git_can_read_but_urlsplit_cant_still_counts(self):
        self.after_setup_git('[credential "https://["]\n\thelper = "%s"\n' % self.other)
        code, out, _ = self.wizard()
        self.assertEqual(code, 1, out)
        self.assertEqual(ms.lines(out)[-1][:2], ("停止", "git credential"))


def credential_url_corpus():
    """Exhaustive small product, not random sampling: each spelling has all four layouts."""
    return [scheme + decorate.format(host=host)
            for scheme in ("https://", "http://", "")
            for host in ("github.com", "GITHUB.COM", "github.com.", "", "example.invalid",
                         "a-b.example.invalid", "*.com", "%67ithub.com")
            for decorate in ("{host}", "{host}/", "Someone@{host}", "{host}:8443", "{host}/repo")]


# The corpus runs in this many parts, each its own class so each is its own scheduling unit
# (tests/run.py); part k takes every CORPUS_PARTS-th URL from index k. A stride of 3 gives
# every part at least one of the corpus's few certain nonmatches, which each part asserts.
CORPUS_PARTS = 3


def corpus_part(index):
    return credential_url_corpus()[index::CORPUS_PARTS]


class CredentialRouteCase(WizardCase):
    """#105: bounded real-Git differential checks at the credential step and matcher seams.

    No login runs here. Helpers only emit synthetic markers and append action names to a
    test-local log; approve exercises fan-out even when fill stops at the first helper.
    """

    def setUp(self):
        super(CredentialRouteCase, self).setUp()
        self.actions = self.path("helper-actions")
        for name, account in (("gh", "route-agent"), ("earlier", "route-earlier"), ("candidate", "route-candidate")):
            support.write_tree(self.path("helpers"), {name: {
                "content": (
                    "#!/bin/sh\ncat >/dev/null\nprintf '%s %%s\\n' \"$1\" >> '%s'\n"
                    "if [ \"$1\" = get ]; then printf 'username=%s\\npassword=synthetic-marker\\n'; fi\n"
                    % (name, self.actions, account)),
                "mode": "100755",
            }})
        self.gh_helper = "!%s auth git-credential" % self.path("helpers", "gh")
        # gh's synthetic script receives the action after its two fixed arguments.
        gh = self.path("helpers", "gh")
        with open(gh) as handle:
            text = handle.read()
        with open(gh, "w") as handle:
            handle.write(text.replace('cat >/dev/null', 'shift 2\ncat >/dev/null'))
        self.recording = recording(self.path("gh-generated.json"), helper=self.gh_helper)
        _, self.route_env = self.env()
        # Start from a minimal environment: inherited Git config injections, askpass,
        # tracing and executable-path overrides must not escape the synthetic home.
        self.route_env = {key: value for key, value in self.route_env.items()
                          if not key.startswith("GIT_") and key not in ("SSH_ASKPASS", "GCM_INTERACTIVE")}
        self.route_env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.path.join(self.home, ".gitconfig"),
                              GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="/usr/bin/false")
        # Pin a disposable empty repository so neither subprocess cwd can discover
        # repository-local configuration above the scratch directory or HOME.
        repository = self.path("credential-context.git")
        self.route_env["GIT_DIR"] = repository
        subprocess.run([REAL_GIT, "init", "--quiet", "--bare", repository],
                       cwd=self.home, env=self.route_env, check=True, timeout=10)
        self.work = self.path("outside-repository")
        os.makedirs(self.work)
        self.step = wizard_module.Wizard(Home(self.home, self.route_env))

    def section(self, url, helpers):
        heading = "[credential]" if url is None else '[credential "%s"]' % url
        return heading + "\n" + "".join("\thelper = %s\n" % helper for helper in helpers)

    def helper(self, name):
        return "!" + self.path("helpers", name)

    def configure(self, text):
        support.write_tree(self.home, {".gitconfig": text})

    def git_action(self, action):
        if os.path.exists(self.actions):
            os.remove(self.actions)
        payload = "protocol=https\nhost=github.com\n"
        if action == "approve":
            payload += "username=route-agent\npassword=synthetic-marker\n"
        result = subprocess.run([REAL_GIT, "credential", action], input=payload + "\n", cwd=self.work,
                                env=self.route_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True, timeout=10)
        self.assertEqual(result.returncode, 0, "synthetic Git credential action failed")
        calls = support.read_text(self.actions).splitlines() if os.path.exists(self.actions) else []
        return result.stdout, calls

    def assert_certified_route(self, status):
        self.assertIn(status, (wizard_module.READY, wizard_module.DONE))
        output, calls = self.git_action("fill")
        fields = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
        self.assertTrue(fields.get("username") == "route-agent" and fields.get("password") == "synthetic-marker",
                        "fill did not return the expected synthetic identity")
        self.assertEqual(calls, ["gh get"])
        output, calls = self.git_action("approve")
        self.assertFalse(bool(output), "approve unexpectedly produced output")
        self.assertEqual(calls, ["gh store"], "approve helper fan-out is not gh-only")

    def check_corpus_part(self, index):
        """Part `index` of the corpus, with every assertion the whole corpus once had."""
        started = time.monotonic()
        urls = corpus_part(index)
        self.assertEqual(len(urls), 120 // CORPUS_PARTS)
        version = subprocess.check_output([REAL_GIT, "--version"], env=self.route_env,
                                          cwd=self.work, universal_newlines=True).strip()
        print("\nCredential corpus part %d of %d: %s; exhaustive 3 schemes x 8 hosts x 5 decorations; "
              "%d URLs x 2 orders x 2 resets = %d of 480 routes; subprocess timeout=10s"
              % (index + 1, CORPUS_PARTS, version, len(urls), 4 * len(urls)))
        statuses = set()
        certified = 0
        nonmatches = 0
        for url in urls:
            key = "credential.%s.helper" % url
            if wizard_module.helper_matches(key) is False:
                nonmatches += 1
                # No reset can mask this entry; approve visits all applicable helpers.
                self.configure(credential_section(self.gh_helper) + self.section(url, [self.helper("candidate")]))
                self.assertEqual(self.git_action("approve"), ("", ["gh store"]), key)
            for order in ("before", "after"):
                for reset in (False, True):
                    with self.subTest(url=url, order=order, reset=reset):
                        # Before gh, a reset alone can conceal the earlier helper if the
                        # model overmatches it. After gh, a helper exposes false nonmatches
                        # through approve even when fill short-circuits at gh.
                        helpers = ([""] if reset else [])
                        if order == "after" or not reset:
                            helpers.append(self.helper("candidate"))
                        block = self.section(url, helpers)
                        earlier = self.section(None, [self.helper("earlier")])
                        if order == "before":
                            config = earlier + block + self.section("https://github.com", [self.gh_helper])
                            tail = ""
                        else:
                            config = earlier + credential_section(self.gh_helper) + block
                            tail = block
                        self.configure(config)
                        self.recording = recording(self.path("gh-generated.json"), helper=self.gh_helper)
                        with open(self.recording) as handle:
                            entries = json.load(handle)
                        entries["calls"][-1]["effects"][0]["append"] += tail
                        with open(self.recording, "w") as handle:
                            json.dump(entries, handle)
                        try:
                            status, _ = self.step.git_credential()
                        except wizard_module.Stop:
                            statuses.add(wizard_module.STOP)
                            continue  # Uncertainty is safe, not evidence that Git must reject it.
                        statuses.add(status)
                        certified += 1
                        self.assert_certified_route(status)
                        before = ms.snapshot(self.home)
                        again, _ = self.step.git_credential()
                        self.assertEqual(again, wizard_module.READY)
                        self.assertEqual(ms.snapshot(self.home), before)
                        self.assert_certified_route(again)
        self.assertGreater(nonmatches, 0, "the certain-nonmatch branch was never exercised")
        self.assertEqual(statuses, {wizard_module.READY, wizard_module.DONE, wizard_module.STOP})
        print("Credential corpus part %d of %d: %d certified routes, %d certain nonmatches; %.2fs elapsed" %
              (index + 1, CORPUS_PARTS, certified, nonmatches, time.monotonic() - started))


class GeneratedCredentialRoute(CredentialRouteCase):
    def test_the_corpus_parts_cover_all_480_routes_once(self):
        urls = credential_url_corpus()
        self.assertEqual(len(urls), 120)
        self.assertEqual(len(set(urls)), 120)
        parts = [corpus_part(index) for index in range(CORPUS_PARTS)]
        self.assertEqual(sorted(url for part in parts for url in part), sorted(urls))
        self.assertEqual(sum(len(part) * 2 * 2 for part in parts), 480)
        cases = [value for name, value in sorted(globals().items()) if name.startswith("GeneratedCredentialCorpus")]
        self.assertEqual(len(cases), CORPUS_PARTS)
        for index, part in enumerate(parts):
            self.assertTrue(any(wizard_module.helper_matches("credential.%s.helper" % url) is False for url in part),
                            "corpus part %d has no certain nonmatch to exercise" % (index + 1))

    def test_oracle_rejects_an_unsafe_reset_certification(self):
        url = "https://someone@github.com"
        self.configure(self.section(None, [self.helper("earlier")]) + self.section(url, ["", self.gh_helper]))
        original = wizard_module.helper_matches
        with mock.patch.object(wizard_module, "helper_matches",
                               side_effect=lambda key: True if key == "credential.%s.helper" % url else original(key)):
            status, _ = self.step.git_credential()
        self.assertEqual(status, wizard_module.READY)
        self.assertEqual(self.git_action("fill")[1], ["earlier get"])
        with self.assertRaisesRegex(AssertionError, "expected synthetic identity"):
            self.assert_certified_route(status)

    def test_route_ignores_parent_repository_configuration(self):
        # Even TMPDIR inside a checkout must not let the oracle or the step discover
        # a parent repository's helper. This parent and its helper are synthetic too.
        init_env = {key: value for key, value in self.route_env.items() if key != "GIT_DIR"}
        subprocess.run([REAL_GIT, "init", "--quiet", "--bare", self.path(".git")],
                       env=init_env, cwd=self.work, check=True, timeout=10)
        subprocess.run([REAL_GIT, "config", "--file", self.path(".git", "config"),
                        "--add", "credential.helper", self.helper("candidate")],
                       env=init_env, cwd=self.work, check=True, timeout=10)
        self.configure(credential_section(self.gh_helper))
        self.assertEqual(self.git_action("approve"), ("", ["gh store"]))
        make_scratch = wizard_module.tempfile.mkdtemp
        with mock.patch.object(wizard_module.tempfile, "mkdtemp",
                               side_effect=lambda prefix: make_scratch(prefix=prefix, dir=self.tmp)):
            status, _ = self.step.git_credential()
        self.assertEqual(status, wizard_module.READY)
        self.assert_certified_route(status)

    def test_oracle_failure_does_not_echo_fill_fields(self):
        for output in ("username=unexpected-marker\npassword=synthetic-marker\n",
                       "username=route-agent\npassword=unexpected-marker\n"):
            with self.subTest(field="username" if output.startswith("username=unexpected") else "password"):
                with mock.patch.object(self, "git_action", return_value=(output, ["gh get"])):
                    with self.assertRaises(AssertionError) as caught:
                        self.assert_certified_route(wizard_module.READY)
                self.assertNotIn("unexpected-marker", str(caught.exception))

    def test_reset_negative_control_does_not_accept_a_failed_git_action(self):
        with mock.patch.object(self, "git_action", side_effect=AssertionError("synthetic action failed")):
            with self.assertRaisesRegex(AssertionError, "synthetic action failed"):
                self.test_oracle_rejects_an_unsafe_reset_certification()

    def test_oracle_rejects_a_false_nonmatch_hidden_by_fill_short_circuit(self):
        url = "https://github.com."
        self.configure(credential_section(self.gh_helper) + self.section(url, [self.helper("candidate")]))
        original = wizard_module.helper_matches
        with mock.patch.object(wizard_module, "helper_matches",
                               side_effect=lambda key: False if key == "credential.%s.helper" % url else original(key)):
            status, _ = self.step.git_credential()
        self.assertEqual(status, wizard_module.READY)
        self.assertEqual(self.git_action("fill")[1], ["gh get"])
        self.assertEqual(self.git_action("approve")[1], ["gh store", "candidate store"])
        with self.assertRaisesRegex(AssertionError, "approve helper fan-out is not gh-only"):
            self.assert_certified_route(status)


class GeneratedCredentialCorpus1(CredentialRouteCase):
    def test_generated_routes_agree_with_real_git(self):
        self.check_corpus_part(0)


class GeneratedCredentialCorpus2(CredentialRouteCase):
    def test_generated_routes_agree_with_real_git(self):
        self.check_corpus_part(1)


class GeneratedCredentialCorpus3(CredentialRouteCase):
    def test_generated_routes_agree_with_real_git(self):
        self.check_corpus_part(2)



class Scopes(WizardCase):
    def test_missing_scopes_go_to_habit_as_a_refresh(self):
        refreshed = "${GH_CONFIG_DIR}/standin-refreshed"
        refresh = ["auth", "refresh", "--hostname", "github.com", "--scopes", AGENT_SCOPES]
        self.recording = recording(self.path("gh-narrow.json"), extra=[
            {"args": STATUS, "when": [{"path": STATE, "contains": AGENT + "\n"}, {"path": refreshed, "absent": True}],
             "stdout": json.dumps({"hosts": {"github.com": [status_entry(AGENT, scopes="gist, read:org, repo")]}}) + "\n"},
            {"args": refresh, "stdout": ATTACHED + "\n", "effects": [{"path": refreshed, "write": "yes\n"}]},
        ])
        support.write_tree(self.home, {".config/gh/standin-account": AGENT + "\n"})
        code, out, calls = self.wizard()
        self.assertEqual(code, 0, out)
        self.assertEqual(self.gh_calls(calls)[:3], [STATUS, refresh, STATUS])
        self.assertIn(("已完成", "agent account 登录"), self.steps(out))
        self.assertIn("缺少 scopes workflow", out)


class Credentials(WizardCase):
    """CRIT-7 beyond the stand-in's answers: planted values in the files the wizard reads."""

    def test_no_planted_value_reaches_the_output_or_what_the_wizard_writes(self):
        old_email = "old-email " + plants.FIELD
        gitconfig = "[user]\n\temail = %s\n\tname = %s\n[credential]\n\thelper = %s\n" % (
            json.dumps(old_email), json.dumps(plants.FIELD), json.dumps(plants.FIELD))
        zshrc = "export NOT_A_SECRET=%s\n" % shlex.quote(plants.FIELD)
        support.write_tree(self.home, {".gitconfig": gitconfig, ".zshrc": zshrc})
        code, out, _ = self.wizard()  # wizard() asserts no plant in the output
        self.assertEqual(code, 0, out)
        for rel, old in ((".gitconfig", gitconfig), (".zshrc", zshrc)):
            added = [line for line in self.read(rel).splitlines() if line not in old.splitlines()]
            plants.assert_absent(self, "\n".join(added), "wizard additions to " + rel)
        self.assertFalse(old_email in self.read(".gitconfig"), "old email survived the identity update")
        self.assertTrue(self.read(".zshrc").startswith(zshrc), "original shell profile changed")

    def test_a_token_outside_the_keychain_stops_the_login_step(self):
        self.recording = recording(self.path("gh-plain.json"), extra=[
            {"args": STATUS, "when": [{"path": STATE, "contains": AGENT + "\n"}],
             "stdout": json.dumps({"hosts": {"github.com": [status_entry(AGENT, source="/x/hosts.yml %s" % plants.FIELD)]}}) + "\n"},
        ])
        support.write_tree(self.home, {".config/gh/standin-account": AGENT + "\n"})
        code, out, _ = self.wizard()
        self.assertEqual(code, 1)
        self.assertEqual(ms.lines(out)[-1][:2], ("停止", "agent account 登录"))
        self.assertIn("keychain", out)


if __name__ == "__main__":
    unittest.main()
