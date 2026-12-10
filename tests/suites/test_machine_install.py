"""Seam C, the install (#44 §8, Testing Decisions): every install fixture, the ready command and the machine rules."""

import fcntl
import json
import os
import shlex
import signal
import subprocess
import sys
import unittest

import credential_plants as plants
import machine_support as ms
import support
from standins import environment


class InstallCase(support.TempDirCase):
    def setUp(self):
        super(InstallCase, self).setUp()
        self.source = self.path("source")
        self.commit = ms.build_source(self.source)
        self.home = ms.ready_home(self.path("home"))
        self.runs = 0

    def env(self, gh=None, codex_recording=None, extra=None):
        self.runs += 1
        scratch = self.path("scratch-%d" % self.runs)
        os.makedirs(scratch)
        self.scratch = scratch
        gh = gh or ms.write_gh_recording(os.path.join(scratch, "gh.json"))
        return ms.machine_env(self.home, scratch, gh_recording=gh, codex_recording=codex_recording, extra=extra)

    def install(self, env=None, codex=None):
        env = env or self.env()
        args = ["install", "--source", self.source, "--home", self.home]
        if codex:
            args += ["--codex", codex]
        code, out, err = ms.run_machine(args, env)
        self.assertEqual(err, "", out)
        self.assertFalse(ms.ghm_called(self.scratch), "ghm was called")
        return code, out

    def h(self, *parts):
        return os.path.join(self.home, *parts)

    def read(self, *parts):
        return support.read_text(self.h(*parts))

    def write(self, files):
        support.write_tree(self.home, files)

    def notes(self, out, subject):
        return [detail for _, s, detail in ms.lines("\n".join(ms.section(out, "install %s" % self.commit))) if s == subject]

    def check(self, out):
        return ms.statuses(out, "machine check")


class InstallDiagnostics(InstallCase):
    """An install's own diagnostics and embedded reports (miss #253)."""

    def test_url_in_a_tracked_skill_name_is_withheld_when_reported(self):
        name = "mailto:fixture?ref=" + ms.DIAGNOSTIC_PLANTS["query"]
        skill = "skill-copies/skills/%s/SKILL.md" % name
        with ms.diagnostic_fixture():
            support.write_tree(self.source, {skill: "---\nname: fixture-extra\ndescription: Fixture.\n---\n"})
            support.git(self.source, "add", "--", "skill-copies/skills")
            self.write({".agents/skills/%s/old" % name: "original", ".local/state/skills/.skill-lock.json":
                        json.dumps({"skills": {name: {}}})})
            result = ms.run_machine(["install", "--source", self.source, "--home", self.home], self.env())
        ms.assert_diagnostic(self, result, 0, "[通过] machine skills：4 个 machine skills 就位："
                             "alpha-check、beta-flow、govern-repository、（已隐藏）")
        self.assertTrue(os.path.isfile(self.h(".agents", "skills", name, "SKILL.md")), "installed skill name changed")
        with ms.diagnostic_fixture():
            os.rename(self.h(".agents", "skills", name), self.path("held-skill"))
            checked = ms.run_machine(["check", "--home", self.home], self.env())
        ms.assert_diagnostic(self, checked, 1, "[失败] managed skills：（已隐藏） 不在了")

    def test_url_in_a_tracked_path_is_withheld_on_decode_refusal(self):
        bad = "skill-copies/skills/alpha-check/file:/record#%s/AGENTS.md" % ms.DIAGNOSTIC_PLANTS["fragment"]
        with ms.diagnostic_fixture():
            support.write_tree(self.source, {bad: "invalid stored name"})
            support.git(self.source, "add", "--", "skill-copies/skills")
            result = ms.run_machine(["install", "--source", self.source, "--home", self.home], self.env())
        ms.assert_diagnostic(self, result, 2, "拒绝：skill copy alpha-check 无法解码")

    def test_credential_in_the_upstream_commit_is_not_abbreviated(self):
        relative = "skill-copies/provenance.json"
        provenance = json.loads(support.read_text(os.path.join(self.source, relative)))
        # Keep the original abbreviation regression at the start of this repository field.
        provenance["license"]["commit"] = ms.AWS_KEY_ID + " " + plants.FIELD
        support.write_tree(self.source, {relative: json.dumps(provenance)})
        env = self.env()
        # The offline stand-in rejects this unknown comparison and records the masked request.
        env["STANDIN_REDACT_PLANTS"] = "1"
        result = ms.run_machine(["install", "--source", self.source, "--home", self.home], env)
        calls = environment.read_log(self.scratch)
        plants.assert_absent(self, json.dumps(calls), "install stand-in request log")
        self.assertTrue(any(call["tool"] == "gh" and not call["recorded"] and
                            any("/compare/<planted:aws-key>" in arg for arg in call["args"]) for call in calls),
                        "missing rejected upstream comparison in request audit")
        self.assertFalse(any(ms.AWS_KEY_ID[:12] in stream for stream in result[1:]), "credential prefix in output")
        ms.assert_diagnostic(self, result, 0, "[说明] upstream：无法比较 mattpocock/skills 与 <redacted ")

    def test_upstream_failure_stays_informational(self):
        gh = ms.write_gh_recording(self.path("gh.json"))
        ms.replace_response(gh, ["api", "repos/mattpocock/skills/compare/%s...HEAD" % ms.UPSTREAM_COMMIT],
                            1, "", ms.remote_error())
        result = ms.run_machine(["install", "--source", self.source, "--home", self.home], self.env(gh=gh))
        ms.assert_diagnostic(self, result, 0, "[说明] upstream：无法比较 mattpocock/skills")

    def test_unreadable_source_refusal(self):
        env = self.env()
        # Only this child's git fails. Keep the fixture response out of args and logs.
        git_bin = self.path("git-bin")
        support.write_tree(git_bin, {"git": {"mode": "100755", "content": "#!/bin/sh\ncat \"$FIXTURE_ERROR\" >&2\nexit 1\n"}})
        env["PATH"] = git_bin + os.pathsep + env["PATH"]
        env["FIXTURE_ERROR"] = self.path("git-error")
        support.write_tree(self.tmp, {"git-error": ms.remote_error()})
        result = ms.run_machine(["install", "--source", self.source, "--home", self.home], env)
        ms.assert_diagnostic(self, result, 2, "不是可读的 git checkout：git rev-parse HEAD 失败")

    def test_unreadable_local_path_keeps_its_punctuation(self):
        for basename in ("source#1?missing", "source:archive#1?missing"):
            with self.subTest(basename=basename):
                path = self.path(basename)
                result = ms.run_machine(["install", "--source", path, "--home", self.home], self.env())
                ms.assert_diagnostic(self, result, 2, "拒绝：源码树 %s 不是可读的 git checkout" % path)

    def test_install_prints_the_check_and_list_failures(self):
        gh = ms.write_gh_recording(self.path("gh.json"))
        ms.replace_response(gh, ["api", "user"], 0, json.dumps({"login": ms.AWS_KEY_ID}))
        result = ms.run_machine(["install", "--source", self.source, "--home", self.home], self.env(gh=gh))
        ms.assert_diagnostic(self, result, 1, "[失败] identity：gh 应以 agent account Habit098 操作")
        ms.assert_diagnostic(self, result, 1, "[失败] account：gh 应以 agent account Habit098 运行")


class FreshMachine(InstallCase):
    """A fresh machine, with the Codex stand-in replaying real output (CRIT-1, CRIT-3, CRIT-4)."""

    def test_install_shows_the_same_action_notes_as_the_standalone_list(self):
        files = ms.list_source_files()
        files["generator/govern-repository/store/4/change-note.md"] = "urgency: urgent\nmust-act: no\n\n此版本无需操作。\n"
        self.commit = support.commit_tree(self.source, files, "urgent version without a maintainer action")
        tally = support.read_text(os.path.join(support.FIXTURES, "parsers", "record", "tally.yml"))
        records = {"Habit130/tally": tally, "Habit130/at-three": tally.replace("version: 1\n", "version: 3\n", 1)}
        repositories = [{"nameWithOwner": name, "isPrivate": False, "defaultBranchRef": {"name": "main"}} for name in records]
        gh = ms.write_gh_recording(self.path("gh.json"), repositories=repositories, records=records)
        env = self.env(gh=gh)

        code, installed = self.install(env)
        self.assertEqual(code, 0, installed)
        entry = self.h(".agents", "governance", "machine", "scripts", "machine.py")
        code, standalone, err = support.run_cli(entry, ["list"], env=env)
        self.assertEqual((code, err), (0, ""), standalone)
        section = ms.section(installed, "governed-repository list")
        self.assertEqual(section, ms.section(standalone, "governed-repository list"))
        found = {name: detail for _, name, detail in ms.lines("\n".join(section))}
        note2 = self.h(".agents", "skills", "govern-repository", "store", "2", "change-note.md")
        self.assertIn("版本说明要求 habit 操作：版本 2（%s）" % note2, found["Habit130/tally"])
        self.assertIn("最高紧急度 urgent；版本说明要求 habit 操作：无", found["Habit130/at-three"])

    def test_copied_draft_does_not_advance_installed_governance_version(self):
        # The installed store includes draft v10, but ordinary selection stops at v9.
        source_store = os.path.join(self.source, "generator", "govern-repository", "store")
        env = self.env()
        code, out = self.install(env)
        self.assertEqual(code, 0, out)
        generator = self.h(".agents", "skills", "govern-repository")
        self.assertEqual(ms.snapshot(os.path.join(generator, "store")), ms.snapshot(source_store))
        code, out, err = support.run_cli(os.path.join(generator, "scripts", "govern.py"), ["store"], env=env)
        self.assertEqual((code, err), (0, ""), out)
        facts = json.loads(out)
        self.assertEqual((facts["versions"], facts["released"], facts["installed_version"]),
                         ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], [1, 2, 3, 4, 5, 6, 7, 8, 9], 9))

    def test_installs_every_step_and_passes_the_check(self):
        recording = ms.merge_codex_recordings(self.path("codex.json"), "codex-execpolicy.json", "codex-prompt-input-ready.json")
        env = self.env(codex_recording=recording)
        for name in ("HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "TMPDIR", "CODEX_HOME"):
            self.assertTrue(env[name].startswith(self.home), name)
        code, out = self.install(env, codex=ms.STANDIN_CODEX)
        self.assertEqual(code, 0, out)
        self.assertEqual(set(self.check(out).values()), {"通过"}, out)

        # 1. Machine skills: copies decoded, the generator copied whole in stored form.
        self.assertEqual(sorted(os.listdir(self.h(".agents", "skills"))), ms.MACHINE_NAMES)
        self.assertEqual(self.read(".agents", "skills", "alpha-check", ".notes", "kept.md"), "A stored dot segment, decoded at install.\n")
        generator = self.h(".agents", "skills", "govern-repository")
        self.assertTrue(os.path.isfile(os.path.join(generator, "store", "1", "templates", "dot-github", "governance", "record.yml")))
        self.assertFalse(os.path.exists(os.path.join(generator, "store", "1", "templates", ".github")))
        # 2. Machine rules.
        claude = json.loads(self.read(".claude", "settings.json"))
        self.assertEqual(claude, {"permissions": {"deny": ["Bash(ghm *)", "Bash(gh secret set *)", "Bash(gh secret delete *)", "Bash(gh secret remove *)"]}})
        opencode = json.loads(self.read(".config", "opencode", "opencode.json"))
        self.assertEqual(opencode, {"permission": {"bash": {p: "deny" for p in ("ghm", "ghm *", "gh secret set *", "gh secret delete *", "gh secret remove *")}}})
        self.assertIn('pattern = ["ghm"]', self.read(".codex", "rules", "governance.rules"))
        calls = environment.read_log(self.scratch)
        policy = [c["args"][4:] for c in calls if c["tool"] == "codex" and c["args"][:2] == ["execpolicy", "check"]]
        self.assertIn(["gh", "secret", "list"], policy)
        self.assertTrue(all(c["recorded"] for c in calls), [c for c in calls if not c["recorded"]])
        self.assertIn("[通过] Codex rules：`codex execpolicy check` 验证通过", out)
        # 3. Links.
        for path, target in ((".claude/skills", ".agents/skills"), (".claude/CLAUDE.md", ".agents/AGENTS.md"),
                             (".config/opencode/AGENTS.md", ".agents/AGENTS.md"), (".codex/AGENTS.md", ".agents/AGENTS.md")):
            self.assertTrue(os.path.islink(self.h(path)), path)
            self.assertEqual(os.path.realpath(self.h(path)), self.h(target))
        # 4. Installed state, and the machine tools.
        state = json.loads(self.read(".agents", "governance", "installed.json"))
        self.assertEqual(state["commit"], self.commit)
        self.assertEqual(sorted(state["skills"]), ms.MACHINE_NAMES)
        self.assertTrue(os.path.isfile(self.h(".agents", "governance", "machine", "scripts", "machine.py")))
        self.assertFalse(os.path.exists(self.h(".agents", "governance", "staging")))
        # 5 to 7. The check, the list and the upstream report ran.
        self.assertIn("== governed-repository list", out)
        self.assertIn("[说明] upstream：mattpocock/skills 没有比 111111111111 更新的 commit", out)

    def test_a_rerun_writes_nothing_new(self):
        self.install()
        before = ms.snapshot(self.home)
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual(ms.snapshot(self.home), before)
        self.assertEqual(self.notes(out, "Claude Code settings") + self.notes(out, "machine skills")[:-1], [])

    def test_codex_absent_skips_and_reports(self):
        code, out = self.install(codex=self.path("no-codex"))
        self.assertEqual(code, 0, out)
        self.assertIn("[跳过] Codex rules：没有找到 Codex CLI，未用 `codex execpolicy check` 验证", out)
        self.assertEqual(self.check(out)["Codex skill list"], "跳过")
        self.assertTrue(os.path.isfile(self.h(".codex", "rules", "governance.rules")))

    def test_the_installed_check_and_list_run_on_their_own(self):
        self.install()
        entry = self.h(".agents", "governance", "machine", "scripts", "machine.py")
        env = self.env()
        for command in ("check", "list"):
            result = subprocess.run(["/usr/bin/python3" if os.path.exists("/usr/bin/python3") else "python3", entry, command],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertEqual((result.returncode, result.stderr), (0, ""), result.stdout)
        code, out, _ = ms.run_machine(["check"], env)
        self.assertEqual(self.check(out)["managed skills"], "通过", out)
        self.assertEqual([p for p in ms.snapshot(self.home) if "__pycache__" in p], [])

    def test_first_party_wait_skill_joins_install_state_and_codex_check(self):
        name = "wait-on-pr"
        prefix = "machine/skills/" + name
        source = os.path.join(support.REPO, prefix)
        files = {prefix + "/" + rel: spec for rel, spec in ms._tree(source).items()}
        support.write_tree(self.source, files)
        support.git(self.source, "add", "--", prefix)
        support.git(self.source, "commit", "-qm", "add first-party skill")
        code, out = self.install()
        self.assertEqual(code, 0, out)
        state = json.loads(self.read(".agents", "governance", "installed.json"))
        self.assertIn(name, state["skills"])
        for rel in ("SKILL.md", "wait_on_pr.py"):
            self.assertEqual(self.read(".agents", "skills", name, rel), support.read_text(os.path.join(source, rel)))
        instructions = self.read(".agents", "skills", name, "SKILL.md")
        for term in ("idle reminder", "zero tool calls", "event=EVENT nonce=UUID", "--harness antigravity"):
            self.assertIn(term, instructions)
        self.assertFalse(os.path.exists(self.h(".agents", "governance", "machine", "skills")))
        # The older real Codex recording lists every original skill but omits the new one.
        recording = ms.merge_codex_recordings(self.path("codex.json"), "codex-execpolicy.json", "codex-prompt-input-ready.json")
        code, out, _ = ms.run_machine(["check", "--codex", ms.STANDIN_CODEX], self.env(codex_recording=recording))
        self.assertEqual(code, 1, out)
        self.assertIn("超出预算，被省略：wait-on-pr", out)
        self.assertEqual(self.check(out)["managed skills"], "通过", out)

    def test_the_real_copies_install(self):
        real = self.path("real-source")
        support.init_repo(real)
        files = ms.source_files()
        files = {path: spec for path, spec in files.items() if not path.startswith("skill-copies/")}
        for rel, spec in ms._tree(os.path.join(support.REPO, "skill-copies")).items():
            files["skill-copies/%s" % rel] = spec
        commit = support.commit_tree(real, files, "real copies")
        code, out, err = ms.run_machine(["install", "--source", real, "--home", self.home], self.env())
        self.assertEqual((code, err), (0, ""), out)
        state = json.loads(self.read(".agents", "governance", "installed.json"))
        expected = sorted(os.listdir(os.path.join(support.REPO, "skill-copies", "skills"))) + ["govern-repository"]
        self.assertEqual((state["commit"], sorted(state["skills"])), (commit, sorted(expected)))
        self.assertEqual(self.check(out)["Codex user-only key"], "通过", out)


class SkillsTakenOver(InstallCase):
    LOCK = {
        "version": 3,
        "skills": {
            name: {"source": "mattpocock/skills", "sourceType": "github", "sourceUrl": "https://github.com/mattpocock/skills.git",
                   "skillPath": "skills/x/%s/SKILL.md" % name, "skillFolderHash": "0" * 40,
                   "installedAt": "2026-10-16T00:00:00.000Z", "updatedAt": "2026-10-16T00:00:00.000Z"}
            for name in ("alpha-check", "beta-flow", "grill-me")
        },
        "dismissed": {"findSkillsPrompt": True},
    }

    def plant(self, lock_path):
        self.write({
            ".agents/skills/alpha-check/SKILL.md": ms.COPIES["alpha-check"]["SKILL.md"],
            ".agents/skills/alpha-check/.notes/kept.md": ms.COPIES["alpha-check"]["dot-notes/kept.md"],
            ".agents/skills/beta-flow/SKILL.md": "---\nname: beta-flow\ndescription: An older upstream text.\n---\n",
            ".agents/skills/grill-me/SKILL.md": "---\nname: grill-me\ndescription: Stays with npx skills.\n---\n",
            lock_path: json.dumps(self.LOCK, indent=2) + "\n",
        })

    def assert_taken_over(self, lock_path, out):
        lock = json.loads(self.read(*lock_path.split("/")))
        self.assertEqual(sorted(lock["skills"]), ["grill-me"])
        self.assertEqual(lock["dismissed"], {"findSkillsPrompt": True})
        self.assertEqual(lock["version"], 3)
        self.assertTrue(self.read(*lock_path.split("/")).endswith("}\n"))
        notes = self.notes(out, "machine skills")
        self.assertIn("接管同名 skill beta-flow：内容不同，已替换", notes)
        self.assertFalse(any("alpha-check" in n for n in notes[:-1]), notes)
        self.assertEqual(self.read(".agents", "skills", "beta-flow", "SKILL.md"), ms.COPIES["beta-flow"]["SKILL.md"])
        self.assertEqual(self.read(".agents", "skills", "grill-me", "SKILL.md"), "---\nname: grill-me\ndescription: Stays with npx skills.\n---\n")
        backups = [n for n in os.listdir(os.path.dirname(self.h(lock_path))) if ".governance-backup-" in n]
        self.assertEqual(len(backups), 1)
        self.assertIn("已从 ~/%s 移除被接管的条目：alpha-check、beta-flow" % lock_path, " ".join(self.notes(out, "lock file")))

    def test_skills_cli_installs_are_taken_over_and_their_lock_entries_removed(self):
        lock = ".local/state/skills/.skill-lock.json"
        self.plant(lock)
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assert_taken_over(lock, out)

    def test_without_xdg_state_home_the_lock_is_under_agents(self):
        lock = ".agents/.skill-lock.json"
        self.plant(lock)
        env = self.env()
        del env["XDG_STATE_HOME"]
        code, out = self.install(env)
        self.assertEqual(code, 0, out)
        self.assert_taken_over(lock, out)

    def test_a_managed_skill_overwritten_after_an_install_is_restored_and_listed(self):
        self.install()
        self.write({".agents/skills/alpha-check/SKILL.md": "---\nname: alpha-check\ndescription: Overwritten by npx skills.\n---\n"})
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn("alpha-check 在上次 install 后被改动或删除，已恢复", self.notes(out, "machine skills"))
        self.assertEqual(self.read(".agents", "skills", "alpha-check", "SKILL.md"), ms.COPIES["alpha-check"]["SKILL.md"])
        self.assertEqual(self.check(out)["managed skills"], "通过")

    def test_a_skill_dropped_from_the_set_is_removed(self):
        self.install()
        copies = {"alpha-check": ms.COPIES["alpha-check"]}
        self.commit = support.commit_tree(self.source, ms.source_files(copies), "drop beta-flow")
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertIn("beta-flow 已不在 machine skill set 里，已移除", self.notes(out, "machine skills"))
        self.assertFalse(any("本地改动" in n for n in self.notes(out, "machine skills")))
        self.assertFalse(os.path.lexists(self.h(".agents", "skills", "beta-flow")))
        state = json.loads(self.read(".agents", "governance", "installed.json"))
        self.assertEqual(sorted(state["skills"]), ["alpha-check", "govern-repository"])


    def test_a_dropped_skill_with_local_edits_says_so(self):
        self.install()
        with open(self.h(".agents", "skills", "beta-flow", "SKILL.md"), "a") as handle:
            handle.write("habit's edit.\n")
        self.commit = support.commit_tree(self.source, ms.source_files({"alpha-check": ms.COPIES["alpha-check"]}), "drop beta-flow")
        code, out = self.install()
        self.assertIn("beta-flow 已不在 machine skill set 里，已移除（它在上次 install 后有本地改动）", self.notes(out, "machine skills"))


class PersonalSkills(InstallCase):
    def test_a_personal_skill_sharing_a_machine_skills_name_is_kept_and_reported(self):
        personal = "---\nname: alpha-check\ndescription: habit's own alpha.\n---\n"
        self.write({".agents/skills/my-alpha/SKILL.md": personal, ".config/opencode/skills/beta-flow/SKILL.md": personal})
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.read(".agents", "skills", "my-alpha", "SKILL.md"), personal)
        failures = [d for s, subject, d in ms.lines(out) if subject == "名称冲突" and s == "失败"]
        self.assertEqual(len(failures), 2, failures)
        self.assertIn("~/.agents/skills/my-alpha", failures[0])
        self.assertIn("~/.config/opencode/skills/beta-flow", failures[1])

    def test_a_linked_personal_skill_missing_the_codex_key_is_only_reported(self):
        target = self.path("elsewhere", "linked-flow")
        skill_md = "---\nname: linked-flow\ndescription: Linked.\ndisable-model-invocation: true\n---\n"
        support.write_tree(target, {"SKILL.md": skill_md})
        os.makedirs(self.h(".agents", "skills"))
        os.symlink(target, self.h(".agents", "skills", "linked-flow"))
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual(os.listdir(target), ["SKILL.md"])
        self.assertEqual(self.notes(out, "Codex user-only key"), [])
        self.assertEqual(self.check(out)["Codex user-only key"], "通过")
        self.assertIn("[说明] Codex user-only key：personal skill linked-flow（链接） 缺少 Codex user-only key（只报告，不算失败）", out)

    def test_the_install_writes_nothing_inside_a_personal_skill_in_either_root(self):
        """CRIT-3, #69's S-2 to S-4: missing, quoted, spaced and commented keys, and links inside a skill."""
        flow = "---\nname: %s\ndescription: Personal.\ndisable-model-invocation: true\n---\n"
        keyless = 'interface:\n  display_name: "Shared"\n'
        external = self.path("dotfiles")
        roots = {".agents/skills": "agents", ".codex/skills": "codex"}
        files, targets = {}, {}
        for root, tag in sorted(roots.items()):
            for name, codex in (("plain", None), ("shown", keyless),
                                ("quoted", '"policy":\n  allow_implicit_invocation: true\n'),
                                ("spaced", "policy :\n  allow_implicit_invocation: true\n"),
                                ("commented", "policy:\n  # allow_implicit_invocation: false\n  allow_implicit_invocation: true\n"),
                                ("dirlink", None), ("filelink", None)):
                skill = "%s-%s" % (name, tag)
                files["%s/%s/SKILL.md" % (root, skill)] = flow % skill
                if codex is not None:
                    files["%s/%s/agents/openai.yaml" % (root, skill)] = codex
            targets[tag] = os.path.join(external, tag)
            support.write_tree(targets[tag], {"agents/openai.yaml": keyless, "openai.yaml": keyless})
        self.write(files)
        for root, tag in roots.items():
            os.symlink(os.path.join(targets[tag], "agents"), self.h(root, "dirlink-%s" % tag, "agents"))
            os.makedirs(self.h(root, "filelink-%s" % tag, "agents"))
            os.symlink(os.path.join(targets[tag], "openai.yaml"), self.h(root, "filelink-%s" % tag, "agents", "openai.yaml"))
        personal = sorted(self.h(root, name) for root in roots for name in os.listdir(self.h(root)))
        self.assertEqual(len(personal), 14)
        before = [ms.snapshot(path) for path in personal + [external]]

        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual([ms.snapshot(path) for path in personal + [external]], before)
        self.assertEqual(self.notes(out, "Codex user-only key"), [])
        self.assertNotIn("添加 Codex user-only key", out)
        self.assertEqual(self.check(out)["Codex user-only key"], "通过", out)
        noted = [d for s, subject, d in ms.lines(out) if subject == "Codex user-only key" and s == "说明"]
        self.assertEqual(len(noted), 14, noted)
        self.assertIn("personal skill ~/.codex/skills 里的 quoted-codex 缺少 Codex user-only key（只报告，不算失败）", noted)

    def test_a_machine_skills_name_under_codex_skills_is_reported(self):
        self.write({".codex/skills/alpha-check/SKILL.md": ms.COPIES["alpha-check"]["SKILL.md"]})
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertTrue(os.path.isfile(self.h(".codex", "skills", "alpha-check", "SKILL.md")))
        self.assertIn("[失败] 名称冲突：~/.codex/skills 里有 machine skill 的名称 alpha-check，Codex 会列出两次", out)


class GlobalFiles(InstallCase):
    def test_a_real_file_at_a_global_instruction_path_is_reported_never_overwritten(self):
        self.write({".codex/AGENTS.md": "Codex's own copy.\n"})
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.read(".codex", "AGENTS.md"), "Codex's own copy.\n")
        self.assertIn("~/.codex/AGENTS.md 是真实文件或目录，应链接到 ~/.agents/AGENTS.md；未覆盖", self.notes(out, "links"))
        self.assertTrue(os.path.islink(self.h(".claude", "CLAUDE.md")))
        self.assertEqual(self.check(out)["links"], "失败")

    def test_a_present_dsh_agents_md_is_reported_and_kept(self):
        self.write({".dsh/AGENTS.md": "dsh's copy.\n"})
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.read(".dsh", "AGENTS.md"), "dsh's copy.\n")
        self.assertIn("[失败] links：~/.dsh/AGENTS.md 存在，dsh 会把全局指令加载两次", out)

    def test_without_the_global_file_no_dangling_link_is_made(self):
        os.remove(self.h(".agents", "AGENTS.md"))
        code, out = self.install()
        self.assertFalse(os.path.lexists(self.h(".claude", "CLAUDE.md")))
        self.assertTrue(os.path.islink(self.h(".claude", "skills")))
        self.assertIn("~/.agents/AGENTS.md 不存在，未创建 ~/.claude/CLAUDE.md", self.notes(out, "links"))


class AppGlobalFiles(InstallCase):
    """The Antigravity app's global instruction link and its conflicting global files (#323)."""

    CONFLICTS = (".gemini/GEMINI.md", ".gemini/config/AGENTS.md", ".gemini/config/GEMINI.md")

    HOOKS = ".gemini/config/hooks.json"
    GROUP = "agent-repo-governance"

    def registered_command(self):
        group = json.loads(self.read(self.HOOKS))[self.GROUP]
        handler, = group["PreToolUse"]
        self.assertEqual(handler["matcher"], "run_command|manage_task")
        hook, = handler["hooks"]
        return shlex.split(hook["command"])

    def decision(self, name, args, extra_rules=()):
        payload = {"hookEventName": "PreToolUse", "toolCall": {"name": name, "args": args}}
        result = subprocess.run(self.registered_command() + list(extra_rules), input=json.dumps(payload), env=self.env(),
                                capture_output=True, text=True, check=True, timeout=10)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)["decision"]

    def test_registered_guard_classifies_inert_tool_input(self):
        code, out = self.install()
        self.assertEqual(code, 0, out)
        for line, expected in (("ghm", "deny"), ("gh secret set EXAMPLE", "deny"),
                               ("gh secret delete EXAMPLE", "deny"), ("gh secret remove EXAMPLE", "deny"),
                               ("gh secret list", "allow"), ("echo 'gh secret set EXAMPLE'", "allow"),
                               ("printf '%s' ghm", "allow"),
                               ("echo harmless && env FLAG=ok gh secret set EXAMPLE", "deny"),
                               ("printf x | command 'gh' secret remove EXAMPLE", "deny"),
                               ("pwd\nghm", "deny"), ("ghm; pwd", "deny"),
                               ("echo ';' ghm", "allow"), ("echo '# ok; ghm'", "allow"),
                               ("printf x # comment; ghm", "allow"),
                               ("echo data >& ghm", "allow"), ("echo data &>ghm", "allow"),
                               ("cat <<'END'\nghm\nEND", "allow")):
            with self.subTest(line=line):
                self.assertEqual(self.decision("run_command", {"CommandLine": line}), expected)
        self.assertEqual(self.decision("manage_task", {"Action": "send_input", "Input": "ghm\n"}), "deny")
        self.assertEqual(self.decision("manage_task", {"Action": "status"}), "allow")

    def test_continued_words_and_here_strings_in_inert_tool_input(self):
        self.assertEqual(self.install()[0], 0)
        rule = ("fixture stamp",)
        join = "\\\n"
        cases = (
            ("unquoted words", "fixture " + join + " stamp", "deny"),
            ("joined word", "fix" + join + "ture stamp", "deny"),
            ("after a continued argument", "note one " + join + " two; fixture stamp", "deny"),
            ("after a continued double quote", 'note "one' + join + 'two"; fixture stamp', "deny"),
            ("inside a double quote", 'fixture "st' + join + 'amp"', "deny"),
            ("inside a single quote", "fixture 'st" + join + "amp'", "allow"),
            ("escaped backslash", "note end\\" + join + "fixture stamp", "deny"),
            ("comment ends on the physical newline", "note # 'end" + join + "fixture stamp", "deny"),
            ("after a here-string and semicolon", "note <<< word; fixture stamp", "deny"),
            ("after a here-string and newline", "note <<< word\nfixture stamp", "deny"),
            ("descriptor belongs to here-string", "0<<<word fixture stamp", "deny"),
            ("descriptor between command words", "fixture 0<<<word stamp", "deny"),
            ("separated number is an argument", "fixture 0 <<<word stamp", "allow"),
            ("here-string operand is data", "note <<< 'text; fixture stamp'", "allow"),
            ("incomplete shell quote", 'note "unfinished', "deny"),
        )
        for label, line, expected in cases:
            with self.subTest(label=label):
                self.assertEqual(self.decision("run_command", {"CommandLine": line}, rule), expected)
        for text, expected in (("it's fine", "allow"), ('note "unfinished; fixture stamp', "allow"),
                               ("it's fine\nfixture stamp", "deny")):
            self.assertEqual(self.decision("manage_task", {"Action": "send_input", "Input": text}, rule), expected)

    def test_deep_json_gets_a_fixed_denial_without_diagnostics(self):
        self.assertEqual(self.install()[0], 0)
        raw = "[" * 4000 + "]" * 4000
        result = subprocess.run(self.registered_command(), input=raw, env=self.env(),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout), {"decision": "deny", "reason": "Invalid Antigravity tool input."})

    def test_invalid_candidate_update_keeps_the_working_registration_and_script(self):
        self.assertEqual(self.install()[0], 0)
        old_hooks = self.read(self.HOOKS)
        old_command = json.loads(old_hooks)[self.GROUP]["PreToolUse"][0]["hooks"][0]["command"]
        guard = next(arg for arg in shlex.split(old_command) if arg.endswith(".pyz"))
        with open(guard, "rb") as handle:
            old_script = handle.read()
        support.commit_tree(self.source, {**ms.source_files(), "machine/scripts/antigravity_guard.py":
                                          'print(\'{"decision":"allow"}\')\n'}, "unusable candidate")
        code, out = self.install()
        self.assertNotEqual(code, 0, out)
        self.assertIn("Antigravity", out)
        self.assertEqual(self.read(self.HOOKS), old_hooks)
        with open(guard, "rb") as handle:
            self.assertEqual(handle.read(), old_script)
        self.assertEqual(self.decision("run_command", {"CommandLine": "ghm"}), "deny")
        self.assertEqual(self.decision("run_command", {"CommandLine": "pwd"}), "allow")

    def recover(self):
        entry = self.h(".agents", "governance", "machine", "scripts", "machine.py")
        code, out, err = support.run_cli(entry, ["recover-antigravity", "--home", self.home], env=self.env())
        self.assertEqual((code, err), (0, ""), out)

    def test_external_recovery_restores_absence_and_reinstall_works(self):
        self.assertEqual(self.install()[0], 0)
        os.unlink(self.h(".agents/governance/hooks/antigravity_guard.pyz"))
        self.recover()
        self.assertFalse(os.path.lexists(self.h(self.HOOKS)))
        self.recover()
        self.assertEqual(self.install()[0], 0)
        self.assertEqual(self.decision("run_command", {"CommandLine": "pwd"}), "allow")

    def test_external_recovery_keeps_groups_edited_after_install(self):
        self.write({self.HOOKS: json.dumps({"personal": {"enabled": True}})})
        os.chmod(self.h(self.HOOKS), 0o640)
        self.assertEqual(self.install()[0], 0)
        data = json.loads(self.read(self.HOOKS))
        self.assertEqual(data["personal"], {"enabled": True})
        data["personal"]["enabled"] = False
        data["later"] = {"Stop": []}
        with open(self.h(self.HOOKS), "w") as handle:
            json.dump(data, handle)
        self.assertEqual(self.install()[0], 0)
        self.recover()
        self.assertEqual(json.loads(self.read(self.HOOKS)), {"personal": {"enabled": False}, "later": {"Stop": []}})
        self.assertEqual(os.stat(self.h(self.HOOKS)).st_mode & 0o777, 0o640)

    def test_an_old_receipt_cannot_claim_a_replacement_group(self):
        self.assertEqual(self.install()[0], 0)
        original = json.dumps({self.GROUP: {"Stop": []}, "personal": {"enabled": False}})
        self.write({self.HOOKS: original})
        for command in (["install", "--source", self.source], ["recover-antigravity"]):
            with self.subTest(command=command[0]):
                before = ms.snapshot(self.home)
                code, out, err = ms.run_machine(command + ["--home", self.home], self.env())
                self.assertNotEqual(code, 0, out)
                self.assertEqual(err, "")
                self.assertIn("个人组", out)
                self.assertIn("手动恢复", out)
                self.assertEqual(ms.snapshot(self.home), before)

    def test_recovery_waits_while_the_first_install_has_yet_to_create_its_hook_directory(self):
        # Hold the install lock at the earliest point in a fresh home. While the
        # recovery CLI is waiting, make an unowned group visible as a control.
        lock = os.open(self.home, os.O_RDONLY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            env = self.env()
            with subprocess.Popen([sys.executable, ms.ENTRY, "recover-antigravity", "--home", self.home],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env) as recovering:
                try:
                    with self.assertRaises(subprocess.TimeoutExpired):
                        recovering.wait(timeout=1)
                    self.write({self.HOOKS: json.dumps({self.GROUP: {"Stop": []}})})
                finally:
                    fcntl.flock(lock, fcntl.LOCK_UN)
                out, err = recovering.communicate(timeout=10)
                self.assertNotEqual(recovering.returncode, 0, out)
                self.assertEqual(err, "")
                self.assertIn("归属", out)
        finally:
            os.close(lock)

    def test_unsafe_existing_hooks_are_preserved(self):
        for raw in ("{", "[]", '{"personal": {}, "personal": {}}',
                    json.dumps({self.GROUP: {"Stop": []}})):
            with self.subTest(raw=raw):
                self.write({self.HOOKS: raw})
                code, out = self.install()
                self.assertNotEqual(code, 0, out)
                self.assertIn("外部终端", out)
                self.assertEqual(self.read(self.HOOKS), raw)
                self.assertFalse(os.path.exists(self.h(".agents/governance/hooks/antigravity_guard.pyz")))

    def test_linked_hooks_directory_is_neither_modified_nor_activated(self):
        elsewhere = self.path("personal-settings")
        os.makedirs(elsewhere)
        os.makedirs(self.h(".gemini"))
        os.symlink(elsewhere, self.h(".gemini/config"))
        code, out = self.install()
        self.assertNotEqual(code, 0, out)
        self.assertIn("外部终端", out)
        self.assertEqual(os.listdir(elsewhere), [])

    def test_interrupted_registration_change_retries_and_retires_the_old_group(self):
        self.assertEqual(self.install()[0], 0)
        old_hooks = self.read(self.HOOKS)
        command = {"CommandLine": "fixture-stamp"}
        self.assertEqual(self.decision("run_command", command), "allow")

        # A later release changes both the packaged script and its registered arguments.
        files = ms.source_files()
        files["machine/scripts/machinelib/rules.py"]["content"] += '\nFORBIDDEN_COMMANDS += ("fixture-stamp",)\n'
        files["machine/scripts/antigravity_guard.py"]["content"] += "\n# Second fixture release.\n"
        support.commit_tree(self.source, files, "change fixture registration")
        entry = os.path.join(self.source, "machine", "scripts", "machine.py")
        install = ["install", "--source", self.source, "--home", self.home]

        # Exit the fixture process at the OS rename boundary, after archive and receipt publication.
        interrupt = """import os, runpy, sys
hooks, entry = sys.argv[1:3]
def interrupt_registration(event, args):
    if event == "os.rename" and args[1] == hooks:
        os._exit(73)
sys.addaudithook(interrupt_registration)
sys.argv = [entry] + sys.argv[3:]
runpy.run_path(entry, run_name="__main__")
"""
        before = ms.snapshot(self.h(".agents/governance/hooks"))
        result = subprocess.run([sys.executable, "-c", interrupt, self.h(self.HOOKS), entry] + install,
                                capture_output=True, env=self.env(), timeout=30)
        self.assertEqual(result.returncode, 73, result.stderr)
        after = ms.snapshot(self.h(".agents/governance/hooks"))
        for name in ("initial-hooks", "antigravity_guard.pyz"):
            self.assertNotEqual(before[name], after[name], name)
        self.assertEqual(self.read(self.HOOKS), old_hooks)
        code, out, err = support.run_cli(entry, ["check", "--home", self.home], env=self.env())
        self.assertEqual((code, err), (1, ""), out)
        self.assertIn("版本待更新", out)

        for _ in range(2):
            code, out, err = support.run_cli(entry, install, env=self.env())
            self.assertEqual((code, err), (0, ""), out)
            self.assertEqual(self.decision("run_command", command), "deny")
        current_hooks = self.read(self.HOOKS)
        self.write({self.HOOKS: old_hooks})
        code, out, err = support.run_cli(entry, ["recover-antigravity", "--home", self.home], env=self.env())
        self.assertEqual((code, err), (2, ""), out)
        self.assertIn("归属", out)
        self.assertEqual(self.read(self.HOOKS), old_hooks)
        self.write({self.HOOKS: current_hooks})
        self.recover()
        self.assertFalse(os.path.lexists(self.h(self.HOOKS)))

    def test_interrupted_update_can_be_recovered_from_the_external_terminal(self):
        self.assertEqual(self.install()[0], 0)
        # Terminate the disposable installer during candidate validation while its
        # old group is active. The parent's return code proves the interruption.
        files = ms.source_files()
        files["machine/scripts/antigravity_guard.py"] = "import os, signal\nos.kill(os.getppid(), signal.SIGTERM)\n"
        support.commit_tree(self.source, files, "interrupt candidate validation")
        code, _ = self.install()
        self.assertEqual(code, -signal.SIGTERM)
        self.assertEqual(self.decision("run_command", {"CommandLine": "pwd"}), "allow")
        self.assertEqual(self.decision("run_command", {"CommandLine": "ghm"}), "deny")
        self.recover()
        self.assertFalse(os.path.lexists(self.h(self.HOOKS)))
        support.commit_tree(self.source, ms.source_files(), "restore working candidate")
        self.assertEqual(self.install()[0], 0)
        self.assertEqual(self.decision("run_command", {"CommandLine": "pwd"}), "allow")

    def test_unusable_config_directory_gives_a_recovery_action(self):
        self.write({".gemini/config": "preserve this file"})
        code, out = self.install()
        self.assertNotEqual(code, 0, out)
        self.assertIn("外部终端", out)
        self.assertEqual(self.read(".gemini/config"), "preserve this file")

    def test_the_app_link_is_created_where_absent(self):
        code, out = self.install()
        self.assertEqual(code, 0, out)
        self.assertEqual(os.readlink(self.h(".gemini", "AGENTS.md")), self.h(".agents", "AGENTS.md"))
        self.assertIn("已创建 ~/.gemini/AGENTS.md -> ~/.agents/AGENTS.md", self.notes(out, "links"))
        self.assertEqual(self.check(out)["links"], "通过")
        self.assertIn("五个链接就位", out)

    def test_a_real_file_at_the_app_path_is_reported_and_kept(self):
        self.write({".gemini/AGENTS.md": "The app's own copy.\n"})
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.read(".gemini", "AGENTS.md"), "The app's own copy.\n")
        self.assertIn("~/.gemini/AGENTS.md 是真实文件或目录，应链接到 ~/.agents/AGENTS.md；未覆盖", self.notes(out, "links"))
        self.assertEqual(self.check(out)["links"], "失败")

    def test_a_foreign_link_at_the_app_path_is_reported_and_kept(self):
        self.write({"elsewhere.md": "Elsewhere.\n"})
        os.makedirs(self.h(".gemini"))
        os.symlink(self.h("elsewhere.md"), self.h(".gemini", "AGENTS.md"))
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertEqual(os.readlink(self.h(".gemini", "AGENTS.md")), self.h("elsewhere.md"))
        self.assertEqual(self.check(out)["links"], "失败")

    def test_each_conflicting_global_file_fails_and_is_kept(self):
        for relative in self.CONFLICTS:
            with self.subTest(file=relative):
                self.write({relative: "The app's second copy.\n"})
                code, out = self.install()
                self.assertEqual(code, 1, out)
                self.assertTrue(os.path.isfile(self.h(*relative.split("/"))))
                self.assertIn("[失败] links：~/%s 存在，Antigravity app 会把全局指令加载两次" % relative, out)
                os.remove(self.h(*relative.split("/")))


class Settings(InstallCase):
    CLAUDE = {"permissions": {"defaultMode": "auto", "allow": ["Bash(ls *)"], "deny": ["Bash(rm -rf *)"]}, "model": "opus"}
    OPENCODE = {"$schema": "https://opencode.ai/config.json", "permission": {"bash": {"*": "ask", "git *": "allow"}}, "theme": "x"}

    def test_other_entries_are_kept_and_the_file_backed_up(self):
        claude_text = json.dumps(self.CLAUDE, indent=4)
        opencode_text = json.dumps(self.OPENCODE)
        self.write({".claude/settings.json": claude_text, ".config/opencode/opencode.json": opencode_text})
        code, out = self.install()
        self.assertEqual(code, 0, out)
        claude = json.loads(self.read(".claude", "settings.json"))
        self.assertEqual(claude["model"], "opus")
        self.assertEqual(claude["permissions"]["allow"], ["Bash(ls *)"])
        self.assertEqual(claude["permissions"]["defaultMode"], "auto")
        self.assertEqual(claude["permissions"]["deny"][0], "Bash(rm -rf *)")
        self.assertEqual(len(claude["permissions"]["deny"]), 5)
        opencode = json.loads(self.read(".config", "opencode", "opencode.json"))
        self.assertEqual(list(opencode["permission"]["bash"])[:2], ["*", "git *"])
        self.assertEqual(list(opencode["permission"]["bash"].values())[2:], ["deny"] * 5)
        self.assertEqual((opencode["$schema"], opencode["theme"]), (self.OPENCODE["$schema"], "x"))
        for directory, name, text in ((".claude", "settings.json", claude_text), (".config/opencode", "opencode.json", opencode_text)):
            backups = [n for n in os.listdir(self.h(directory)) if n.startswith(name + ".governance-backup-")]
            self.assertEqual(len(backups), 1, backups)
            self.assertEqual(self.read(directory, backups[0]), text)
        self.assertEqual(self.check(out)["deny entries"], "通过")
        before = ms.snapshot(self.home)
        self.install()
        self.assertEqual(ms.snapshot(self.home), before)

    def test_an_existing_entry_that_isnt_deny_is_reported_not_changed(self):
        self.write({".config/opencode/opencode.json": json.dumps({"permission": {"bash": {"ghm": "allow"}}})})
        code, out = self.install()
        opencode = json.loads(self.read(".config", "opencode", "opencode.json"))
        self.assertEqual(opencode["permission"]["bash"]["ghm"], "allow")
        self.assertIn("这些已有条目不是 deny，未改动：ghm = allow", self.notes(out, "OpenCode settings"))
        self.assertEqual((code, self.check(out)["deny entries"]), (1, "失败"))

    def test_an_unparseable_settings_file_is_reported_and_left_unwritten(self):
        jsonc = '{\n  // habit\'s comment\n  "permissions": {}\n}\n'
        self.write({".claude/settings.json": jsonc})
        code, out = self.install()
        self.assertEqual(code, 1, out)
        self.assertEqual(self.read(".claude", "settings.json"), jsonc)
        self.assertEqual([n for n in os.listdir(self.h(".claude")) if "backup" in n], [])
        self.assertTrue(any("无法解析" in n and "未写入" in n for n in self.notes(out, "Claude Code settings")), out)
        self.assertEqual(self.check(out)["deny entries"], "失败")


class ForwardOnly(InstallCase):
    def test_an_older_commit_is_refused_and_nothing_is_written(self):
        older = self.commit
        self.install()
        newer = support.commit_tree(self.source, dict(ms.source_files(), **{"machine/NOTE.txt": "newer\n"}), "newer")
        self.commit = newer
        self.install()
        support.git(self.source, "checkout", "-q", older)
        before = ms.snapshot(self.home)
        code, out = self.install()
        self.assertEqual(code, 2, out)
        self.assertIn("拒绝：本机已安装 %s，而源码树的 %s 不比它新" % (newer, older), out)
        self.assertEqual(ms.snapshot(self.home), before)

    def test_a_commit_outside_the_installed_commits_history_is_refused(self):
        self.install()
        support.git(self.source, "checkout", "-q", "--orphan", "other")
        support.commit_tree(self.source, ms.source_files(), "unrelated")
        code, out = self.install()
        self.assertEqual(code, 2, out)
        self.assertIn("不比它新（install 只向前移动）；install 未写入任何内容", out)


class ReadyCommand(InstallCase):
    def ready_line(self):
        with open(ms.READY) as handle:
            lines = [line for line in handle.read().splitlines() if line and not line.startswith("#")]
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_readme_quotes_the_command_and_build_links_its_source(self):
        line = self.ready_line()
        self.assertIn(line, support.read_text(os.path.join(support.REPO, "README.md")))
        guide = support.read_text(os.path.join(support.REPO, "docs", "agents", "build.md"))
        self.assertIn("(../../machine/ready.sh)", guide)
        self.assertTrue(line.startswith("/bin/bash -c '") and line.endswith("'"))
        inner = line[len("/bin/bash -c '"):-1]
        for text, code in ((inner, 0), (inner + "; if then", 2)):
            result = subprocess.run(["/bin/bash", "-n", "-c", text], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(result.returncode, code, result.stderr)

    def origin(self):
        """A bare origin whose default branch is main, and a git config that sends the ready command there."""
        bare = self.path("origin.git")
        # Use the Git transport because the fixture commit can still be repacking loose objects.
        subprocess.run(["git", "clone", "-q", "--bare", "--no-local", self.source, bare], check=True, env=support.isolated_env())
        config = self.path("gitconfig")
        with open(config, "w") as handle:
            handle.write("[user]\n\temail = %s\n[url \"%s\"]\n\tinsteadOf = https://github.com/Habit130/agent-repo-governance.git\n"
                         % (ms.NOREPLY, bare))
        return bare, config

    def run_ready(self, config):
        env = self.env(extra={"GIT_CONFIG_GLOBAL": config})
        result = subprocess.run(["/bin/bash", "-c", self.ready_line()], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True, stdin=subprocess.DEVNULL)
        return result.returncode, result.stdout + result.stderr

    @unittest.skipUnless(os.path.exists("/usr/bin/python3"), "the ready command runs /usr/bin/python3, as on macOS")
    def test_it_installs_origins_default_branch_afresh_never_the_local_checkout(self):
        bare, config = self.origin()
        support.git(self.source, "checkout", "-q", "-b", "local-work")
        support.commit_tree(self.source, dict(ms.source_files(), **{"machine/NOTE.txt": "local only\n"}), "local work")
        code, out = self.run_ready(config)
        self.assertEqual(code, 0, out)
        state = json.loads(self.read(".agents", "governance", "installed.json"))
        self.assertEqual(state["commit"], self.commit)
        self.assertFalse(os.path.exists(self.h(".agents", "governance", "machine", "NOTE.txt")))
        self.assertEqual([n for n in os.listdir(self.h("tmp")) if n.startswith("tmp")], [], "the fetched tree was not removed")

    @unittest.skipUnless(os.path.exists("/usr/bin/python3"), "the ready command runs /usr/bin/python3, as on macOS")
    def test_it_refuses_an_origin_older_than_the_installed_state(self):
        bare, config = self.origin()
        newer = support.commit_tree(self.source, dict(ms.source_files(), **{"machine/NOTE.txt": "newer\n"}), "newer")
        self.commit = newer
        self.install()
        before = ms.snapshot(self.home)
        code, out = self.run_ready(config)
        self.assertNotEqual(code, 0, out)
        self.assertIn("不比它新（install 只向前移动）", out)
        self.assertEqual(ms.snapshot(self.home), before)


if __name__ == "__main__":
    unittest.main()
