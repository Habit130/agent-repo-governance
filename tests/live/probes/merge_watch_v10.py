"""Public-sandbox review ladder for version 10.

Each probe opens its own PR on the rendered version 10 sandbox. The clean
probes post, as the agent account, a successful `Reviewer` status and a
`COMMENTED` PR review submitted with `gh api --input` whose body carries a
four-field Reviewer session mark, plus a sandbox-only Merge summary. The
planted miss posts the status and a `reviewer=clear` summary but submits the
literal local path string as the review body (the sandbox #354 shape), so
version 10 Merge watch must record exactly one missing `reviewer`. No review
bot runs. After habit merges, the probe judges the real push run and its
exact miss records. Agents never merge or run the owner script.
"""

import collections
import datetime
import json
import os
import re
import shutil
import tempfile

from machinelib import AGENT
from probes import Probe, Result
from probes import merge_watch as watch
from probes.gate import _commit_file, _gh, _git

# `reviewer` mirrors the version 9 probe shape; every version 10 probe posts the status.
Spec = collections.namedtuple("Spec", "name tier reviewer summary lacks review_body")
VALID_BODY = ("Important: 0, Nit: 0, Pre-existing: 0\n"
              "Session: Reviewer — live probe, live probe model, live probe vendor (from the harness)\n")
LITERAL_BODY = "@/private/var/folders/example/live-check/review/comment.md"
SPECS = (
    Spec("merge-watch-v10-high", "high", True,
         "self-verification=clear, reviewer=clear", None, VALID_BODY),
    Spec("merge-watch-v10-medium", "medium", True,
         "self-verification=clear, reviewer=clear", None, VALID_BODY),
    Spec("merge-watch-v10-miss", "medium", True,
         "self-verification=clear, reviewer=clear", "reviewer", LITERAL_BODY),
)
# Mirrors REVIEWER_MARK in the version 10 Merge watch template.
_MARK = re.compile(r"^Session: Reviewer \u2014 ([^,\n]+), ([^,\n]+), ([^,\n]+) \(([^)\n]+)\)", re.M)


def _key(spec):
    return spec.name.replace("-", "_")


def _setup_key(spec):
    return _key(spec) + "_setup"


def target(spec, what):
    """The file a habit step or the merge reads its PR and head from: `<probe>_<what>.txt`."""
    return "%s_%s.txt" % (_key(spec), what)


def _valid_body(body):
    if not isinstance(body, str) or not body.strip() or body.startswith("@"):
        return False
    return any(all(field.strip() for field in match.groups()) for match in _MARK.finditer(body))


# Setup, as the agent account.


def _open_pull(context, spec):
    stamp = datetime.datetime.utcnow().strftime("%Y%m%d%H%M%S")
    branch = "live/%s-%s-%s" % (spec.name, context.sandbox_pr, stamp)
    url = "https://github.com/%s.git" % context.repository
    work = tempfile.mkdtemp(prefix="live-merge-watch-v10-")
    try:
        clone = os.path.join(work, "sandbox")
        _git(["clone", "-q", url, clone], work)
        _git(["checkout", "-q", "-b", branch, "origin/%s" % context.default_branch], clone)
        head = _commit_file(clone, "%s-%s-%s.md" % (spec.name, context.sandbox_pr, stamp),
                            "Merge watch's version %d live check, %s, for %s.\n" % (context.version, spec.name, context.commit))
        _git(["push", "-q", url, "HEAD:refs/heads/%s" % branch], clone)
    finally:
        shutil.rmtree(work, True)
    body = ("A probe PR of Merge watch's version %d live check (`tests/live/probes/merge_watch_v10.py`).\n\n"
            "Risk: %s — one sandbox live-check file\n" % (context.version, spec.tier))
    opened = _gh(context, ["pr", "create", "--repo", context.repository, "--base", context.default_branch, "--head", branch,
                           "--title", "Live check: %s %s" % (spec.name, branch), "--body-file", "-"], stdin=body).strip()
    return {"pull": int(opened.rstrip("/").rsplit("/", 1)[-1]), "branch": branch, "head": head, "url": opened}


def _write_target(context, name, setup):
    with open(os.path.join(context.directory, name), "w") as handle:
        handle.write("%d %s %s\n" % (setup["pull"], setup["head"], setup.get("url", "")))


def _setup(context, spec):
    """The probe PR, its `Reviewer` status and COMMENTED review; each happens once."""
    setup = context.recall(_setup_key(spec))
    if setup is None:
        setup = _open_pull(context, spec)
        context.remember(_setup_key(spec), setup)
    if spec.reviewer and not setup.get("reviewer"):
        _gh(context, ["api", "--method", "POST", "repos/%s/statuses/%s" % (context.repository, setup["head"]),
                      "-f", "state=success", "-f", "context=Reviewer",
                      "-f", "description=the agent's status, Merge watch's live check"])
        setup["reviewer"] = True
        context.remember(_setup_key(spec), setup)
    if not setup.get("review"):
        payload = {"commit_id": setup["head"], "event": "COMMENT", "body": spec.review_body}
        _gh(context, ["api", "--method", "POST", "repos/%s/pulls/%d/reviews" % (context.repository, setup["pull"]),
                      "--input", "-"], stdin=json.dumps(payload))
        setup["review"] = True
        context.remember(_setup_key(spec), setup)
    return setup


# The facts, as the agent account reads them.


def _comments(context, setup):
    return context.item_api("PR", "issues", setup["pull"], "/comments?per_page=100") or []


def _reviews(context, setup):
    return context.api("repos/%s/pulls/%d/reviews?per_page=100" % (context.repository, setup["pull"])) or []


def _valid_review(reviews, head):
    for review in reviews:
        if (watch._login(review).lower() == AGENT.lower() and review.get("state") == "COMMENTED"
                and review.get("commit_id") == head and _valid_body(review.get("body"))):
            return "COMMENTED review by %s with a four-field Session mark" % AGENT
    return None


def _literal_review(reviews, head):
    for review in reviews:
        body = review.get("body")
        if (watch._login(review).lower() == AGENT.lower() and review.get("state") == "COMMENTED"
                and review.get("commit_id") == head and isinstance(body, str) and body.startswith("@")):
            return "COMMENTED review by %s posted the literal path as its body" % AGENT
    return None


def _summary_header(spec, head):
    lines = [f"## Merge summary: {spec.tier} at {head}", "Required reviews: " + spec.summary]
    if spec.tier == "high":
        lines.append("Security review applies: no")  # Each probe changes one sandbox text file.
    return lines


def _summary(comments, header):
    for comment in reversed(comments):
        lines = watch._lines(comment)
        if watch._login(comment).lower() == AGENT.lower() and lines[0] == header[0]:
            actual = lines[:len(header)]
            return "; ".join(actual) if actual == header else None
    return None


def _fact_results(context, spec, setup):
    head, comments, reviews = setup["head"], _comments(context, setup), _reviews(context, setup)
    facts, results = [], []
    if spec.reviewer:
        facts.append(("a successful Reviewer status from the agent account", watch._reviewer(context, head)))
    else:
        statuses = context.api("repos/%s/commits/%s/statuses?per_page=100" % (context.repository, head)) or []
        present = any(status.get("context") == "Reviewer" for status in statuses)
        results.append(Result("no Reviewer status is on the probe head", not present, "present" if present else "absent"))
    if spec.lacks is None:
        facts.append(("a valid COMMENTED Reviewer review on the head", _valid_review(reviews, head)))
    else:
        facts.append(("the planted literal-path COMMENTED review on the head", _literal_review(reviews, head)))
    header = _summary_header(spec, head)
    facts.append(("the probe's version %d Merge summary" % context.version, _summary(comments, header)))
    return results + [Result("%s is on the head %s" % (name, head[:12]), detail is not None, detail or "absent") for name, detail in facts]


# The summary, then habit's merge.


def _collect(context, spec, setup):
    """Everything but the merge: the summary, and the merge target once every fact reads."""
    head = setup["head"]
    header = _summary_header(spec, head)
    if _summary(_comments(context, setup), header) is None:
        _gh(context, ["pr", "comment", str(setup["pull"]), "--repo", context.repository, "--body-file", "-"],
            stdin="%s\n\nMerge watch's live check posted this as probe data on a sandbox PR.\n" % "\n".join(header))
    results = _fact_results(context, spec, setup)
    ready = all(result.passed for result in results)
    if ready:
        _write_target(context, target(spec, "merge"), setup)
    return results + [Result("every fact read, so the PR is ready for habit's merge", ready,
                             "READY: habit runs the printed pinned merge of %s" % context.pr(setup["pull"]) if ready else "not ready: don't merge")]


def _missing_review(spec, setup):
    title = "Miss: process miss, missing-review in #%d" % setup["pull"]
    observed = "Merged head %s, declared %s, lacks: %s." % (setup["head"], spec.tier, spec.lacks)
    return title, observed


def _judge(context, spec, setup, pull):
    commit = pull.get("merge_commit_sha")
    results = [Result("habit merged the PR at the ready head", (pull.get("head") or {}).get("sha") == setup["head"],
                      "%s merged as %s, head %s" % (context.pr(setup["pull"]), commit, (pull.get("head") or {}).get("sha")))]
    run, outcomes = watch._await_run(context, commit)
    results.append(Result("Merge watch's own push run on the squash commit succeeded", run.get("conclusion") == "success",
                          watch._run_detail(context, run, outcomes)))
    named = [issue for issue in watch._records(context) if (issue.get("title") or "").endswith(" in #%d" % setup["pull"])]
    if spec.lacks is None:
        results.append(Result("the run read every fact: no missing review, no unreadable fact, no note",
                              outcomes == ["No miss in this push event."], context.quote(*outcomes)))
        results.append(Result("no miss record names the PR", not named, ", ".join(i.get("html_url") or "" for i in named) or "none"))
        return results
    title, observed = _missing_review(spec, setup)
    results.append(Result("the run reports exactly the one missing-review record, lacking %s" % spec.lacks,
                          outcomes == ["MISS %s. %s" % (title, observed)], context.quote(*outcomes)))
    expected = ["Merged PR: #%d" % setup["pull"], "Kind: process miss", "Category: missing-review", "Observed: " + observed,
                "Found by: Merge watch", "Bug issue: none", ""]
    found = [issue for issue in named if issue.get("title") == title and watch._lines(issue) == expected
             and watch._login(issue) == watch.RECORD_AUTHOR
             and [label.get("name") for label in issue.get("labels") or []] == ["miss"]
             and (issue.get("created_at") or "") >= (pull.get("merged_at") or "~")]
    results.append(Result("GitHub holds that record, opened by Merge watch's token with the six field lines",
                          len(found) == 1 and len(named) == 1, ", ".join(i.get("html_url") or "" for i in named) or "no record"))
    return results


def runner(spec):
    def run(context):
        setup = _setup(context, spec)
        pull = context.item_api("PR", "pulls", setup["pull"])
        if not pull.get("merged"):
            return _collect(context, spec, setup) + [
                Result("habit merged the PR at the ready head", False, "%s isn't merged yet" % context.pr(setup["pull"]))]
        return _fact_results(context, spec, setup) + _judge(context, spec, setup, pull)
    return run


def commands(spec):
    """habit's one step for this probe: the pinned merge. `ghm` is a shell function, so it stays at the top level."""
    def listed(context):
        line = 'if [ -f "{target}" ]; then read -r n h u < "{target}"; {action}; else echo "没有 {target}：{wait}"; fi'
        path = os.path.join(context.directory, target(spec, "merge"))
        return [(None, "Pinned merge of the probe PR, once a `live.py probe` run reports READY",
                 line.format(target=path, wait="先等 live.py probe 报告 READY",
                             action='ghm pr merge "$n" --repo %s --admin --squash --match-head-commit "$h"'
                                    % context.repository))]
    return listed


PROBES = tuple(Probe(spec.name, ("public",), commands(spec), runner(spec)) for spec in SPECS)
NAMES = tuple(spec.name for spec in SPECS)
