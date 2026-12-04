"""The machine check (#44 §9, #26): read-only, one Chinese line per item.

Codex items need the CLI bundled in the ChatGPT app; when it is absent they are skipped,
and the skip is reported. `codex debug prompt-input` prints no warning when the skill list
overflows its budget: Codex shortens descriptions and drops entries silently. So the budget
item compares the listed entries, by name, with the skills Codex would list from the home's
skill roots: a missing one is omitted, and a description cut short is shortened. A machine
skill whose user-only key can't be read is looked for too, so its omission still fails; a
personal one is left out rather than reported on a guess.

Only machine skills fail the Codex items (#44 §9, changed by #70). A machine skill is a
directory in `~/.agents/skills` named in the machine skill set; every other skill there, and
every skill in `~/.codex/skills`, is personal. A personal skill's omitted entry, shortened
description or missing user-only key is reported, before the item's own line, and never
fails the item or the check.
"""

import json
import os
import re

from machinelib import AGENT, CODEX_APP, GENERATOR, antigravity, home as homes, rules, skills, state as states

CODEX_ITEMS = ("Codex rules", "Codex skill list")
ITEMS = CODEX_ITEMS + (
    "Codex user-only key",
    "名称冲突",
    "deny entries",
    "links",
    "managed skills",
    "identity",
)

_ENTRY = re.compile(r"^- ([^:\s][^:]*):(.*)\(file: ([^)]*)\)\s*$")


def codex_path(codex):
    """The Codex CLI to use, or None when it is absent."""
    path = codex or CODEX_APP
    return path if os.path.isfile(path) and os.access(path, os.X_OK) else None


def listed_skills(prompt_input):
    """{name: description} from `codex debug prompt-input`'s skills section; None when it has none."""
    data = json.loads(prompt_input)
    texts = []

    def walk(node):
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str) and "<skills_instructions>" in node:
            texts.append(node)

    walk(data)
    if not texts:
        return None
    found = {}
    for text in texts:
        section = text.split("### Available skills", 1)[-1].split("</skills_instructions>", 1)[0]
        for line in section.split("\n"):
            match = _ENTRY.match(line)
            if match:
                found.setdefault(match.group(1).strip(), []).append(match.group(2).strip())
    return found


def _normal(text):
    return " ".join(text.split())


def codex_skills(home, machine_names):
    """[(skill, whether it is a machine skill)] from ~/.agents/skills and ~/.codex/skills."""
    found = []
    for root in (home.skills, os.path.join(home.codex, "skills")):
        for skill in skills.skills_in(root):
            found.append((skill, root == home.skills and skill.dir_name in machine_names))
    return found


def _personal(home, skill):
    """How a personal skill is named in a report line: its root when that is ~/.codex/skills, and a link."""
    where = "" if skill.root == home.skills else "%s 里的 " % home.show(skill.root)
    return "personal skill %s%s%s" % (where, homes.withhold_url(skill.dir_name), "（链接）" if skill.linked else "")


def budget_problems(home, codex, machine_names):
    """(failures, notes): a machine skill's omitted or shortened entry fails, a personal skill's is noted."""
    code, out, _ = home.run_codex(codex, ["debug", "prompt-input", "x"])
    if code != 0:
        return ["`codex debug prompt-input` 失败"], []
    try:
        listed = listed_skills(out)
    except ValueError:
        return ["`codex debug prompt-input` 的输出不是 JSON"], []
    if listed is None:
        return ["`codex debug prompt-input` 的输出里没有 skill 列表"], []
    found = {True: ([], []), False: ([], [])}
    for skill, machine in codex_skills(home, machine_names):
        if not skill.listed_by_codex or skill.policy == skills.UNCLEAR and not machine:
            continue
        omitted, shortened = found[machine]
        name = homes.withhold_url(skill.name) if machine else _personal(home, skill)
        if skill.name not in listed:
            omitted.append(name)
            continue
        full = _normal(skill.meta.get("description", ""))
        shown = _normal(listed[skill.name][0])
        if full and shown != full and (not shown or full.startswith(shown)):
            shortened.append(name)
    lines = {}
    for machine, (omitted, shortened) in found.items():
        lines[machine] = []
        if omitted:
            lines[machine].append("超出预算，被省略：%s" % "、".join(sorted(set(omitted))))
        if shortened:
            lines[machine].append("超出预算，描述被截短：%s" % "、".join(sorted(set(shortened))))
    return lines[True], ["%s（只报告，不算失败）" % line for line in lines[False]]


def _key_problems(home, machine_names):
    """(failures, notes): a user-invoked machine skill that isn't user-only fails, a personal one is noted."""
    failures, notes = [], []
    for skill, machine in codex_skills(home, machine_names):
        if not skill.user_invoked or skill.policy == skills.FALSE:
            continue
        if skill.policy == skills.UNCLEAR:
            problem = " 的 %s 写法无法确定是否 user-only" % skills.CODEX_FILE
        else:
            problem = " 缺少 Codex user-only key"
        if machine:
            failures.append("machine skill %s%s" % (homes.withhold_url(skill.dir_name), problem))
        else:
            notes.append("%s%s（只报告，不算失败）" % (_personal(home, skill), problem))
    return failures, notes


def _collision_problems(home, machine_names):
    problems = []

    def report_collision(skill):
        path = os.path.join(home.show(skill.root), homes.withhold_url(skill.dir_name))
        problems.append("personal skill %s 与 machine skill %s 同名" % (path, homes.withhold_url(skill.name)))

    for skill in skills.skills_in(home.skills):
        if skill.dir_name not in machine_names and skill.name in machine_names:
            report_collision(skill)
    for root in home.personal_roots():
        for skill in skills.skills_in(root):
            if skill.name in machine_names or skill.dir_name in machine_names:
                report_collision(skill)
    codex_root = os.path.join(home.codex, "skills")
    for skill in skills.skills_in(codex_root):
        if skill.name in machine_names or skill.dir_name in machine_names:
            problems.append("%s 里有 machine skill 的名称 %s，Codex 会列出两次" % (home.show(codex_root), homes.withhold_url(skill.name)))
    return problems


def _deny_problems(home):
    problems = []
    for harness, path in (("Claude Code", home.claude_settings), ("OpenCode", home.opencode_settings)):
        try:
            data = rules.read_json(path)
        except rules.SettingsError as error:
            problems.append("%s 的 %s %s" % (harness, home.show(path), error))
            continue
        if data is None:
            problems.append("%s 的 %s 不存在" % (harness, home.show(path)))
            continue
        try:
            missing, conflicting = rules.missing_entries(harness, data)
        except rules.SettingsError as error:
            problems.append("%s 的 %s：%s" % (harness, home.show(path), error))
            continue
        if missing:
            problems.append("%s 缺少 deny entries：%s" % (harness, "、".join(missing)))
        if conflicting:
            problems.append("%s 的这些条目不是 deny：%s" % (harness, "、".join(conflicting)))
        overridden = rules.deny_overridden(harness, data)
        if overridden:
            problems.append("%s 里后面的条目覆盖了 deny：%s" % (harness, "、".join(overridden)))
        denied = rules.listing_denied(harness, data)
        if denied:
            problems.append("%s 也拒绝了 `gh secret list`：%s" % (harness, "、".join(denied)))
    return problems


def link_problem(home, path, target):
    """Why a link isn't in place, or None."""
    if not os.path.lexists(path):
        return "%s 不存在，应链接到 %s" % (home.show(path), home.show(target))
    if not os.path.islink(path):
        return "%s 是真实文件或目录，应链接到 %s" % (home.show(path), home.show(target))
    if os.path.realpath(path) != os.path.realpath(target):
        return "%s 指向 %s，应指向 %s" % (home.show(path), os.readlink(path), home.show(target))
    if not os.path.exists(target):
        return "%s 指向的 %s 不存在" % (home.show(path), home.show(target))
    return None


def _link_problems(home):
    problems = []
    if not os.path.isfile(home.agents_md) or os.path.islink(home.agents_md):
        problems.append("%s 应是真实文件" % home.show(home.agents_md))
    for path, target in home.links():
        problem = link_problem(home, path, target)
        if problem:
            problems.append(problem)
    if os.path.lexists(home.dsh_agents_md):
        problems.append("%s 存在，dsh 会把全局指令加载两次" % home.show(home.dsh_agents_md))
    for path in home.app_conflicts():
        if os.path.lexists(path):
            problems.append("%s 存在，Antigravity app 会把全局指令加载两次" % home.show(path))
    return problems


def _app_rule_notes(home):
    notes = []
    plugins = os.path.join(home.gemini, "config", "plugins") + os.sep
    for path in home.app_rule_files():
        if path.startswith(plugins):
            notes.append("%s 是 Antigravity app 的 plugin rule，plugin 启用时加载；只报告，不算失败" % home.show(path))
        else:
            notes.append("%s 是 Antigravity app 的全局 rule，只报告，不算失败" % home.show(path))
    manifest = os.path.join(home.gemini, "config", "rules.json")
    if os.path.isfile(manifest):
        notes.append("%s 是 Antigravity app 的个人 manifest；本检查不解析它登记的 rule，只报告，不算失败" % home.show(manifest))
    return notes


def _managed_problems(home):
    try:
        installed = states.load(home)
    except states.StateError as error:
        return [str(error)]
    if installed is None:
        return ["没有 installed state，本机还没有 install"]
    problems = []
    for name, expected in sorted(installed["skills"].items()):
        actual = skills.disk_hash(os.path.join(home.skills, name))
        if actual is None:
            problems.append("%s 不在了" % homes.withhold_url(name))
        elif actual != expected:
            problems.append("%s 与上次 install 写入的内容不同" % homes.withhold_url(name))
    return problems


def _identity_problems(home):
    problems = []
    code, out, _ = home.run(["gh", "api", "user"])
    login = user_id = None
    if code == 0:
        try:
            user = json.loads(out)
            login, user_id = user.get("login"), user.get("id")
        except ValueError:
            pass
    if login != AGENT:
        problems.append("gh 应以 agent account %s 操作，实际：%s" % (AGENT, homes.withhold_url(login or "未知")))
    code, out, _ = home.run(["git", "config", "--global", "--get", "user.email"])
    email = out.strip() if code == 0 else ""
    expected = "%s+%s@users.noreply.github.com" % (user_id, AGENT) if user_id else None
    if not expected or email != expected:
        shown_expected = homes.withhold_url(expected or "agent account 的 noreply 地址")
        shown_email = homes.shown_git_email(email or "未设置")
        problems.append("git 的全局 commit 身份应是 %s，实际：%s"
                        % (shown_expected, shown_email))
    shell = home.env.get("SHELL") or "/bin/zsh"
    # An interactive login shell reads the ghm definition, an alias or a function (#19); the
    # shell names its kind without calling it. No history file and no macOS Terminal session
    # file, so the check writes nothing.
    probe = "whence -w ghm" if os.path.basename(shell) == "zsh" else "type -t ghm"
    code, out, _ = home.run(
        [shell, "-l", "-i", "-c", "unset HISTFILE; " + probe], timeout=30, extra_env={"SHELL_SESSIONS_DISABLE": "1"}
    )
    kind = out.strip().split()[-1] if code == 0 and out.strip() else ""
    if kind not in ("alias", "function"):
        problems.append("交互式登录 shell（%s）里没有把 ghm 定义为 alias 或 function" % shell)
    return problems


def run(home, codex=None, machine_names=None):
    """The check's report. machine_names defaults to the managed skills in the installed state."""
    report = homes.Report("machine check")
    if machine_names is None:
        try:
            installed = states.load(home)
        except states.StateError:
            installed = None
        machine_names = set(installed["skills"]) if installed else set()
    machine_names = set(machine_names) | {GENERATOR}
    found = codex_path(codex)

    def add(item, problems, passed, notes=()):
        for note in notes:
            report.add(homes.NOTE, item, note)
        if problems:
            for problem in problems:
                report.add(homes.FAIL, item, problem)
        else:
            report.add(homes.PASS, item, passed)

    if found is None:
        for item in CODEX_ITEMS:
            report.add(homes.SKIP, item, "没有找到 ChatGPT app 自带的 Codex CLI（%s）" % (codex or CODEX_APP))
    else:
        rule_problems = []
        if not os.path.isfile(home.codex_rules):
            rule_problems.append("%s 不存在" % home.show(home.codex_rules))
        else:
            with open(home.codex_rules, encoding="utf-8") as handle:
                if handle.read() != rules.CODEX_RULES:
                    rule_problems.append("%s 与 install 写入的内容不同" % home.show(home.codex_rules))
            rule_problems.extend(rules.check_codex_rules(home, found))
        add("Codex rules", rule_problems, "`codex execpolicy check` 禁止 ghm 和 Actions secret 写入，允许 `gh secret list`")
        failures, notes = budget_problems(home, found, machine_names)
        add("Codex skill list", failures, "`codex debug prompt-input` 列出了全部 machine skill，没有省略或截短", notes)
    failures, notes = _key_problems(home, machine_names)
    add("Codex user-only key", failures, "每个 user-invoked machine skill 都有 Codex user-only key", notes)
    add("名称冲突", _collision_problems(home, machine_names), "没有 personal skill 与 machine skill 同名，~/.codex/skills/ 里也没有")
    add("deny entries", _deny_problems(home), "Claude Code 和 OpenCode 都拒绝 ghm 和 Actions secret 写入，允许 `gh secret list`")
    add("Antigravity hook", antigravity.problems(home),
        "登记、恢复记录、脚本内容和 Python 运行时检查通过；桌面 app 实际加载情况需单独验证")
    add("links", _link_problems(home), "五个链接就位，~/.dsh/AGENTS.md 和 Antigravity app 的其他全局指令文件不存在",
        _app_rule_notes(home))
    add("managed skills", _managed_problems(home), "managed skills 与 installed state 一致")
    add("identity", _identity_problems(home), "gh 和 git 都是 agent account %s，ghm 已定义" % AGENT)
    return report
