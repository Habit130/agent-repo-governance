"""The owner script's probes (#44 §11): the state matches the target, a rerun writes nothing, and the private skip.

`prepare` hands habit the owner-script command for every check, saving its report as the
input `owner_report`; `owner-rerun` hands it over again for the input `owner_rerun`. Run
`live.py probe` once between the two runs: `owner-state` then remembers each ruleset's
`updated_at`, which `owner-rerun` compares after the second run. On a public repository a
first run may report the event policy missing (CRIT-9); habit then sets it once by hand, and
the rerun must find it in place.
"""

import json
import os
import re
import shutil
import subprocess
import time

import target_state
from govlib import owner
from probes import Probe, ProbeError, Result

# The report's items (owner.sh), and the statuses each may end in on a first run.
FIRST_RUN = (
    ("账户", {"通过"}),
    ("副本", {"通过"}),
    ("记录", {"通过"}),
    ("Actions 可运行工作流", {"已就位"}),
    ("Gate 规则集", {"已设置", "已就位"}),
    ("Merge 规则集", {"已设置", "已就位"}),
    ("History 规则集", {"已设置", "已就位"}),
    ("仅 squash 合并", {"已设置", "已就位"}),
    ("合并后删除 head 分支", {"已设置", "已就位"}),
    ("auto-merge 关闭", {"已设置", "已就位"}),
    ("Actions 不能创建或批准 PR", {"已设置", "已就位"}),
)
# By visibility: secret protection and the event policy. A public repository's policy may
# be reported missing when GitHub's API can't create it (CRIT-9), and habit sets it once.
BY_VISIBILITY = {
    "public": (
        ("secret scanning", {"已设置", "已就位"}),
        ("push protection", {"已设置", "已就位"}),
        ("pull_request_target 事件策略", {"已设置", "已就位", "缺失"}),
    ),
    "private": (
        ("secret scanning", {"已跳过"}),
        ("push protection", {"已跳过"}),
        ("pull_request_target 事件策略", {"已跳过"}),
    ),
}
CREDENTIAL = re.compile(r"\b(?:gh[opsur]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")
_LINE = re.compile(r"^\[([^\]]+)\] (.+?)：(.*)$")
RULES_IN_EFFECT = ("deletion", "non_fast_forward", "pull_request", "required_status_checks", "update")


def report_items(text):
    """{subject: (status, detail)} from an owner-script report, and its last line."""
    items = {}
    for line in text.splitlines():
        match = _LINE.match(line)
        if match:
            items.setdefault(match.group(2), (match.group(1), match.group(3)))
    lines = [line for line in text.splitlines() if line.strip()]
    return items, (lines[-1] if lines else "")


def _expected(context):
    return FIRST_RUN + (("%s 的经典分支保护" % context.default_branch, {"已就位", "已移除"}),) + BY_VISIBILITY[context.visibility]


def _report_results(context, text, label, allowed_for):
    items, last = report_items(text)
    results = [Result("the %s prints no credential" % label, not CREDENTIAL.search(text), "checked for gh token shapes")]
    failed = [subject for subject, (status, _) in items.items() if status == "未通过"]
    results.append(Result("the %s has no failed item" % label, not failed, ", ".join(failed) or "none failed"))
    for subject, allowed in _expected(context):
        status, detail = items.get(subject, (None, "not reported"))
        allowed = allowed_for(subject, allowed)
        results.append(Result("the %s reports %s as %s" % (label, subject, " or ".join(sorted(allowed))), status in allowed,
                              "%s：%s" % (status, detail) if status else detail))
    return results, items, last


def owner_report(context):
    results, items, last = _report_results(context, context.input("owner_report"), "first run's report", lambda s, a: a)
    if context.visibility == "private":
        detail = items.get("secret scanning", ("", ""))[1]
        results.append(Result("the private skip says why", "私有仓库" in detail, detail or "no reason given"))
    results.append(Result("the first run's report ends with its write count", last.startswith("写入 "), last))
    return results


RERUN_LAST_LINE = "写入 0 项；全部已就位，本次未改动 GitHub"


def owner_rerun_commands(context):
    return [("owner_rerun", "the owner-script command again, after the first probe run and, if the first run reported "
             "the event policy missing, after habit set it once by hand", owner.command(context.repository))]


def owner_rerun(context):
    def in_place(subject, allowed):
        return {"通过"} if allowed == {"通过"} else (allowed & {"已就位", "已跳过"})

    results, items, last = _report_results(context, context.input("owner_rerun"), "rerun's report", in_place)
    wrote = [subject for subject, (status, _) in items.items() if status in ("已设置", "已移除")]
    results.append(Result("the rerun's report sets and removes nothing", not wrote, ", ".join(wrote) or "nothing written"))
    results.append(Result("the rerun's report writes nothing and finds everything in place", last == RERUN_LAST_LINE, last))
    snapshot = context.recall("rulesets_after_first_run")
    if snapshot is None:
        raise ProbeError("no ruleset snapshot from the first run: run `live.py probe` with owner-state between habit's two runs")
    rerun_at = os.path.getmtime(context.input_path("owner_rerun"))
    results.append(Result("the ruleset snapshot was taken before the rerun", snapshot["taken_at"] < rerun_at,
                          "snapshot %s, rerun report %s" % (_when(snapshot["taken_at"]), _when(rerun_at))))
    now = dict((str(ruleset["id"]), ruleset.get("updated_at")) for ruleset in _rulesets(context))
    before = snapshot["updated_at"]
    results.append(Result("the rerun left every ruleset's updated_at unchanged", now == before,
                          "before %s, after %s" % (json.dumps(before, sort_keys=True), json.dumps(now, sort_keys=True))))
    return results


def _when(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(seconds))


def _rulesets(context):
    listed = context.api("repos/%s/rulesets?includes_parents=false&per_page=100" % context.repository) or []
    return [context.api("repos/%s/rulesets/%s" % (context.repository, item["id"])) for item in listed]


RUBY_FNMATCH = 'STDIN.each_line { |l| p, s = l.chomp("\\n").split("\\t", 2); puts File.fnmatch(p, s, File::FNM_PATHNAME) }'


def _ruby():
    return "/usr/bin/ruby" if os.path.exists("/usr/bin/ruby") else shutil.which("ruby")


def _ruby_fnmatch(pattern, ref):
    """Ruby's own File.fnmatch with FNM_PATHNAME, the reading GitHub documents for ruleset patterns.

    The probe asks Ruby itself rather than share the owner script's port of it, so it judges the
    script's removals independently.
    """
    ruby = _ruby()
    if ruby is None:
        raise ProbeError("no ruby to read ruleset patterns with: macOS ships /usr/bin/ruby")
    result = subprocess.run([ruby, "-e", RUBY_FNMATCH], input="%s\t%s\n" % (pattern, ref), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, universal_newlines=True)
    if result.returncode != 0 or result.stdout.strip() not in ("true", "false"):
        raise ProbeError("ruby couldn't read the pattern %r: %s" % (pattern, " ".join(result.stderr.split())))
    return result.stdout.strip() == "true"


def _applies_to_default_branch(ruleset, branch):
    """Whether a branch ruleset applies to the default branch, its patterns read by Ruby's fnmatch."""
    if ruleset.get("target") != "branch":
        return False
    ref_name = (ruleset.get("conditions") or {}).get("ref_name") or {}

    def hit(pattern):
        if pattern in ("~ALL", "~DEFAULT_BRANCH"):
            return True
        return _ruby_fnmatch(pattern if pattern.startswith("refs/") else "refs/heads/" + pattern, "refs/heads/" + branch)

    return any(hit(p) for p in ref_name.get("include") or []) and not any(hit(p) for p in ref_name.get("exclude") or [])


def owner_state(context):
    rulesets = _rulesets(context)
    if context.recall("rulesets_after_first_run") is None:
        context.remember("rulesets_after_first_run", {
            "taken_at": time.time(),
            "updated_at": dict((str(r["id"]), r.get("updated_at")) for r in rulesets),
        })
    by_name = dict((ruleset.get("name"), ruleset) for ruleset in rulesets)
    results = []
    for name in target_state.RULESET_NAMES:
        body = target_state.target_ruleset(name, context.confirmed["required_checks"])
        actual = by_name.get(name)
        if actual is None:
            results.append(Result("the %s ruleset exists" % name, False, "no ruleset named %s" % name))
            continue
        differences = target_state.ruleset_differences(actual, body)
        shown = "bypass_actors compared" if "bypass_actors" in actual else "bypass_actors hidden from the agent; the owner report compares them"
        results.append(Result("the %s ruleset matches the target" % name, not differences, "; ".join(differences) or shown))
    others = [r for r in rulesets if r.get("name") not in target_state.RULESET_NAMES and _applies_to_default_branch(r, context.default_branch)]
    results.append(Result("no other ruleset applies to %s" % context.default_branch, not others,
                          ", ".join("%s (id %s)" % (r.get("name"), r.get("id")) for r in others) or "none"))
    rules = context.api("repos/%s/rules/branches/%s" % (context.repository, context.default_branch)) or []
    types = sorted(set(rule.get("type") for rule in rules))
    missing = [kind for kind in RULES_IN_EFFECT if kind not in types]
    results.append(Result("Gate's and Merge's rules are in effect on %s" % context.default_branch, not missing,
                          "in effect: %s" % ", ".join(types) + ("; missing: %s" % ", ".join(missing) if missing else "")))
    repo = context.api("repos/%s" % context.repository)
    visible = dict((key, repo[key]) for key in target_state.TARGET_SETTINGS if key in repo)
    if visible:
        wrong = dict((key, value) for key, value in visible.items() if value != target_state.TARGET_SETTINGS[key])
        results.append(Result("the merge settings the agent can read match the target", not wrong,
                              json.dumps(wrong or visible, sort_keys=True)))
    return results


SECRET_COMMAND = (
    "/bin/bash -c '" + owner.MAINTAINER_SHELL.replace("%", "%%") + "r=%s; "
    "echo \"== PATCH repos/$r security_and_analysis\"; "
    "printf %%s \"{\\\"security_and_analysis\\\":{\\\"secret_scanning\\\":{\\\"status\\\":\\\"enabled\\\"},"
    "\\\"secret_scanning_push_protection\\\":{\\\"status\\\":\\\"enabled\\\"}}}\" "
    "| gh api --method PATCH \"repos/$r\" --input - --jq \"{visibility, security_and_analysis}\"; echo \"exit=$?\"; "
    "echo \"== GET repos/$r\"; gh api \"repos/$r\" --jq \"{visibility, security_and_analysis}\"'"
)


def secret_commands(context):
    return [("secret_response", "GitHub's response to enabling secret protection on the private sandbox, as its owner",
             SECRET_COMMAND % context.repository)]


def secret_response(context):
    text = context.input("secret_response")
    sections = re.split(r"(?m)^== (PATCH|GET) .*$", text)
    parts = dict(zip(sections[1::2], sections[2::2]))
    try:
        state = json.loads(parts.get("GET", "").strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise ProbeError("the GET section of secret_response holds no JSON: %s" % context.quote(parts.get("GET", "").strip("\r\n")[:200]))
    analysis = state.get("security_and_analysis") or {}
    enabled = [key for key in ("secret_scanning", "secret_scanning_push_protection")
               if (analysis.get(key) or {}).get("status") == "enabled"]
    patch = parts.get("PATCH", "").strip("\r\n")
    return [
        Result("the private sandbox is private", state.get("visibility") == "private", "visibility: %s" % state.get("visibility")),
        Result("GitHub's response to the secret-protection settings, recorded", bool(patch.strip()),
               context.quote(patch[:400]) if patch.strip() else "no PATCH response"),
        Result("secret scanning and push protection stay off on the private sandbox", not enabled,
               "enabled: %s" % ", ".join(enabled) if enabled else "security_and_analysis: %s" % json.dumps(analysis, sort_keys=True)),
        Result("GitHub's response prints no credential", not CREDENTIAL.search(text), "checked for gh token shapes"),
    ]


def no_commands(context):
    return []


def recovery_commands(context):
    read = "/bin/bash -c '" + owner.MAINTAINER_SHELL + "gh api repos/%s/actions/permissions/workflow'" % context.repository
    return [
        ("owner_recovery_baseline", "capture the baseline after initial owner setup, before changing the approval setting", read),
        ("owner_recovery_before", "habit enables Actions PR approval in sandbox settings, preserving the default workflow permission; then capture", read),
        ("owner_recovery_report", "restore the sandbox with the owner script", owner.command(context.repository)),
        ("owner_recovery_after", "read back both workflow permission fields after repair", read),
        ("owner_recovery_rerun", "repeat the owner script; it must report zero writes", owner.command(context.repository)),
    ]


def recovery(context):
    states = {}
    for name in ("baseline", "before", "after"):
        try:
            value = json.loads(context.input("owner_recovery_" + name))
        except ValueError:
            raise ProbeError("owner recovery %s is not a JSON permission read-back" % name)
        if not isinstance(value, dict) or value.get("default_workflow_permissions") not in ("read", "write") or \
                type(value.get("can_approve_pull_request_reviews")) is not bool:
            raise ProbeError("owner recovery %s has unreadable workflow permissions" % name)
        states[name] = value
    baseline, before, after = (states[name] for name in ("baseline", "before", "after"))
    report = context.input("owner_recovery_report")
    items, last = report_items(report)
    rerun = context.input("owner_recovery_rerun")
    repeated, repeated_last = report_items(rerun)
    return [
        Result("owner recovery starts from disabled approval and exercises enabled approval",
               baseline["can_approve_pull_request_reviews"] is False and before["can_approve_pull_request_reviews"] is True,
               "baseline and before read-backs"),
        Result("owner recovery preserves the original default workflow permission",
               baseline["default_workflow_permissions"] == before["default_workflow_permissions"] == after["default_workflow_permissions"],
               "baseline=%s, before=%s, after=%s" % tuple(states[n]["default_workflow_permissions"] for n in ("baseline", "before", "after"))),
        Result("owner recovery disables approval in the actual read-back",
               after["can_approve_pull_request_reviews"] is False, "after repair"),
        Result("owner recovery reports a successful approval repair",
               items.get("Actions 不能创建或批准 PR", (None,))[0] == "已设置"
               and not any(status == "未通过" for status, _ in items.values()) and last.startswith("写入 "), last),
        Result("owner recovery repeat writes nothing", repeated_last == RERUN_LAST_LINE
               and not any(status in ("未通过", "已设置", "已移除") for status, _ in repeated.values()), repeated_last),
    ]


PROBES = (
    Probe("owner-report", ("public", "private"), no_commands, owner_report),
    Probe("owner-state", ("public", "private"), no_commands, owner_state),
    Probe("owner-rerun", ("public", "private"), owner_rerun_commands, owner_rerun),
    Probe("owner-recovery", ("public", "private"), recovery_commands, recovery),
    Probe("owner-private-secret", ("private",), secret_commands, secret_response),
)
