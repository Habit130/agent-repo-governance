"""Seam C, the machine check (#44 §9): every item failing on its own, the home unchanged afterwards.

Each case installs into a ready home, plants one fault, and runs the check with the Codex
stand-in replaying real output, so every other item still passes. The check must leave the
home exactly as it found it.
"""

import argparse
import json
import os
import unittest

import credential_plants as plants
import machine_support as ms
import support

ITEMS = ("Codex rules", "Codex skill list", "Codex user-only key", "名称冲突",
         "deny entries", "Antigravity hook", "merge-handoff notify", "links", "managed skills", "identity")


class CheckCase(support.TempDirCase):
    COPIES = None
    INSTALL_EXIT = 0

    def setUp(self):
        super(CheckCase, self).setUp()
        self.source = self.path("source")
        ms.build_source(self.source, self.COPIES)
        self.home = ms.ready_home(self.path("home"))
        env = ms.machine_env(self.home, self.path("install-scratch"), gh_recording=ms.write_gh_recording(self.path("gh-install.json")))
        code, out, err = ms.run_machine(["install", "--source", self.source, "--home", self.home], env)
        self.assertEqual((code, err), (self.INSTALL_EXIT, ""), out)
        self.runs = 0

    def h(self, *parts):
        return os.path.join(self.home, *parts)

    def check(self, codex=("codex-execpolicy.json", "codex-prompt-input-ready.json"), gh=None, absent=False, codex_bin=None):
        """Run the check; return {item: status} and the failing details, asserting the home is unchanged."""
        self.runs += 1
        scratch = self.path("scratch-%d" % self.runs)
        os.makedirs(scratch)
        gh = gh or {}
        recording = ms.write_gh_recording(os.path.join(scratch, "gh.json"), **gh)
        codex_recording = ms.merge_codex_recordings(os.path.join(scratch, "codex.json"), *codex)
        env = ms.machine_env(self.home, scratch, gh_recording=recording, codex_recording=codex_recording)
        before = ms.snapshot(self.home)
        args = ["check", "--home", self.home, "--codex", self.path("absent") if absent else codex_bin or ms.STANDIN_CODEX]
        code, out, err = ms.run_machine(args, env)
        self.assertEqual(err, "", out)
        self.assertEqual(ms.snapshot(self.home), before, "the check changed the home")
        self.assertFalse(ms.ghm_called(scratch), "the check called ghm")
        statuses = ms.statuses(out, "machine check")
        self.assertEqual(sorted(statuses), sorted(ITEMS), out)
        self.assertEqual(code, 1 if "失败" in statuses.values() else 0, out)
        failures = [detail for status, _, detail in ms.lines(out) if status == "失败"]
        self.notes = {}
        for status, subject, detail in ms.lines(out):
            if status == "说明":
                self.notes.setdefault(subject, []).append(detail)
        return statuses, failures

    def assert_only(self, item, statuses, failures, *expected):
        self.assertEqual({k for k, v in statuses.items() if v != "通过"}, {item}, failures)
        self.assertEqual(statuses[item], "失败")
        for text in expected:
            self.assertTrue(any(text in failure for failure in failures), (text, failures))


class CheckDiagnostics(CheckCase):
    """Failed gh and Codex probes through the CLI (miss #253)."""

    def test_missing_codex_path_withholds_a_private_uri_after_a_prefix(self):
        uri = ms.remote_error().splitlines()[-1].removeprefix("remote: ")
        env = ms.machine_env(self.home, self.path("scratch"), gh_recording=ms.write_gh_recording(self.path("gh.json")))
        for prefix in ("1", "-", "+", "."):
            with self.subTest(prefix=prefix):
                env["MACHINE_CODEX"] = prefix + uri
                result = ms.run_machine(["check"], env)
                for item in ("Codex rules", "Codex skill list"):
                    ms.assert_diagnostic(self, result, 0, "[跳过] %s：没有找到 ChatGPT app 自带的 Codex CLI" % item)

    def test_local_skill_names_remain_distinguishable(self):
        state = self.h(".agents", "governance", "installed.json")
        installed = json.loads(support.read_text(state))
        names = ("review#1", "review?draft")
        installed["skills"].update({name: "0" * 64 for name in names})
        support.write_tree(self.home, {
            ".agents/governance/installed.json": json.dumps(installed),
            ".agents/skills/personal#notes/SKILL.md": "---\nname: alpha-check\ndescription: Fixture.\n---\n",
        })
        env = ms.machine_env(self.home, self.path("scratch"), gh_recording=ms.write_gh_recording(self.path("gh.json")))
        result = ms.run_machine(["check"], env)
        for name in names:
            ms.assert_diagnostic(self, result, 1, "[失败] managed skills：%s 不在了" % name)
        ms.assert_diagnostic(self, result, 1, "personal skill ~/.agents/skills/personal#notes 与 machine skill alpha-check 同名")

    def test_probe_and_identity_diagnostics(self):
        identity = "[失败] identity：gh 应以 agent account Habit098 操作"
        rules = "[失败] Codex rules：`ghm pr merge 1`"
        cases = (
            ("identity login", "gh", ["api", "user"], 0, json.dumps({"login": plants.FIELD}), "",
             identity + "，实际：<redacted "),
            ("URL in login", "gh", ["api", "user"], 0, json.dumps({"login": ms.remote_error()}), "", identity),
            ("identity stderr", "gh", ["api", "user"], 1, "", ms.remote_error(), identity),
            ("identity stdout", "gh", ["api", "user"], 0, ms.remote_error(), "", identity),
            ("rules stderr", "codex", ["execpolicy", "check"], 1, "", ms.remote_error(), rules + " 检查失败"),
            ("rules stdout", "codex", ["execpolicy", "check"], 0, ms.remote_error(), "", rules + " 的输出不是预期的 JSON"),
            ("skill list", "codex", ["debug", "prompt-input"], 1, "", ms.remote_error(),
             "[失败] Codex skill list：`codex debug prompt-input` 失败"),
        )
        for label, tool, prefix, code, out, err, expected in cases:
            with self.subTest(route=label):
                gh = ms.write_gh_recording(self.path("gh.json"))
                codex = ms.merge_codex_recordings(self.path("codex.json"), "codex-execpolicy.json", "codex-prompt-input-ready.json")
                ms.replace_response(gh if tool == "gh" else codex, prefix, code, out, err)
                env = ms.machine_env(self.home, self.path(label), gh_recording=gh, codex_recording=codex)
                result = ms.run_machine(["check", "--codex", ms.STANDIN_CODEX], env)
                ms.assert_diagnostic(self, result, 1, expected)

    def test_url_returned_as_the_git_identity(self):
        remote = ms.remote_error().splitlines()[-1].split(" ", 1)[1]
        env = ms.machine_env(self.home, self.path("scratch"), gh_recording=ms.write_gh_recording(self.path("gh.json")))
        network_path = remote.removeprefix("https:")
        cases = (
            ("remote", remote),
            ("embedded authority", '"build(%s)"@example.invalid' % network_path),
            ("embedded query", '"build(//example.invalid/project?ref=%s)"@example.invalid' % ms.DIAGNOSTIC_PLANTS["query"]),
            ("embedded fragment", '"build(//example.invalid/project#%s)"@example.invalid' % ms.DIAGNOSTIC_PLANTS["fragment"]),
        )
        for label, address in cases:
            with self.subTest(route=label):
                support.write_tree(self.home, {".gitconfig": "[user]\n\temail = %s\n" % json.dumps(address)})
                result = ms.run_machine(["check"], env)
                ms.assert_diagnostic(self, result, 1, "[失败] identity：git 的全局 commit 身份应是 " + ms.NOREPLY)

    def test_wrong_git_emails_keep_their_local_part(self):
        env = ms.machine_env(self.home, self.path("scratch"), gh_recording=ms.write_gh_recording(self.path("gh.json")))
        for address in ("build/ci@example.invalid", "build//ci@example.invalid", "build/ci?foo#bar@example.invalid",
                        "build//ci?foo#bar@example.invalid", '"build // ci"@example.invalid', '"QA: who?"@example.invalid',
                        '"//review"@example.invalid'):
            with self.subTest(address=address):
                support.write_tree(self.home, {".gitconfig": "[user]\n\temail = %s\n" % json.dumps(address)})
                result = ms.run_machine(["check"], env)
                ms.assert_diagnostic(self, result, 1, "git 的全局 commit 身份应是 %s，实际：%s" % (ms.NOREPLY, address))


class EveryItem(CheckCase):
    def test_antigravity_drift_is_actionable_without_running_the_installed_guard(self):
        hooks = self.h(".gemini/config/hooks.json")
        with open(hooks) as handle:
            data = json.load(handle)
        data["agent-repo-governance"]["enabled"] = False
        with open(hooks, "w") as handle:
            json.dump(data, handle)
        guard = self.h(".agents/governance/hooks/antigravity_guard.pyz")
        with open(guard, "w") as handle:
            handle.write("raise SystemExit('damaged guard executed')\n")
        statuses, failures = self.check()
        self.assert_only("Antigravity hook", statuses, failures, "登记", "脚本", "手动恢复", "仅移除该组", "重新安装")
        os.unlink(guard)
        os.unlink(hooks)
        statuses, failures = self.check()
        self.assert_only("Antigravity hook", statuses, failures, "登记", "脚本")

    def test_public_subcommands_have_help(self):
        import machine

        parser = machine.build_parser()
        commands, = (a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        descriptions = {a.dest: a.help for a in commands._choices_actions}
        for name in commands.choices:
            with self.subTest(command=name):
                self.assertTrue((descriptions.get(name) or "").strip())
                self.assertNotEqual(descriptions[name], argparse.SUPPRESS)

    def test_generator_reference_is_installed_and_checked_for_drift(self):
        reference = "conditional.md"
        installed = self.h(".agents", "skills", "govern-repository", reference)
        self.assertEqual(support.read_text(installed), support.read_text(os.path.join(ms.GENERATOR, reference)))
        with open(installed, "a") as handle:
            handle.write("changed locally\n")
        statuses, failures = self.check()
        self.assert_only("managed skills", statuses, failures, "govern-repository")

    def test_a_ready_machine_passes_every_item(self):
        statuses, failures = self.check()
        self.assertEqual(set(statuses.values()), {"通过"}, failures)

    def test_codex_writing_its_own_state_leaves_the_home_unchanged(self):
        """Real Codex writes its state into CODEX_HOME as it starts; the check gives it a disposable one."""
        seen = self.path("codex-homes-seen")
        wrapper = self.path("state-writing-codex")
        with open(wrapper, "w") as handle:
            handle.write(
                "#!/bin/bash\n"
                "# Writes what real Codex 0.164 writes at start, then replays the recording.\n"
                "echo \"$CODEX_HOME\" >> '%s'\n"
                "mkdir -p \"$CODEX_HOME/skills/.system/imagegen\" \"$CODEX_HOME/shell_snapshots\"\n"
                "echo id > \"$CODEX_HOME/installation_id\"\n"
                "touch \"$CODEX_HOME/.sandbox_migration\" \"$CODEX_HOME/skills/.system/imagegen/SKILL.md\"\n"
                "exec '%s' \"$@\"\n" % (seen, ms.STANDIN_CODEX)
            )
        os.chmod(wrapper, 0o755)
        statuses, failures = self.check(codex_bin=wrapper)
        self.assertEqual(set(statuses.values()), {"通过"}, failures)
        with open(seen) as handle:
            homes = set(handle.read().split())
        self.assertEqual(len(homes), 6)
        self.assertFalse(any(path.startswith(self.home + os.sep + ".codex") for path in homes), homes)
        self.assertFalse(any(os.path.exists(path) for path in homes), "a disposable CODEX_HOME was left behind")

    def test_codex_absent_skips_both_codex_items_and_reports_the_skip(self):
        statuses, _ = self.check(absent=True)
        self.assertEqual((statuses["Codex rules"], statuses["Codex skill list"]), ("跳过", "跳过"))
        self.assertEqual({k for k, v in statuses.items() if v != "通过"}, {"Codex rules", "Codex skill list"})

    def test_codex_rules(self):
        with open(self.h(".codex", "rules", "governance.rules"), "w"):
            pass
        statuses, failures = self.check(codex=("codex-execpolicy-empty-rules.json", "codex-prompt-input-ready.json"))
        self.assert_only("Codex rules", statuses, failures, "与 install 写入的内容不同", "`ghm pr merge 1` 未被禁止", "`gh secret set TOKEN` 未被禁止")

    def test_codex_skill_list_shortened(self):
        """Codex shortens every description: the machine skill's fails the item, the crowd's are only noted."""
        ms.crowd(self.home, *ms.CROWDS["shortened"])
        statuses, failures = self.check(codex=("codex-execpolicy.json", "codex-prompt-input-shortened.json"))
        self.assert_only("Codex skill list", statuses, failures)
        self.assertEqual(failures, ["超出预算，描述被截短：alpha-check"])
        notes = self.notes["Codex skill list"]
        self.assertEqual(len(notes), 1, notes)
        self.assertTrue(notes[0].startswith("超出预算，描述被截短：personal skill crowd-1、"), notes)
        self.assertIn("personal skill crowd-300", notes[0])
        self.assertTrue(notes[0].endswith("（只报告，不算失败）"), notes)

    def test_codex_skill_list_omitted(self):
        """Codex drops the crowd's tail and empties every description, alpha-check's too: only alpha-check fails."""
        ms.crowd(self.home, *ms.CROWDS["omitted"])
        statuses, failures = self.check(codex=("codex-execpolicy.json", "codex-prompt-input-omitted.json"))
        self.assert_only("Codex skill list", statuses, failures)
        self.assertEqual(failures, ["超出预算，描述被截短：alpha-check"])
        notes = " ".join(self.notes["Codex skill list"])
        self.assertIn("超出预算，被省略：", notes)
        self.assertIn("personal skill crowd-1500", notes)
        self.assertNotIn("crowd", " ".join(failures))

    def test_a_machine_skill_crowded_out_of_codexs_list_by_personal_skills(self):
        ms.crowd(self.home, *ms.CROWDS["crowded-out"])
        statuses, failures = self.check(codex=("codex-execpolicy.json", "codex-prompt-input-crowded-out.json"))
        self.assert_only("Codex skill list", statuses, failures)
        self.assertEqual(failures, ["超出预算，被省略：alpha-check"])
        notes = " ".join(self.notes["Codex skill list"])
        self.assertIn("personal skill aa-crowd-999", notes)

    def test_codex_user_only_key(self):
        """A personal skill missing the key is reported, and the check still passes."""
        support.write_tree(self.h(".agents", "skills"), ms.KEYLESS)
        statuses, failures = self.check(codex=("codex-execpolicy.json", "codex-prompt-input-keyless.json"))
        self.assertEqual(set(statuses.values()), {"通过"}, failures)
        self.assertEqual(self.notes["Codex user-only key"], ["personal skill gamma-solo 缺少 Codex user-only key（只报告，不算失败）"])

    def test_linked_personal_skills_missing_the_key_in_either_root_are_only_reported(self):
        target = self.path("elsewhere")
        support.write_tree(target, ms.KEYLESS)
        os.makedirs(self.h(".codex", "skills"))
        os.symlink(os.path.join(target, "gamma-solo"), self.h(".agents", "skills", "gamma-solo"))
        os.symlink(os.path.join(target, "gamma-solo"), self.h(".codex", "skills", "gamma-linked"))
        statuses, failures = self.check(absent=True)
        self.assertEqual({k for k, v in statuses.items() if v != "通过"}, {"Codex rules", "Codex skill list"}, failures)
        self.assertEqual(self.notes["Codex user-only key"], [
            "personal skill gamma-solo（链接） 缺少 Codex user-only key（只报告，不算失败）",
            "personal skill ~/.codex/skills 里的 gamma-linked（链接） 缺少 Codex user-only key（只报告，不算失败）",
        ])

    def test_a_personal_skill_whose_policy_cant_be_read_is_only_reported(self):
        support.write_tree(self.h(".agents", "skills"), dict(ms.KEYLESS, **{"gamma-solo/agents/openai.yaml": "policy: {allow_implicit_invocation: false}\n"}))
        statuses, failures = self.check(absent=True)
        self.assertEqual({k for k, v in statuses.items() if v == "失败"}, set(), failures)
        self.assertEqual(self.notes["Codex user-only key"],
                         ["personal skill gamma-solo 的 agents/openai.yaml 写法无法确定是否 user-only（只报告，不算失败）"])

    def test_a_personal_skill_sharing_a_machine_skills_name(self):
        support.write_tree(self.h(".agents", "skills"), {"my-alpha/SKILL.md": ms.COPIES["alpha-check"]["SKILL.md"]})
        statuses, failures = self.check()
        self.assert_only("名称冲突", statuses, failures, "personal skill ~/.agents/skills/my-alpha 与 machine skill alpha-check 同名")

    def test_a_machine_skills_name_under_codex_skills(self):
        support.write_tree(self.h(".codex", "skills"), {"beta-flow/%s" % rel: text for rel, text in ms.COPIES["beta-flow"].items()})
        statuses, failures = self.check()
        self.assert_only("名称冲突", statuses, failures, "~/.codex/skills 里有 machine skill 的名称 beta-flow")

    def test_a_missing_claude_code_deny_entry(self):
        path = self.h(".claude", "settings.json")
        data = json.loads(support.read_text(path))
        data["permissions"]["deny"].remove("Bash(gh secret delete *)")
        support.write_tree(self.home, {".claude/settings.json": json.dumps(data)})
        statuses, failures = self.check()
        self.assert_only("deny entries", statuses, failures, "Claude Code 缺少 deny entries：Bash(gh secret delete *)")

    def test_opencode_denying_secret_listing(self):
        path = self.h(".config", "opencode", "opencode.json")
        data = json.loads(support.read_text(path))
        data["permission"]["bash"]["gh secret *"] = "deny"
        support.write_tree(self.home, {".config/opencode/opencode.json": json.dumps(data)})
        statuses, failures = self.check()
        self.assert_only("deny entries", statuses, failures, "OpenCode 也拒绝了 `gh secret list`：gh secret * = deny")

    def test_a_later_opencode_pattern_allowing_ghm_again(self):
        path = self.h(".config", "opencode", "opencode.json")
        data = json.loads(support.read_text(path))
        data["permission"]["bash"]["gh*"] = "allow"
        support.write_tree(self.home, {".config/opencode/opencode.json": json.dumps(data)})
        statuses, failures = self.check()
        self.assert_only("deny entries", statuses, failures, "OpenCode 里后面的条目覆盖了 deny：gh* = allow")

    def test_a_user_invoked_skill_under_codex_skills_missing_the_key(self):
        support.write_tree(self.h(".codex", "skills"), ms.KEYLESS)
        statuses, failures = self.check(absent=True)
        self.assertEqual({k for k, v in statuses.items() if v == "失败"}, set(), failures)
        self.assertEqual(self.notes["Codex user-only key"],
                         ["personal skill ~/.codex/skills 里的 gamma-solo 缺少 Codex user-only key（只报告，不算失败）"])

    def test_a_real_file_in_place_of_a_link(self):
        os.remove(self.h(".config", "opencode", "AGENTS.md"))
        support.write_tree(self.home, {".config/opencode/AGENTS.md": "OpenCode's own copy.\n"})
        statuses, failures = self.check()
        self.assert_only("links", statuses, failures, "~/.config/opencode/AGENTS.md 是真实文件或目录")

    def test_a_present_dsh_agents_md(self):
        support.write_tree(self.home, {".dsh/AGENTS.md": "dsh's copy.\n"})
        statuses, failures = self.check()
        self.assert_only("links", statuses, failures, "~/.dsh/AGENTS.md 存在")

    def test_a_managed_skill_changed_since_the_install(self):
        with open(self.h(".agents", "skills", "beta-flow", "SKILL.md"), "a") as handle:
            handle.write("A local edit.\n")
        statuses, failures = self.check()
        self.assert_only("managed skills", statuses, failures, "beta-flow 与上次 install 写入的内容不同")

    def test_gh_acting_as_another_account(self):
        statuses, failures = self.check(gh={"user": "Habit130"})
        self.assert_only("identity", statuses, failures, "gh 应以 agent account Habit098 操作，实际：Habit130")

    def test_git_committing_as_another_identity(self):
        support.write_tree(self.home, {".gitconfig": "[user]\n\temail = habit@example.com\n"})
        statuses, failures = self.check()
        self.assert_only("identity", statuses, failures, "git 的全局 commit 身份应是 %s，实际：habit@example.com" % ms.NOREPLY)

    def test_ghm_undefined(self):
        support.write_tree(self.home, {".zshrc": "# no ghm here\n"})
        statuses, failures = self.check()
        self.assert_only("identity", statuses, failures, "没有把 ghm 定义为 alias 或 function")


def _beta_flow(codex_yaml):
    """The synthetic copies, with beta-flow's agents/openai.yaml replaced, or dropped when None."""
    copies = {name: dict(files) for name, files in ms.COPIES.items()}
    del copies["beta-flow"]["agents/openai.yaml"]
    if codex_yaml is not None:
        copies["beta-flow"]["agents/openai.yaml"] = codex_yaml
    return copies


class MachineSkillWithoutTheKey(CheckCase):
    """CRIT-2: a user-invoked machine skill that isn't user-only still fails, built so from the source tree."""

    COPIES = _beta_flow(None)
    INSTALL_EXIT = 1

    def test_a_missing_key_fails(self):
        statuses, failures = self.check(absent=True)
        self.assertEqual({k for k, v in statuses.items() if v == "失败"}, {"Codex user-only key"}, failures)
        self.assertEqual(failures, ["machine skill beta-flow 缺少 Codex user-only key"])


class MachineSkillSettingTrue(CheckCase):
    COPIES = _beta_flow("policy:\n  # allow_implicit_invocation: false\n  allow_implicit_invocation: true\n")
    INSTALL_EXIT = 1

    def test_a_policy_that_isnt_user_only_fails(self):
        statuses, failures = self.check(absent=True)
        self.assertEqual({k for k, v in statuses.items() if v == "失败"}, {"Codex user-only key"}, failures)
        self.assertEqual(failures, ["machine skill beta-flow 缺少 Codex user-only key"])


class MachineSkillUnclear(CheckCase):
    COPIES = _beta_flow('"policy":\n  allow_implicit_invocation: false\n"policy":\n  allow_implicit_invocation: true\n')
    INSTALL_EXIT = 1

    def test_an_unclear_policy_fails(self):
        statuses, failures = self.check(absent=True)
        self.assertEqual({k for k, v in statuses.items() if v == "失败"}, {"Codex user-only key"}, failures)
        self.assertEqual(failures, ["machine skill beta-flow 的 agents/openai.yaml 写法无法确定是否 user-only"])


class ModelInvokedMachineSkillUnclear(CheckCase):
    """CRIT-2: a model-invoked machine skill whose policy can't be read is still looked for in Codex's list.

    The key item passes it, since it isn't user-invoked, so only the list catches its omission.
    Its flow mapping sets true, which hides nothing, so the real recordings stay true for it.
    """

    COPIES = dict(ms.COPIES, **{"alpha-check": dict(ms.COPIES["alpha-check"], **{
        "agents/openai.yaml": "policy: {allow_implicit_invocation: true}\n"})})

    def test_its_omission_fails(self):
        ms.crowd(self.home, *ms.CROWDS["crowded-out"])
        statuses, failures = self.check(codex=("codex-execpolicy.json", "codex-prompt-input-crowded-out.json"))
        self.assert_only("Codex skill list", statuses, failures)
        self.assertEqual(failures, ["超出预算，被省略：alpha-check"])

    def test_it_passes_when_listed(self):
        statuses, failures = self.check()
        self.assertEqual(set(statuses.values()), {"通过"}, failures)


class AppGlobalFiles(CheckCase):
    """The Antigravity app's global instruction link and its conflicting global files (#323)."""

    def test_the_app_link_missing(self):
        os.remove(self.h(".gemini", "AGENTS.md"))
        statuses, failures = self.check()
        self.assert_only("links", statuses, failures, "~/.gemini/AGENTS.md 不存在，应链接到 ~/.agents/AGENTS.md")

    def test_a_real_file_in_place_of_the_app_link(self):
        os.remove(self.h(".gemini", "AGENTS.md"))
        support.write_tree(self.home, {".gemini/AGENTS.md": "The app's own copy.\n"})
        statuses, failures = self.check()
        self.assert_only("links", statuses, failures, "~/.gemini/AGENTS.md 是真实文件或目录")

    def test_each_conflicting_global_file_fails(self):
        for relative in (".gemini/GEMINI.md", ".gemini/config/AGENTS.md", ".gemini/config/GEMINI.md"):
            with self.subTest(file=relative):
                support.write_tree(self.home, {relative: "The app's second copy.\n"})
                statuses, failures = self.check()
                self.assert_only("links", statuses, failures, "~/%s 存在，Antigravity app 会把全局指令加载两次" % relative)
                os.remove(self.h(*relative.split("/")))

    def test_rule_files_are_notes_that_never_fail(self):
        support.write_tree(self.home, {
            ".gemini/config/rules/style.md": "---\ntrigger: always_on\n---\nRule.\n",
            ".gemini/config/plugins/tools/rules/extra.md": "Plugin rule.\n",
        })
        statuses, failures = self.check()
        self.assertEqual(set(statuses.values()), {"通过"}, failures)
        self.assertEqual(self.notes["links"], [
            "~/.gemini/config/plugins/tools/rules/extra.md 是 Antigravity app 的 plugin rule，plugin 启用时加载；只报告，不算失败",
            "~/.gemini/config/rules/style.md 是 Antigravity app 的全局 rule，只报告，不算失败",
        ])

    def test_a_personal_manifest_is_a_note_that_never_fails(self):
        support.write_tree(self.home, {".gemini/config/rules.json": "{}\n"})
        statuses, failures = self.check()
        self.assertEqual(set(statuses.values()), {"通过"}, failures)
        self.assertEqual(self.notes["links"], [
            "~/.gemini/config/rules.json 是 Antigravity app 的个人 manifest；本检查不解析它登记的 rule，只报告，不算失败",
        ])

    def test_the_pass_line_counts_five_links(self):
        env = ms.machine_env(self.home, self.path("scratch"), gh_recording=ms.write_gh_recording(self.path("gh.json")))
        code, out, err = ms.run_machine(["check", "--home", self.home, "--codex", ms.STANDIN_CODEX], env)
        links = [d for s, subject, d in ms.lines(out) if subject == "links" and s == "通过"]
        self.assertEqual(links, ["五个链接就位，~/.dsh/AGENTS.md 和 Antigravity app 的其他全局指令文件不存在"], out)

    def test_no_deny_item_for_the_app(self):
        env = ms.machine_env(self.home, self.path("scratch"), gh_recording=ms.write_gh_recording(self.path("gh.json")))
        code, out, err = ms.run_machine(["check", "--home", self.home, "--codex", ms.STANDIN_CODEX], env)
        deny = [d for _, s, d in ms.lines(out) if s == "deny entries"]
        self.assertEqual(deny, ["Claude Code 和 OpenCode 都拒绝 ghm 和 Actions secret 写入，允许 `gh secret list`"], out)


class AppRuleNotesUnderPluginsDirectory(CheckCase):
    """A home whose absolute path has a plugins component still labels a global rule global."""

    def path(self, *parts):
        if parts == ("home",):
            return super(AppRuleNotesUnderPluginsDirectory, self).path("plugins", "home")
        return super(AppRuleNotesUnderPluginsDirectory, self).path(*parts)

    def test_global_rule_is_not_a_plugin_rule(self):
        support.write_tree(self.home, {
            ".gemini/config/rules/style.md": "---\ntrigger: always_on\n---\nRule.\n",
            ".gemini/config/plugins/tools/rules/extra.md": "Plugin rule.\n",
        })
        statuses, failures = self.check()
        self.assertEqual(set(statuses.values()), {"通过"}, failures)
        self.assertEqual(self.notes["links"], [
            "~/.gemini/config/plugins/tools/rules/extra.md 是 Antigravity app 的 plugin rule，plugin 启用时加载；只报告，不算失败",
            "~/.gemini/config/rules/style.md 是 Antigravity app 的全局 rule，只报告，不算失败",
        ])


class AppRuleNotesUnderBracketedHome(CheckCase):
    """A home whose path has square brackets is a literal directory, not a glob pattern."""

    def path(self, *parts):
        if parts == ("home",):
            return super(AppRuleNotesUnderBracketedHome, self).path("reader[1]", "home")
        return super(AppRuleNotesUnderBracketedHome, self).path(*parts)

    def test_global_and_plugin_rules_are_found(self):
        support.write_tree(self.home, {
            ".gemini/config/rules/style.md": "---\ntrigger: always_on\n---\nRule.\n",
            ".gemini/config/plugins/tools/rules/extra.md": "Plugin rule.\n",
        })
        statuses, failures = self.check()
        self.assertEqual(set(statuses.values()), {"通过"}, failures)
        self.assertEqual(len(self.notes["links"]), 2, self.notes)


class CommentedKey(unittest.TestCase):
    """The detector reads the effective key, never a comment (#67's S-1, on the machine's wider surface)."""

    def test_shapes(self):
        from machinelib import skills

        cases = {
            b"policy:\n  allow_implicit_invocation: false\n": skills.FALSE,
            b"policy:\n  # allow_implicit_invocation: false\n  allow_implicit_invocation: true\n": skills.OTHER,
            b"# policy:\n#   allow_implicit_invocation: false\n": skills.ABSENT,
            b"policy:\n  allow_implicit_invocation: true # allow_implicit_invocation: false\n": skills.OTHER,
            b"policy: {allow_implicit_invocation: false}\n": skills.UNCLEAR,
            b"interface:\n  display_name: x\n": skills.ABSENT,
            b"policy:\n  allow_implicit_invocation: \"false\"\n": skills.OTHER,
            b"policy:\n  other: 1\n  nested:\n    allow_implicit_invocation: false\n": skills.UNCLEAR,
        }
        for text, expected in cases.items():
            self.assertEqual(skills.codex_policy(text), expected, text)


if __name__ == "__main__":
    unittest.main()
