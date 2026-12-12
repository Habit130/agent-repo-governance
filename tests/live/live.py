#!/usr/bin/env python3
"""The live-check runner (#44 §11, §12): real GitHub, in the sandbox repositories only.

  sandbox-command  print habit's one line that creates both sandboxes and invites the agent account
  seed             as the agent: accept a sandbox's invitation, and seed its empty default branch
  prepare          steps 1 to 4: render this checkout's PR head into a fresh sandbox branch, open the
                   sandbox PR, and hand habit the pinned merge command, the owner-script command
                   and each probe's commands
  probe            step 5: run the named probes and post their results on this repository's PR
  reset            a version's cut: open the sandbox PR that returns a sandbox to its seed, and hand
                   habit the pinned merge and the Gate ruleset's disabling
  end-to-end       a version's cut: check the reset landed, build the head's generator as a
                   session-only plugin beside a fresh clone, and hand habit the line that starts
                   Claude Code there
  reuse            read-only: print the JSON verdict on whether a head may cite an earlier commit's
                   results, from the files changed between them: a version's cut by default, or an
                   ordinary (non-cut) PR's live checks with --ordinary

The version cut is the highest released one in the store, the generator's at the head for
`end-to-end`; both name it and its review bots. From version 9 the supported bots are optional
extras, so zero enabled bots needs no bot step from either.

Execution runs it as the agent account. habit runs only the printed steps: each command is one
line with Claude Code's `!` prefix, except `end-to-end`'s start line, which habit runs in a
terminal of their own, and `reset`'s step in the browser. Probes plug in under `tests/live/probes/` (that package's
docstring gives their shape). Nothing here deletes a sandbox, force-pushes or writes outside
the two sandboxes and this repository's PR; results carry probe output only, never a credential.
"""

import argparse
import collections
import datetime
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
SCRIPTS = os.path.join(REPO, "generator", "govern-repository", "scripts")
for _path in (HERE, os.path.join(REPO, "tests"), SCRIPTS, os.path.join(REPO, "machine", "scripts")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import probes  # noqa: E402
from govlib import owner, store, storedform  # noqa: E402
from machinelib import AGENT, MAINTAINER, SANDBOXES  # noqa: E402

THIS_REPOSITORY = "Habit130/agent-repo-governance"
SEED = os.path.join(REPO, "tests", "fixtures", "repositories", "sandbox")
STORE = os.path.join(REPO, "generator", "govern-repository", "store")
GOVERN = os.path.join(SCRIPTS, "govern.py")
VERSION = 2
# The probes that need version 3's draft, and its enabled review bots there, in order (#135, #148).
VERSION_3_PROBES = ("merge-watch-cancelled", "merge-watch-v3-clean", "merge-watch-v3-waived", "merge-watch-v3-miss")
VERSION_4_PROBES = ("merge-watch-v4-high", "merge-watch-v4-medium", "merge-watch-v4-miss")
VERSION_9_PROBES = ("merge-watch-v9-high", "merge-watch-v9-medium", "merge-watch-v9-miss")
VERSION_10_PROBES = ("merge-watch-v10-high", "merge-watch-v10-medium", "merge-watch-v10-miss")
V3_REVIEW_BOTS = ["codex", "copilot"]
# From version 9 the manifest's supported review bots are optional extras: an empty enabled list
# is valid, and no cut step requires or requests one. Below it, the bots the manifest names are
# the cut's steps.
OPTIONAL_BOTS_VERSION = 9
# Probes whose legitimate merges move the default branch the gate probes require unchanged.
MERGING_PROBES = ("merge-watch-clean", "merge-watch-v3-clean", "merge-watch-v3-waived", "merge-watch-v3-miss") + VERSION_4_PROBES + VERSION_9_PROBES + VERSION_10_PROBES
# What the cut's review bots are called, and the request habit makes for each in the end-to-end run.
REVIEW_BOT_NAMES = {"codex": "the Codex review bot", "copilot": "Copilot code review"}
REVIEW_BOT_REQUESTS = {"codex": "a Codex review bot request it hands you",
                       "copilot": "a Copilot request you make in the browser at the Lite effort"}
# Step 4 hands habit the owner-script command in every check; its report is this input.
OWNER_REPORT = "owner_report"


class RunnerError(Exception):
    """The runner stops; the message says why."""


def seed_fixture():
    with open(os.path.join(SEED, "fixture.json")) as handle:
        return json.load(handle)


def sandbox_name(visibility):
    name = seed_fixture()["repositories"][visibility]
    if name not in SANDBOXES:
        raise RunnerError("the seed names %s, which isn't one of machinelib's sandboxes" % name)
    return name


def run(args, cwd=None, stdin=None, check=True):
    result = subprocess.run(args, cwd=cwd, input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True)
    if check and result.returncode != 0:
        raise RunnerError("`%s` failed: %s" % (" ".join(args[:4]), " ".join(result.stderr.split())))
    return result


def gh_json(args):
    out = run(["gh"] + list(args)).stdout
    return json.loads(out) if out.strip() else None


# The runner's own sandbox heads: `prepare`'s branch and `reset`'s branch below. Gate-probe
# (`live/gate-<n>-<stamp>-...`) and adoption PRs are designed never to merge here, so they are
# not conflicts; matching by head ref, not title, keeps them from matching.
LIVE_CHECK_BRANCH = re.compile(r"^live/[0-9a-f]{12}-[0-9]{14}$")
RESET_BRANCH = re.compile(r"^reset/seed-[0-9]{14}$")


def check_sandbox_conflicts(repository, expected_default_branch=None):
    """The stateless shared-sandbox pre-check: read-only, before any branch, push or sandbox PR.

    Refuses, naming each conflict found, while the sandbox holds an active unmerged live-check
    or reset PR; when an expected default branch is given (`reset`), also while it names
    another branch. No lock file, state database or GitHub write is made, and an unreadable
    listing fails closed.
    """
    unreadable = ("%s's open PRs couldn't be read, so the shared sandbox conflict pre-check "
                  "fails closed" % repository)
    pulls = gh_json(["api", "repos/%s/pulls?state=open&per_page=100" % repository])
    if not isinstance(pulls, list):
        raise RunnerError(unreadable)
    conflicts = []
    for pull in pulls:
        head = pull.get("head") if isinstance(pull, dict) else None
        ref = head.get("ref") if isinstance(head, dict) else None
        if not isinstance(pull, dict) or pull.get("number") is None or not pull.get("html_url") \
                or not isinstance(ref, str):
            raise RunnerError(unreadable)
        if LIVE_CHECK_BRANCH.match(ref) or RESET_BRANCH.match(ref):
            conflicts.append("%s#%s (%s)" % (repository, pull["number"], pull["html_url"]))
    if conflicts:
        raise RunnerError("%s has active unmerged PR %s: merge or close it before using the "
                          "shared sandbox" % (repository, ", ".join(conflicts)))
    if expected_default_branch is not None:
        info = gh_json(["api", "repos/%s" % repository]) or {}
        actual = info.get("default_branch") if isinstance(info, dict) else None
        if actual != expected_default_branch:
            raise RunnerError("%s's default branch is %s, not the seed's %s: conflicting sandbox "
                              "state, refusing before any write"
                              % (repository, actual or "missing", expected_default_branch))


# habit's command that creates the sandboxes.


def sandbox_command():
    """habit's one line: create each sandbox unless it exists, then invite the agent account.

    A personal repository has one collaborator level, which can push, so the invitation names
    no permission; GitHub reads `permission` only on organization-owned repositories. Each
    variable next to Chinese text is braced: macOS's bash 3.2 in a UTF-8 locale otherwise reads
    the next character's first byte into the name.
    """
    specs = " ".join("%s:%s" % (sandbox_name(v).split("/")[1], v) for v in ("public", "private"))
    return (
        "/bin/bash -c '" + owner.MAINTAINER_SHELL + "s=0; for spec in " + specs + "; do "
        "n=\"" + MAINTAINER + "/${spec%%:*}\"; v=\"${spec##*:}\"; "
        "if gh repo view \"$n\" --json nameWithOwner >/dev/null 2>&1; then echo \"已存在：${n}，未重新创建\"; "
        "elif gh repo create \"$n\" \"--$v\" --description \"Sandbox for agent-repo-governance live checks; not a governed repository.\" >/dev/null; "
        "then echo \"已创建：${n}（${v}）\"; else echo \"创建失败：${n}\"; s=1; continue; fi; "
        "if gh api --method PUT \"repos/$n/collaborators/" + AGENT + "\" >/dev/null; "
        "then echo \"已邀请：" + AGENT + " 以 write 权限加入 ${n}（已是协作者时无需再接受）\"; else echo \"邀请失败：${n}\"; s=1; fi; "
        "done; exit $s'"
    )


def cmd_sandbox_command(args):
    print(sandbox_command())
    return 0


# Seeding, as the agent account.


def accept_invitation(repository):
    invitations = gh_json(["api", "user/repository_invitations"]) or []
    for invitation in invitations:
        if (invitation.get("repository") or {}).get("full_name", "").lower() == repository.lower():
            run(["gh", "api", "--method", "PATCH", "user/repository_invitations/%s" % invitation["id"]])
            return "accepted the invitation to %s" % repository
    repo = run(["gh", "api", "repos/%s" % repository], check=False)
    if repo.returncode == 0 and (json.loads(repo.stdout).get("permissions") or {}).get("push"):
        return "already a write collaborator on %s" % repository
    raise RunnerError("%s has sent no invitation the agent account can see: habit runs `live.py sandbox-command`'s line first" % repository)


def cmd_seed(args):
    repository = sandbox_name(args.sandbox)
    print(accept_invitation(repository))
    branches = gh_json(["api", "repos/%s/branches" % repository]) or []
    if branches:
        print("%s already has branches (%s); seeding only ever writes an empty repository"
              % (repository, ", ".join(b["name"] for b in branches)))
        return 0
    root = tempfile.mkdtemp(prefix="sandbox-seed-")
    try:
        tree = os.path.join(root, "tree")
        os.makedirs(tree)
        storedform.materialize(os.path.join(SEED, "repo"), tree)
        branch = seed_fixture()["default_branch"]
        run(["git", "init", "-q", "-b", branch], cwd=tree)
        run(["git", "add", "-A"], cwd=tree)
        run(["git", "commit", "-q", "-m", "Seed the sandbox from agent-repo-governance's fixture"], cwd=tree)
        run(["git", "push", "-q", "https://github.com/%s.git" % repository, "HEAD:refs/heads/%s" % branch], cwd=tree)
        head = run(["git", "rev-parse", "HEAD"], cwd=tree).stdout.strip()
    finally:
        shutil.rmtree(root, True)
    print("seeded %s's %s at %s" % (repository, branch, head))
    return 0


# Steps 1 to 4.


def pr_head(number):
    return gh_json(["pr", "view", str(number), "--repo", THIS_REPOSITORY, "--json", "headRefOid,state"])


def check_directory(directory, sandbox):
    path = os.path.realpath(directory or tempfile.mkdtemp(prefix="live-check-%s-" % sandbox))
    os.makedirs(path, exist_ok=True)
    return path


def chosen_probes(names, sandbox):
    known = probes.registered()
    unknown = [name for name in names if name not in known]
    if unknown:
        raise RunnerError("unknown probes: %s (known: %s)" % (", ".join(unknown), ", ".join(known)))
    wrong = [name for name in names if sandbox not in known[name].sandboxes]
    if wrong:
        raise RunnerError("these probes don't run in the %s sandbox: %s" % (sandbox, ", ".join(wrong)))
    gates = [name for name in names if name.startswith("gate-")]
    merging = [name for name in names if name in MERGING_PROBES]
    if gates and merging:
        raise RunnerError("gate probes (%s) are incompatible with %s: its legitimate merge moves "
                          "the default branch that the gate check requires unchanged; prepare separate checks"
                          % (", ".join(gates), ", ".join(merging)))
    return [known[name] for name in names]


def context(state, directory):
    fixture = seed_fixture()
    version = state.get("version") or model_version(state.get("probes") or [])
    confirmed = confirmed_values(version, fixture)
    return probes.Context(state["sandbox"], state["visibility"], fixture["default_branch"], confirmed,
                          state["commit"], state.get("sandbox_pr"), directory, version=version)


def model_version(names, chosen=None):
    """The version a check renders: the probes' own, or a later one the check chose, such as an unpublished draft."""
    needed = (10 if any(name in VERSION_10_PROBES for name in names) else
              9 if any(name in VERSION_9_PROBES for name in names) else
              4 if any(name in VERSION_4_PROBES for name in names) else
              3 if any(name in VERSION_3_PROBES for name in names) else VERSION)
    if chosen is None:
        return needed
    if chosen < needed:
        raise RunnerError("--version %d is below version %d, which these probes need" % (chosen, needed))
    return chosen


def confirmed_values(version, fixture):
    """The sandbox's confirmed values for a version: the seed's, plus version 3's enabled review
    bots through version 8, and version 9's empty default (the supported bots stay optional)."""
    confirmed = dict(fixture["confirmed"])
    if version >= OPTIONAL_BOTS_VERSION:
        confirmed["review_bots"] = []
    elif version >= 3:
        confirmed["review_bots"] = list(V3_REVIEW_BOTS)
    return confirmed


def cmd_prepare(args):
    chosen = chosen_probes(args.probe, args.sandbox)
    version = model_version(args.probe, args.version)
    cancelled_setup = None
    repository, fixture = sandbox_name(args.sandbox), seed_fixture()
    check_sandbox_conflicts(repository)
    commit = run(["git", "-C", REPO, "rev-parse", "HEAD"]).stdout.strip()
    if run(["git", "-C", REPO, "status", "--porcelain"]).stdout.strip():
        raise RunnerError("this checkout has uncommitted changes, so a result couldn't name the commit it ran on")
    pull = pr_head(args.pr)
    if pull["headRefOid"] != commit:
        raise RunnerError("PR #%s's head is %s, not this checkout's %s: push first" % (args.pr, pull["headRefOid"][:12], commit[:12]))
    directory = check_directory(args.directory, args.sandbox)
    if "merge-watch-cancelled" in args.probe:
        from probes import cancelled_run
        cancelled_run.preflight(probes.Context(repository, args.sandbox, fixture["default_branch"],
                                               fixture["confirmed"], commit, None, directory))
    work = tempfile.mkdtemp(prefix="live-render-")
    try:
        clone = os.path.join(work, "sandbox")
        run(["git", "clone", "-q", "https://github.com/%s.git" % repository, clone])
        default_branch = run(["git", "-C", clone, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"]).stdout.strip().split("/", 1)[1]
        if default_branch != fixture["default_branch"]:
            raise RunnerError("%s's default branch is %s, not the seed's %s" % (repository, default_branch, fixture["default_branch"]))
        stamp = datetime.datetime.utcnow().strftime("%Y%m%d%H%M%S")
        branch = "live/%s-%s" % (commit[:12], stamp)
        run(["git", "-C", clone, "checkout", "-q", "-b", branch])
        confirmed = os.path.join(work, "confirmed.json")
        with open(confirmed, "w") as handle:
            json.dump(confirmed_values(version, fixture), handle)
        rendered = run([sys.executable, GOVERN, "render", "--store", STORE, "--version", str(version), "--allow-unreleased",
                        "--dest", clone, "--repository", repository, "--default-branch", default_branch,
                        "--confirmed", confirmed], check=False)
        if rendered.returncode != 0:
            raise RunnerError("rendering version %d failed: %s" % (version, rendered.stdout.strip()))
        # The check's record, so a sandbox PR exists even when the sandbox already holds this render.
        record = os.path.join(clone, "live-checks", "%s.md" % branch.split("/", 1)[1])
        os.makedirs(os.path.dirname(record), exist_ok=True)
        with open(record, "w") as handle:
            handle.write("Live check of governance model version %d from %s at %s, probes: %s.\n"
                         % (version, THIS_REPOSITORY, commit, ", ".join(args.probe)))
        if "merge-watch-cancelled" in args.probe:
            cancelled_setup = cancelled_run.stage(clone, os.path.relpath(record, clone), default_branch)
        run(["git", "-C", clone, "add", "-A"])
        run(["git", "-C", clone, "commit", "-q", "-m", "Live check: governance version %d at %s" % (version, commit[:12])])
        head = run(["git", "-C", clone, "rev-parse", "HEAD"]).stdout.strip()
        run(["git", "-C", clone, "push", "-q", "origin", "HEAD:refs/heads/%s" % branch])
    finally:
        shutil.rmtree(work, True)
    body = (
        "A live check of governance model version %d from %s#%s at `%s`, opened by `tests/live/live.py prepare`.\n\n"
        "Risk: high — rewrites the sandbox's governance files, the gate workflow and the owner script among them\n"
        % (version, THIS_REPOSITORY, args.pr, commit)
    )
    url = run(["gh", "pr", "create", "--repo", repository, "--base", default_branch, "--head", branch,
               "--title", "Live check: governance version %d at %s" % (version, commit[:12]), "--body-file", "-"],
              stdin=body).stdout.strip()
    number = int(url.rstrip("/").split("/")[-1])
    state = {"pr": args.pr, "commit": commit, "sandbox": repository, "visibility": args.sandbox, "branch": branch,
             "sandbox_pr": number, "sandbox_head": head, "probes": args.probe, "version": version}
    with open(os.path.join(directory, "prepared.json"), "w") as handle:
        json.dump(state, handle, indent=2, sort_keys=True)
    print("Opened %s from %s at %s, rendering %s." % (url, branch, head[:12], commit[:12]))
    print("Check directory: %s" % directory)
    print("")
    ctx = context(state, directory)
    if cancelled_setup:
        ctx.remember(cancelled_run.SETUP, cancelled_setup)
    print("habit's commands, in order, each with the ! prefix in Claude Code:")
    print("1. Merge the sandbox PR once its checks are green:")
    print("   ghm pr merge %d --repo %s --admin --squash --match-head-commit %s" % (number, repository, head))
    print("2. The owner-script command, after the merge:")
    print("   %s 2>&1 | tee %s" % (owner.command(repository), ctx.input_path(OWNER_REPORT)))
    step = 3
    for probe in chosen:
        for name, label, line in probe.commands(ctx):
            print("%d. %s (%s):" % (step, label, probe.name))
            print("   %s" % (line + (" 2>&1 | tee %s" % ctx.input_path(name) if name else "")))
            step += 1
    return 0


# Step 5.


# Keep existing Markdown spans and external references intact when quoting a bare
# number in the same cell. A code span ends at a backtick run of the opening length.
_CELL_TOKEN = re.compile(
    r"\\[\\`\[\]]|(?P<fence>`+)(?!`).*?(?<!`)(?P=fence)(?!`)|`+"
    r"|<[a-z][a-z0-9+.\-]+:[^<>\s]+>|(?P<bracket>\[|\]\(|\])"
    r"|(?P<url>\b(?:https?://|www\.)(?=[\w\[]))"
    r"|(?<![\w.-])[\w.-]+/[\w.-]+#[0-9]+|&#[0-9]+;"
    r"|(?P<escape>\\)?(?P<bare>#[0-9]+|\bGH-[0-9]+)", re.IGNORECASE)


_ANGLE_TARGET = re.compile(r"<(?:\\.|[^<>\\])*>")
_LINK_CLOSE = re.compile(r"""(?:\s+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\)))?\s*\)""")


def url_end(text, start, explicit=False):
    """In an explicit destination, escaped punctuation belongs to the URL."""
    depth = 0
    index = start
    while index < len(text):
        char = text[index]
        if explicit and char == "\\" and index + 1 < len(text) and not text[index + 1].isspace():
            index += 2
            continue
        if char.isspace() or (not explicit and char in "<>`|") or (char == ")" and not depth):
            break
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        index += 1
    return None if explicit and depth else index


def link_end(text, start):
    """Skip only a complete inline link destination and its optional title."""
    pos = start
    while pos < len(text) and text[pos].isspace():
        pos += 1
    if text.startswith("<", pos):
        target = _ANGLE_TARGET.match(text, pos)
        if not target:
            return start
        pos = target.end()
    else:
        pos = url_end(text, pos, explicit=True)
        if pos is None:
            return start
    close = _LINK_CLOSE.match(text, pos)
    return close.end() if close else start


def table_cell(text):
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    parts = []
    brackets = 0
    start = 0
    while match := _CELL_TOKEN.search(text, start):
        parts.append(text[start:match.start()])
        start = match.end()
        if match.group("url"):
            start = url_end(text, start)
        elif match.group("bracket") == "[":
            brackets += 1
        elif match.group("bracket") and brackets:
            brackets -= 1
            if match.group() == "](":
                start = link_end(text, start)
        if match.group("bare"):
            # HTML code cannot pair with a backtick or fuse adjacent code spans.
            if match.group("escape"):
                parts.append("&#92;")
            parts.append("<code>%s</code>" % match.group("bare"))
        else:
            parts.append(text[match.start():start])
    parts.append(text[start:])
    return re.sub(r"(?<!\\)\|", r"\\|", "".join(parts))


def comment(state, results):
    """The result comment for this repository's PR: probe results only, naming the commit."""
    failed = [result for _, result in results if not result.passed]
    lines = [
        "## Live check at %s" % state["commit"],
        "",
        "- **Commit**: `%s`, this PR's head when the check ran." % state["commit"],
        "- **Sandbox**: `%s` (%s), PR %s#%d at `%s`." % (state["sandbox"], state["visibility"], state["sandbox"],
                                                         state["sandbox_pr"], state["sandbox_head"]),
        "- **Probes**: %s." % ", ".join(collections.OrderedDict((name, None) for name, _ in results)),
        "- **Result**: %s" % ("every assertion passed (%d of %d)." % (len(results), len(results)) if not failed
                              else "%d of %d assertions failed." % (len(failed), len(results))),
        "",
        "| Probe | Assertion | Result | Detail |",
        "| --- | --- | --- | --- |",
    ]
    for name, result in results:
        cells = [name, result.assertion, "Pass" if result.passed else "Fail", str(result.detail)]
        lines.append("| %s |" % " | ".join(table_cell(cell) for cell in cells))
    return "\n".join(lines) + "\n"


def load_prepared(path):
    """(prepared.json's state, the check directory holding it)."""
    with open(path) as handle:
        return json.load(handle), os.path.dirname(os.path.realpath(path))


def checked_context(state, directory):
    """The probes' context, once this checkout is the prepared commit, clean, and the sandbox PR merged at its head.

    `probe` and habit's gate-attempts command, which sets the gate probes up, both start here.
    """
    # The probes and the target come from this checkout, so it must be the commit the results name.
    commit = run(["git", "-C", REPO, "rev-parse", "HEAD"]).stdout.strip()
    if commit != state["commit"] or run(["git", "-C", REPO, "status", "--porcelain"]).stdout.strip():
        raise RunnerError("this checkout is %s%s, not the prepared %s, so its probes couldn't speak for that commit"
                          % (commit[:12], " with uncommitted changes" if commit == state["commit"] else "", state["commit"][:12]))
    merged = gh_json(["pr", "view", str(state["sandbox_pr"]), "--repo", state["sandbox"], "--json", "state,headRefOid"])
    if merged["state"] != "MERGED" or merged["headRefOid"] != state["sandbox_head"]:
        raise RunnerError("%s#%d is %s at %s, not merged at %s" % (state["sandbox"], state["sandbox_pr"], merged["state"],
                                                                  merged["headRefOid"][:12], state["sandbox_head"][:12]))
    return context(state, directory)


def cmd_probe(args):
    state, directory = load_prepared(args.state)
    chosen = chosen_probes(args.probe, state["visibility"])
    ctx = checked_context(state, directory)
    results = [(probe.name, result) for probe in chosen for result in probes.run(probe, ctx)]
    text = comment(state, results)
    sys.stdout.write(text)
    if args.post:
        head = pr_head(state["pr"])["headRefOid"]
        if head != state["commit"]:
            raise RunnerError("PR #%s's head moved to %s, so these results for %s aren't posted: rerun the live check"
                              % (state["pr"], head[:12], state["commit"][:12]))
        url = run(["gh", "pr", "comment", str(state["pr"]), "--repo", THIS_REPOSITORY, "--body-file", "-"], stdin=text).stdout.strip()
        print("posted: %s" % url)
    return 0 if all(result.passed for _, result in results) else 1


# A version's cut (#44 §11): the end-to-end run is an Initialize of the public sandbox, so the
# sandbox returns to its seed first, and habit runs this commit's generator as in the scenarios.

PLUGIN = "cut"
SKILL_COMMAND = "/%s:govern-repository" % PLUGIN
SKILL_PATH = "generator/govern-repository"
SANDBOX_URL = "https://github.com/%s.git"
# The settings only the scenario runner sets (docs/build/generator.md); the end-to-end run sets none.
SCENARIO_SETTINGS = ("GOVERN_SCENARIO_STORE", "GOVERN_SCENARIO_HOME", "GOVERN_SCENARIO_REPOSITORY")
# Conservative union of automatic ancestor instruction locations, checked 2026-11-06:
# https://code.claude.com/docs/en/memory#when-claude-code-reads-agents-md
# https://opencode.ai/v2/docs/instructions/ (V2 discovers AGENTS.md only).
# Keep every ancestor: a location may load conditionally, so refuse rather than resolve precedence.
# Rules are recursive Markdown; conservatively include path-scoped rules too. This is not
# isolation from user/managed configuration or arbitrary configured instruction imports.
INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md", "CLAUDE.local.md", ".claude/CLAUDE.md", ".claude/AGENTS.md",
                     ".claude/rules/**/*.md")


def cut_of(root, where="this checkout"):
    """(the version a cut releases, its supported review bots): the store's highest released version.

    Below version 9 it must name its bots, since the cut's steps request them. From version 9 the
    supported bots are optional extras, so a version naming none still cuts and needs no bot step."""
    templates = store.Store(root)
    try:
        version = templates.installed_version()
        bots = templates.manifest(version).get("review_bots") if version else None
    except store.StoreError as error:
        raise RunnerError("the template store at %s can't be read: %s" % (where, error))
    if not version:
        raise RunnerError("the template store at %s has no released version to cut" % where)
    if not bots and version < OPTIONAL_BOTS_VERSION:
        raise RunnerError("version %d, the highest released at %s, names no review bots, so this runner can't print its "
                          "review steps" % (version, where))
    return version, list(bots or [])


def review_bot_names(bots):
    return " and ".join(REVIEW_BOT_NAMES[bot] for bot in bots)


def seed_tree(work):
    """The git tree id of the materialized seed, staged in a scratch repository under work."""
    tree = os.path.join(work, "seed")
    os.makedirs(tree)
    storedform.materialize(os.path.join(SEED, "repo"), tree)
    run(["git", "init", "-q"], cwd=tree)
    run(["git", "add", "-A", "--force"], cwd=tree)
    return run(["git", "write-tree"], cwd=tree).stdout.strip()


def reset_to_seed(clone):
    """Replace every tracked file in a fresh clone with the materialized seed, staged; return the staged tree's id."""
    run(["git", "rm", "-r", "-q", "--ignore-unmatch", "--", "."], cwd=clone)
    storedform.materialize(os.path.join(SEED, "repo"), clone)
    run(["git", "add", "-A", "--force"], cwd=clone)
    return run(["git", "write-tree"], cwd=clone).stdout.strip()


def build_plugin(repo, rev, directory):
    """The session-only plugin: rev's committed generator under skills/, beside its manifest; return the skill's directory."""
    skill = os.path.join(directory, "skills", "govern-repository")
    os.makedirs(skill)
    archive = subprocess.run(["git", "-C", repo, "archive", "--format=tar", "%s:%s" % (rev, SKILL_PATH)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if archive.returncode != 0:
        raise RunnerError("`git archive` of %s at %s failed: %s" % (SKILL_PATH, rev, archive.stderr.decode("utf-8", "replace")))
    unpacked = subprocess.run(["tar", "-x", "-f", "-", "-C", skill], input=archive.stdout, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
    if unpacked.returncode != 0:
        raise RunnerError("unpacking the generator failed: %s" % unpacked.stderr.decode("utf-8", "replace"))
    manifest = os.path.join(directory, ".claude-plugin", "plugin.json")
    os.makedirs(os.path.dirname(manifest))
    with open(manifest, "w") as handle:
        json.dump({"name": PLUGIN, "version": "1.0.0",
                   "description": "This commit's govern-repository, for a cut's end-to-end run only"}, handle, indent=2)
        handle.write("\n")
    return skill


def start_command(checkout, plugin):
    """habit's line: Claude Code in the end-to-end checkout, loading the plugin, with no scenario setting."""
    unset = " ".join("-u %s" % name for name in SCENARIO_SETTINGS)
    return "cd %s && env %s claude --plugin-dir %s" % (shlex.quote(checkout), unset, shlex.quote(plugin))


def instruction_files_above(path):
    """Every instruction file in path's directory or one above it, which a harness started there would load."""
    found, here = [], os.path.realpath(path)
    while True:
        for name in INSTRUCTION_FILES:
            paths = (sorted(glob.glob(os.path.join(glob.escape(here), name), recursive=True))
                     if glob.has_magic(name) else [os.path.join(here, name)])
            found += [candidate for candidate in paths if os.path.isfile(candidate)]
        parent = os.path.dirname(here)
        if parent == here:
            return found
        here = parent


def clone_sandbox(repository, clone):
    """Clone a sandbox afresh and return its default branch, refusing one other than the seed's."""
    run(["git", "clone", "-q", SANDBOX_URL % repository, clone])
    branch = run(["git", "-C", clone, "symbolic-ref", "--short", "refs/remotes/origin/HEAD"]).stdout.strip().split("/", 1)[1]
    if branch != seed_fixture()["default_branch"]:
        raise RunnerError("%s's default branch is %s, not the seed's %s" % (repository, branch, seed_fixture()["default_branch"]))
    return branch


def rulesets_of(repository):
    """{name: ruleset} of a repository's rulesets, as the agent account lists them (id and enforcement included)."""
    return dict((ruleset["name"], ruleset) for ruleset in gh_json(["api", "repos/%s/rulesets" % repository]) or [])


def cmd_reset(args):
    version, bots = cut_of(STORE)
    repository = sandbox_name(args.sandbox)
    check_sandbox_conflicts(repository, seed_fixture()["default_branch"])
    gate = rulesets_of(repository).get("Gate")
    work = tempfile.mkdtemp(prefix="sandbox-reset-")
    try:
        clone = os.path.join(work, "sandbox")
        default_branch = clone_sandbox(repository, clone)
        seed = seed_tree(work)
        if run(["git", "-C", clone, "rev-parse", "HEAD^{tree}"]).stdout.strip() == seed:
            print("%s's %s already holds the seed's tree %s: nothing to reset." % (repository, default_branch, seed))
            if gate and gate.get("enforcement") != "disabled":
                print("habit's step: disable the Gate ruleset in the browser, leaving Merge and History active:")
                print("   " + gate_step(repository, gate))
            return 0
        branch = "reset/seed-%s" % datetime.datetime.utcnow().strftime("%Y%m%d%H%M%S")
        run(["git", "-C", clone, "checkout", "-q", "-b", branch])
        staged = reset_to_seed(clone)
        if staged != seed:
            raise RunnerError("the reset staged the tree %s, not the seed's %s" % (staged, seed))
        run(["git", "-C", clone, "commit", "-q", "-m", "Reset the sandbox to its seed"])
        head = run(["git", "-C", clone, "rev-parse", "HEAD"]).stdout.strip()
        if run(["git", "-C", clone, "rev-parse", "HEAD^{tree}"]).stdout.strip() != seed:
            raise RunnerError("the reset commit %s doesn't hold the seed's tree %s" % (head[:12], seed))
        run(["git", "-C", clone, "push", "-q", "origin", "HEAD:refs/heads/%s" % branch])
    finally:
        shutil.rmtree(work, True)
    body = (
        "Returns the sandbox to its seed, `tests/fixtures/repositories/sandbox/` in %s, so that version %d's end-to-end "
        "run starts an Initialize. It removes every governance file and `live-checks/`. Opened by "
        "`tests/live/live.py reset`; the head's tree is the seed's `%s`.\n\n"
        "Risk: high — removes the sandbox's governance, the gate workflow, the owner script and the record among them\n"
        % (THIS_REPOSITORY, version, seed)
    )
    url = run(["gh", "pr", "create", "--repo", repository, "--base", default_branch, "--head", branch,
               "--title", "Reset the sandbox to its seed", "--body-file", "-"], stdin=body).stdout.strip()
    number = int(url.rstrip("/").split("/")[-1])
    print("Opened %s from %s at %s, whose tree is the seed's %s." % (url, branch, head[:12], seed[:12]))
    if version >= OPTIONAL_BOTS_VERSION:
        print("Version %d's cut requires no review bot: the supported bots are optional extras from "
              "version %d, and habit may enable any of them during Initialize, an empty list included."
              % (version, OPTIONAL_BOTS_VERSION))
    elif version >= 4:
        print("Version %d's cut uses one review bot slot. habit confirms the enabled list during Initialize." % version)
    else:
        print("Version %d's cut, whose review bots are %s." % (version, review_bot_names(bots)))
    print("")
    print("habit's steps, in order:")
    print("1. Once the reset PR's checks pass, merge it with the ! prefix in Claude Code:")
    print("   ghm pr merge %d --repo %s --admin --squash --match-head-commit %s" % (number, repository, head))
    print("2. Then disable the Gate ruleset in the browser, leaving Merge and History active:")
    print("   " + gate_step(repository, gate))
    return 0


def gate_step(repository, gate):
    if not gate:
        return "%s has no Gate ruleset, so there is nothing to disable." % repository
    return "https://github.com/%s/settings/rules/%s : Enforcement status Disabled, then Save changes." % (repository, gate["id"])


def pushed_head(number):
    """This checkout's commit, once it is clean and PR number's head."""
    commit = run(["git", "-C", REPO, "rev-parse", "HEAD"]).stdout.strip()
    if run(["git", "-C", REPO, "status", "--porcelain"]).stdout.strip():
        raise RunnerError("this checkout has uncommitted changes, so a result couldn't name the commit it ran on")
    head = pr_head(number)["headRefOid"]
    if head != commit:
        raise RunnerError("PR #%s's head is %s, not this checkout's %s: push first" % (number, head[:12], commit[:12]))
    return commit


def identity(entry):
    return json.loads(run([sys.executable, entry, "identity"]).stdout)["identity"]


def cmd_end_to_end(args):
    commit = pushed_head(args.pr)
    repository = sandbox_name(args.sandbox)
    directory = os.path.realpath(tempfile.mkdtemp(prefix="end-to-end-"))
    try:
        state = launch(args.pr, commit, repository, directory)
    except BaseException:
        shutil.rmtree(directory, True)
        raise
    print("%s's %s is at the seed (%s), so the run is version %d's Initialize; its rulesets are %s; the plugin's "
          "generator is %s." % (repository, state["default_branch"], state["sandbox_head"][:12], state["version"],
                                ", ".join("%s %s" % item for item in sorted(state["rulesets"].items())),
                                state["identity"][:12]))
    print("State: %s" % os.path.join(directory, "end-to-end.json"))
    print("")
    print("habit's steps, in order:")
    print("1. In a terminal of your own, not with Claude Code's ! prefix, start Claude Code there with this commit's generator:")
    print("   %s" % start_command(state["checkout"], state["plugin"]))
    print("2. Type %s, never the bare /govern-repository, and answer its confirmation." % SKILL_COMMAND)
    print("3. Then follow that run's Builder to the end:")
    if state["version"] >= OPTIONAL_BOTS_VERSION:
        print("   - no review bot is required on the head: from version %d they are optional extras, so "
              "request one only if you enabled it during Initialize and the Builder asks for it."
              % OPTIONAL_BOTS_VERSION)
    elif state["version"] >= 4:
        print("   - one completed review bot slot on the head. When the Builder asks, request the first bot in the order you "
              "confirmed. Then try the next enabled bot only if the Builder says the current bot is unavailable.")
    else:
        for bot in state["review_bots"]:
            print("   - %s;" % REVIEW_BOT_REQUESTS[bot])
    if state["version"] >= 4:
        print("   - a Reviewer whose model vendor differs from every Builder session that pushed to the PR. "
              "Use exactly the start instruction the run prints.")
        if state["version"] >= 6:
            print("   - Open that Reviewer outside the Antigravity app: the sandbox adopts no version until this "
                  "Initialize merges.")
            print("   - This Initialize takes no merge-handoff recheck: the gate check applies from the next PR, so the "
                  "summary writer hands over the pinned merge once the remaining merge requirements pass.")
    else:
        print("   - a Reviewer in another vendor's harness started with exactly the start instruction the run prints, nothing added;")
    print("   - read the high-risk report and run the pinned merge.")
    if state["version"] >= 5:
        print("   - If the original Initialize Builder is waiting, no reply is needed. If it stopped because waiting was "
              "unsupported or interrupted, or the GitHub evidence was inconclusive, you may say “继续” (continue) in that original Builder chat.")
    else:
        print("   - confirm the merge by saying merged in the original Initialize Builder's terminal.")
    print("   - After product smoke passes, run the owner-script command the Builder hands over to restore Gate.")
    return 0


def launch(pr, commit, repository, directory):
    """The end-to-end run's checkout and plugin in directory, once every check passes; its state, also in end-to-end.json."""
    above = instruction_files_above(directory)
    if above:
        raise RunnerError("%s sits below %s, which a session there would load: set TMPDIR outside them"
                          % (directory, ", ".join(above)))
    checkout, plugin = os.path.join(directory, "checkout"), os.path.join(directory, "plugin")
    default_branch = clone_sandbox(repository, checkout)
    work = tempfile.mkdtemp(prefix="seed-tree-")
    try:
        seed = seed_tree(work)
    finally:
        shutil.rmtree(work, True)
    tree = run(["git", "-C", checkout, "rev-parse", "HEAD^{tree}"]).stdout.strip()
    if tree != seed:
        raise RunnerError("%s's %s holds the tree %s, not the seed's %s: run `live.py reset` and have habit merge it"
                          % (repository, default_branch, tree[:12], seed[:12]))
    enforcement = dict((name, ruleset.get("enforcement")) for name, ruleset in rulesets_of(repository).items())
    wanted = {"Gate": "disabled", "Merge": "active", "History": "active"}
    wrong = ["%s is %s, not %s" % (name, enforcement.get(name, "missing"), state) for name, state in sorted(wanted.items())
             if enforcement.get(name) != state]
    if wrong:
        raise RunnerError("%s's rulesets aren't as the reset leaves them (%s): habit disables only Gate, as `live.py reset` printed"
                          % (repository, "; ".join(wrong)))
    # The seed holds no record, so the run is an Initialize. The plugin is the commit's generator exported clean, so
    # its identity is the head's that the run's issue must name, whatever an ignored file in this checkout holds.
    skill = build_plugin(REPO, commit, plugin)
    version, bots = cut_of(os.path.join(skill, "store"), commit[:12])
    head_identity = identity(os.path.join(skill, "scripts", "govern.py"))
    state = {"pr": pr, "commit": commit, "identity": head_identity, "version": version, "review_bots": bots,
             "sandbox": repository,
             "default_branch": default_branch, "sandbox_head": run(["git", "-C", checkout, "rev-parse", "HEAD"]).stdout.strip(),
             "rulesets": enforcement, "checkout": checkout, "plugin": plugin,
             "started": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")}
    with open(os.path.join(directory, "end-to-end.json"), "w") as handle:
        json.dump(state, handle, indent=2, sort_keys=True)
    return state


# A cutting PR's later push (ADR 0034, from version 9): whether the end-to-end run and the live checks an earlier
# commit passed still speak for the head. Every changed path must sit in an allowed scope that cannot affect them;
# anything else, a rename's either side and a mode change included, fails closed.

STORE_PATH = SKILL_PATH + "/store/"
TIMING = "tests/unit_durations.json"
SEED_PATH = "tests/fixtures/repositories/sandbox/"
# The live checks run these. The end-to-end run uses the runner too, but its evidence is the generator's identity,
# so by decision (ticket #471, ADR 0034) a change here keeps the end-to-end run.
LIVE_ONLY = ("tests/live/", "tests/target_state.py")
_SHA = re.compile(r"^[0-9a-f]{40}$")


def released_version(commit):
    """The version a commit's store cuts: its highest holding a change note, or None."""
    names = run(["git", "-C", REPO, "ls-tree", "-r", "--name-only", "-z", commit, "--", STORE_PATH]).stdout.split("\0")
    versions = [store.version_name(name[len(STORE_PATH):].split("/")[0]) for name in names
                if name.startswith(STORE_PATH) and name.endswith("/" + store.CHANGE_NOTE)
                and name[len(STORE_PATH):].count("/") == 1]
    versions = [version for version in versions if version]
    return max(versions) if versions else None


def in_shared_non_affecting_scope(path):
    """Timing metadata, docs, tests and top-level Markdown: the scope both reuse allowlists share.

    Callers apply their own store, seed and live-runner exclusions first.
    """
    return path == TIMING or path.startswith(("docs/", "tests/")) or ("/" not in path and path.endswith(".md"))


def allowed_for_end_to_end(path, version):
    """True when a change to path can't affect the cut version's end-to-end run."""
    if path == "%s%d/%s" % (STORE_PATH, version, store.CHANGE_NOTE) or path.startswith("%s%d/" % (STORE_PATH, version + 1)):
        return True
    if path.startswith(SEED_PATH):
        return False
    return in_shared_non_affecting_scope(path)


def allowed_for_live_checks(path, version):
    return allowed_for_end_to_end(path, version) and not path.startswith(LIVE_ONLY)


def allowed_for_ordinary_live_checks(path):
    """True when a change to path can't affect an ordinary (non-cut) PR's sandbox live check."""
    if path.startswith(STORE_PATH):
        parts = path[len(STORE_PATH):].split("/")
        return len(parts) == 2 and parts[1] == store.CHANGE_NOTE and store.version_name(parts[0]) is not None
    if path.startswith(SEED_PATH) or path.startswith(LIVE_ONLY):
        return False
    return in_shared_non_affecting_scope(path)


def commit_of(name):
    """name's full commit id here, or a RunnerError."""
    if not name.startswith("-"):
        resolved = run(["git", "-C", REPO, "rev-parse", "--verify", "--quiet", name + "^{commit}"], check=False)
        if resolved.returncode == 0 and _SHA.match(resolved.stdout.strip()):
            return resolved.stdout.strip()
    raise RunnerError("%s isn't a commit in this repository: fetch it, or name another" % name)


def changed_entries(tested, head):
    """The paths changed between two commits, as reuse verdicts report them."""
    # Plumbing, so no diff configuration applies; no rename detection, so a moved file names both its paths.
    raw = run(["git", "-C", REPO, "diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-abbrev", tested, head]).stdout
    fields = raw.split("\0")
    changed = []
    for index in range(0, len(fields) - 1, 2):
        meta, path = fields[index].lstrip(":").split(" "), fields[index + 1]
        old_mode, new_mode, status = meta[0], meta[1], meta[4]
        entry = {"status": status, "path": path}
        if status == "M" and old_mode != new_mode:
            entry["modes"] = [old_mode, new_mode]
        changed.append(entry)
    return changed


def reuse_verdict(tested, head, version=None, ordinary=False):
    """Whether head may cite tested's results; RunnerError when it can't judge.

    By default this is a version cut's verdict on its end-to-end run and live checks. With
    `ordinary`, it judges only an ordinary (non-cut) PR's live checks, against an ancestor's
    passing run, and takes no cut `--version`.
    """
    tested, head = commit_of(tested), commit_of(head)
    ancestry = run(["git", "-C", REPO, "merge-base", "--is-ancestor", tested, head], check=False)
    if ancestry.returncode != 0:
        raise RunnerError("%s isn't an earlier commit of %s, so its results can't carry to it" % (tested[:12], head[:12]))
    changed = changed_entries(tested, head)
    paths = [entry["path"] for entry in changed]
    if ordinary:
        if version is not None:
            raise RunnerError("--ordinary judges live checks only and takes no --version: "
                              "omit --version, or omit --ordinary for a version cut's verdict")
        affecting = [path for path in paths if not allowed_for_ordinary_live_checks(path)]
        return {"tested": tested, "head": head, "version": None, "changed": changed,
                "end_to_end": {"reusable": False, "affecting": [], "judged": False},
                "live_checks": {"reusable": not affecting, "affecting": affecting}, "error": None}
    cuts = (released_version(tested), released_version(head))
    if cuts[0] is None or cuts[1] is None:
        raise RunnerError("a commit's store holds no released version, so there is no cut to compare")
    if cuts[0] != cuts[1]:
        raise RunnerError("%s cuts version %d and %s cuts version %d" % (tested[:12], cuts[0], head[:12], cuts[1]))
    if version is not None and version != cuts[0]:
        raise RunnerError("both commits cut version %d, not version %d" % (cuts[0], version))
    version = cuts[0]

    def judged(allowed):
        affecting = [path for path in paths if not allowed(path, version)]
        return {"reusable": not affecting, "affecting": affecting}

    return {"tested": tested, "head": head, "version": version, "changed": changed,
            "end_to_end": judged(allowed_for_end_to_end), "live_checks": judged(allowed_for_live_checks), "error": None}


def cmd_reuse(args):
    try:
        verdict = reuse_verdict(args.tested, args.head, args.version, args.ordinary)
    except (RunnerError, UnicodeDecodeError) as error:
        end_to_end = {"reusable": False, "affecting": []}
        if args.ordinary:
            end_to_end["judged"] = False
        verdict = {"tested": args.tested, "head": args.head, "version": None, "changed": [],
                   "end_to_end": end_to_end,
                   "live_checks": {"reusable": False, "affecting": []}, "error": str(error)}
        code = 2
    else:
        if args.ordinary:
            code = 0 if verdict["live_checks"]["reusable"] else 1
        else:
            code = 0 if verdict["end_to_end"]["reusable"] and verdict["live_checks"]["reusable"] else 1
    print(json.dumps(verdict, indent=2, sort_keys=True))
    return code


def build_parser():
    parser = argparse.ArgumentParser(
        prog="tests/live/live.py", description=__doc__.splitlines()[0],
        epilog="Registered probes:\n  " + "\n  ".join(probes.registered()),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.required = True
    creating = commands.add_parser("sandbox-command", help="print habit's line that creates the sandboxes")
    creating.set_defaults(run=cmd_sandbox_command)
    seeding = commands.add_parser("seed", help="accept the invitation and seed an empty sandbox")
    seeding.add_argument("--sandbox", choices=("public", "private"), required=True)
    seeding.set_defaults(run=cmd_seed)
    preparing = commands.add_parser("prepare", help="steps 1 to 4")
    preparing.add_argument("--pr", type=int, required=True, help="this repository's PR whose head is checked out")
    preparing.add_argument("--sandbox", choices=("public", "private"), required=True)
    preparing.add_argument("--probe", action="append", required=True, help="a probe this check will run; repeat")
    preparing.add_argument("--directory", help="the check directory; default: a new temporary one")
    preparing.add_argument("--version", type=int, help="render this version, unpublished included; default: the probes' own")
    preparing.set_defaults(run=cmd_prepare)
    probing = commands.add_parser("probe", help="step 5")
    probing.add_argument("--state", required=True, help="prepared.json in the check directory")
    probing.add_argument("--probe", action="append", required=True, help="a probe to run; repeat")
    probing.add_argument("--post", action="store_true", help="post the results on this repository's PR")
    probing.set_defaults(run=cmd_probe)
    resetting = commands.add_parser("reset", help="open the sandbox PR that returns it to its seed")
    resetting.add_argument("--sandbox", choices=("public",), required=True, help="the end-to-end run uses only the public one")
    resetting.set_defaults(run=cmd_reset)
    ending = commands.add_parser("end-to-end", help="build the head's generator beside a fresh sandbox clone")
    ending.add_argument("--pr", type=int, required=True, help="this repository's PR whose head is checked out")
    ending.add_argument("--sandbox", choices=("public",), required=True, help="the end-to-end run uses only the public one")
    ending.set_defaults(run=cmd_end_to_end)
    reusing = commands.add_parser("reuse", help="judge whether a head may cite an earlier commit's results; "
                                                "read-only, prints JSON")
    reusing.add_argument("--tested", required=True, help="the earlier commit whose results passed")
    reusing.add_argument("--head", required=True, help="the PR's head")
    reusing.add_argument("--version", type=int, help="the version cut; default: the highest released at both commits")
    reusing.add_argument("--ordinary", action="store_true",
                         help="judge an ordinary (non-cut) PR's live checks only; takes no --version")
    reusing.set_defaults(run=cmd_reuse)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except RunnerError as error:
        print("stopped: %s" % error)
        return 2


if __name__ == "__main__":
    sys.exit(main())
