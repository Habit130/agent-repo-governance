"""CI facts for the inspection (#44 §6.3, #41 §7's required CI): each workflow's triggers, jobs and Actions secrets.

The standard library has no YAML reader, so `read` takes the block subset workflows use:
block mappings and sequences, plain and quoted scalars, one-line flow sequences, block scalars
(one stripped line read as its text, any other skipped as `BLOCK`) and comments. Anything else, anchors and multi-line flow collections included,
makes the workflow unreadable, and every judgment on it is flagged uncertain rather than
guessed.

A job counts as running, or reporting skipped, on every PR only when its workflow is
triggered by `pull_request` or `pull_request_target` with no path filter, no branch filter
that could leave out a PR into the default branch, and activity types that include opened,
synchronize and reopened. A job-level `if:` reports skipped, so it counts. A branch filter
holding a `!` pattern is uncertain, since GitHub applies it after a positive match. A matrix, a
reusable workflow, a computed name or a block scalar the reader skipped leaves the check's name
in doubt, so it is flagged uncertain.

Each job of a workflow triggered by `pull_request` or `pull_request_target` gets a `checkout`
fact, kept apart from the check-name `uncertain` flag; jobs of other workflows get null. Its
`ref` is `merge_commit` when no `actions/checkout` step sets a ref under `pull_request` alone,
since GitHub then tests its synthetic merge commit rather than the PR head, so it covers the
unit and integration commands the job runs on that commit and no exact-head or
merge-base-sensitive command; `pr_head` when every
one sets exactly `ref: ${{ github.event.pull_request.head.sha }}`, and under `pull_request_target`
also `allow-unsafe-pr-checkout: true`; and `uncertain` otherwise: no checkout step, a reusable
workflow, a job with `if:`, another repository, any other or computed ref, a checkout step with
`if:` or `continue-on-error`, checkouts that disagree, a default checkout under
`pull_request_target`, which takes the base branch, or a head checkout there without that
opt-in, which `actions/checkout` refuses for a fork PR since July 2026. Checkout reasons
and the reasons a workflow is unreadable never quote its text. Only `actions/checkout` steps
are read: a later `run` step that changes the checked-out commit is not seen, so the fact can
be wrong in either direction.
An unreadable workflow lists no jobs, so none of its jobs has the fact.
"""

import re

PR_EVENTS = ("pull_request", "pull_request_target")
DEFAULT_TYPES = ("opened", "synchronize", "reopened")
_SECRET = re.compile(r"secrets\s*\.\s*([A-Za-z_][A-Za-z0-9_]*)|secrets\s*\[\s*['\"]([^'\"]+)['\"]\s*\]")
_GLOB = re.compile(r"[*?\[\]!+]")
_BLOCK_SCALAR = re.compile(r"^[|>][+-]?[0-9]?[+-]?$")
_CHECKOUT = re.compile(r"^actions/checkout@")
_HEAD_SHA = re.compile(r"^\$\{\{\s*github\.event\.pull_request\.head\.sha\s*\}\}$")
BLOCK = "<block>"


class Unreadable(Exception):
    pass


def _strip_comment(line):
    quote = None
    for index, char in enumerate(line):
        if quote:
            if char == quote:
                quote = None
        elif char in "'\"":
            quote = char
        elif char == "#" and (index == 0 or line[index - 1] in " \t"):
            return line[:index].rstrip()
    return line.rstrip()


def _lines(text):
    """[(indent, content)] without blank lines, comments or block scalars' bodies."""
    out = []
    raw = text.replace("\r\n", "\n").split("\n")
    index = 0
    while index < len(raw):
        line = raw[index]
        index += 1
        if "\t" in line[: len(line) - len(line.lstrip())]:
            raise Unreadable("a tab in indentation")
        content = _strip_comment(line)
        if not content.strip() or content.strip() in ("---", "..."):
            continue
        indent = len(content) - len(content.lstrip(" "))
        content = content.strip()
        value = content.split(": ", 1)[1].strip() if ": " in content else content[1:].strip() if content.startswith("- ") else ""
        if _BLOCK_SCALAR.match(value):
            body = []
            while index < len(raw) and (not raw[index].strip() or len(raw[index]) - len(raw[index].lstrip(" ")) > indent):
                body.append(raw[index].strip())
                index += 1
            texts = [line for line in body if line]
            # _unquote takes the text between the outer quotes as it stands, so any text fits.
            text = texts[0] if "-" in value and len(texts) == 1 else BLOCK
            content = content[: len(content) - len(value)] + '"%s"' % text
        out.append((indent, content))
    return out


def _unquote(text):
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "'\"":
        return text[1:-1]
    return text


def _scalar(text):
    text = text.strip()
    if text.startswith(("&", "*", "!")):
        raise Unreadable("an anchor, alias or tag")
    if text.startswith("["):
        if not text.endswith("]"):
            raise Unreadable("a flow sequence over several lines")
        inner = text[1:-1].strip()
        if any(c in inner for c in "[]{}"):
            raise Unreadable("a nested flow collection")
        return [_unquote(part.strip()) for part in inner.split(",") if part.strip()] if inner else []
    if text.startswith("{"):
        if text == "{}":
            return {}
        raise Unreadable("a flow mapping")
    return _unquote(text)


def _key(content):
    if content.startswith(("'", '"')):
        end = content.find(content[0], 1)
        if end < 0 or content[end + 1:end + 2] != ":":
            raise Unreadable("a quoted key")
        return content[1:end], content[end + 2:].strip()
    if ":" not in content or (not content.endswith(":") and ": " not in content):
        raise Unreadable("a line that is neither a key nor an item")
    key, _, rest = content.partition(": ") if ": " in content else (content[:-1], "", "")
    return key.strip(), rest.strip()


def _node(lines, index, indent):
    if lines[index][1] == "-" or lines[index][1].startswith("- "):
        return _sequence(lines, index, indent)
    return _mapping(lines, index, indent)


def _child(lines, index, indent, sequence_ok):
    """The block value after a key at indent, starting at lines[index]; (value, next index)."""
    if index < len(lines):
        child_indent, content = lines[index]
        if child_indent > indent or (sequence_ok and child_indent == indent and (content == "-" or content.startswith("- "))):
            return _node(lines, index, child_indent)
    return None, index


def _mapping(lines, index, indent):
    found = {}
    while index < len(lines) and lines[index][0] == indent:
        content = lines[index][1]
        if content == "-" or content.startswith("- "):
            break
        key, rest = _key(content)
        if key in found:
            raise Unreadable("a repeated key")
        index += 1
        if rest:
            found[key] = _scalar(rest)
        else:
            found[key], index = _child(lines, index, indent, True)
    if index < len(lines) and lines[index][0] > indent:
        raise Unreadable("uneven indentation")
    return found, index


def _sequence(lines, index, indent):
    found = []
    while index < len(lines) and lines[index][0] == indent and (lines[index][1] == "-" or lines[index][1].startswith("- ")):
        rest = lines[index][1][1:]
        stripped = rest.strip()
        if not stripped:
            value, index = _child(lines, index + 1, indent, False)
            found.append(value)
            continue
        inner = indent + 1 + len(rest) - len(rest.lstrip(" "))
        is_mapping = not stripped.startswith(("'", '"', "[", "{")) and (stripped.endswith(":") or ": " in stripped)
        if is_mapping:
            lines = lines[:index] + [(inner, stripped)] + lines[index + 1:]
            value, index = _mapping(lines, index, inner)
            found.append(value)
        else:
            found.append(_scalar(stripped))
            index += 1
    return found, index


def read(text):
    """A workflow's top-level mapping; Unreadable when it is outside the subset."""
    lines = _lines(text)
    if not lines:
        raise Unreadable("an empty file")
    value, index = _node(lines, 0, lines[0][0])
    if index != len(lines) or not isinstance(value, dict):
        raise Unreadable("content the reader can't place")
    return value


def triggers(document):
    """{event: filters or None} from a workflow's `on`."""
    on = document.get("on", document.get(True))
    if isinstance(on, str):
        return {on: None}
    if isinstance(on, list):
        return dict((event, None) for event in on)
    if isinstance(on, dict):
        return dict((event, filters if isinstance(filters, dict) else None) for event, filters in on.items())
    return {}


def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def pr_coverage(events, default_branch):
    """(every PR: True, False or None, reasons) for a workflow's triggers."""
    best, reasons = False, []
    candidates = [event for event in PR_EVENTS if event in events]
    if not candidates:
        return False, ["not triggered by pull_request or pull_request_target"]
    for event in candidates:
        filters = events[event] or {}
        verdict, why = True, []
        for key in ("paths", "paths-ignore"):
            if key in filters:
                verdict = False
                why.append("%s has a %s filter, so it doesn't run when no path matches" % (event, key))
        branches = _as_list(filters.get("branches"))
        if "branches" in filters:
            if any(b.startswith("!") for b in branches):
                verdict = None if verdict else verdict
                why.append("%s's branch filter %s holds a negation, which may leave out %s" % (event, branches, default_branch))
            elif default_branch in branches or "**" in branches:
                pass
            elif any(_GLOB.search(b) for b in branches):
                verdict = None if verdict else verdict
                why.append("%s's branch filter %s may leave out %s" % (event, branches, default_branch))
            else:
                verdict = False
                why.append("%s's branch filter %s leaves out %s" % (event, branches, default_branch))
        ignored = _as_list(filters.get("branches-ignore"))
        if default_branch in ignored:
            verdict = False
            why.append("%s ignores %s" % (event, default_branch))
        elif any(_GLOB.search(b) for b in ignored):
            verdict = None if verdict else verdict
            why.append("%s's branches-ignore %s may cover %s" % (event, ignored, default_branch))
        if "types" in filters:
            missing = [t for t in DEFAULT_TYPES if t not in _as_list(filters["types"])]
            if missing:
                verdict = False
                why.append("%s's types leave out %s" % (event, ", ".join(missing)))
        if verdict is True:
            return True, ["%s, with no filter that leaves a PR out" % event]
        if verdict is None:
            best = None
        reasons.extend(why)
    return best, reasons


def checkout(job, events):
    """One PR job's checkout fact: {"ref": "merge_commit", "pr_head" or "uncertain", "reasons": [...]}."""
    def uncertain(reason):
        return {"ref": "uncertain", "reasons": [reason]}
    if "uses" in job:
        return uncertain("a reusable workflow checks out in the called workflow")
    if "if" in job:
        return uncertain("the job has an `if:`, so it may not run on a PR")
    steps = job.get("steps") if isinstance(job.get("steps"), list) else []
    found = [step for step in steps if isinstance(step, dict) and isinstance(step.get("uses"), str)
             and _CHECKOUT.match(step["uses"])]
    if not found:
        return uncertain("no actions/checkout step the reader recognizes")
    refs = set()
    for step in found:
        if "if" in step or "continue-on-error" in step:
            return uncertain("a checkout step has an `if:` or `continue-on-error`, so it may not take effect")
        given = step.get("with") if isinstance(step.get("with"), dict) else {}
        if "repository" in given:
            return uncertain("a checkout step names another repository")
        ref = given.get("ref")
        if ref in (None, ""):
            refs.add("default")
        elif isinstance(ref, str) and _HEAD_SHA.match(ref):
            # Since July 2026 actions/checkout refuses a fork PR's head under pull_request_target
            # unless the step opts in, so a fork PR's job would fail before its commands run.
            if "pull_request_target" in events and given.get("allow-unsafe-pr-checkout") != "true":
                return uncertain("under pull_request_target actions/checkout refuses a fork PR's head unless "
                                 "the step sets `allow-unsafe-pr-checkout: true`")
            refs.add("head")
        else:
            # Never echo the ref: a workflow's literal text could hold a credential.
            return uncertain("a checkout ref is neither the default nor the PR head SHA")
    if len(refs) > 1:
        return uncertain("its checkout steps disagree on the ref")
    if refs == {"head"}:
        return {"ref": "pr_head", "reasons": ["actions/checkout sets ref to the PR head SHA"]}
    if "pull_request_target" in events:
        return uncertain("under pull_request_target a checkout with no ref takes the base branch, not the PR")
    return {"ref": "merge_commit", "reasons": [
        "actions/checkout with no ref tests GitHub's synthetic merge commit, so it covers unit and "
        "integration commands the job runs but no exact-head or merge-base-sensitive command"]}


def secrets(text):
    """The Actions secrets a workflow references, GITHUB_TOKEN excluded, and whether it passes them all on."""
    names = set()
    for match in _SECRET.finditer(text):
        name = match.group(1) or match.group(2)
        if name.upper() != "GITHUB_TOKEN":
            names.add(name)
    inherit = bool(re.search(r"(?m)^\s*secrets:\s*inherit\s*$", text))
    return sorted(names), inherit


def inspect(path, text, default_branch):
    """One workflow's facts."""
    names, inherit = secrets(text)
    facts = {"path": path, "secrets": names, "secrets_inherit": inherit}
    try:
        document = read(text)
    except Unreadable as error:
        facts.update({"readable": False, "reason": str(error), "triggers": None, "jobs": [],
                      "uncertain": ["the generator's reader can't read this workflow: %s" % error]})
        return facts
    events = triggers(document)
    every, reasons = pr_coverage(events, default_branch)
    jobs = []
    for job_id, job in sorted((document.get("jobs") or {}).items()):
        job = job if isinstance(job, dict) else {}
        name = job.get("name") if isinstance(job.get("name"), str) else job_id
        entry = {"id": job_id, "name": name, "every_pr": every, "reasons": list(reasons), "uncertain": every is None,
                 "checkout": checkout(job, events) if any(event in events for event in PR_EVENTS) else None}
        flags = []
        if name == BLOCK:
            entry["name"] = job_id
            flags.append("its name is a block scalar the reader didn't take as one line of text")
        if "${{" in name:
            flags.append("its name is computed")
        if isinstance(job.get("strategy"), dict) and "matrix" in job["strategy"]:
            flags.append("a matrix names its checks after their values")
        if "uses" in job:
            flags.append("a reusable workflow names its checks after the called jobs")
        if flags:
            entry["uncertain"] = True
            entry["reasons"].extend("the check's name is uncertain: %s" % flag for flag in flags)
        if "if" in job and every:
            entry["reasons"].append("its `if:` reports skipped when false, which counts")
        jobs.append(entry)
    facts.update({"readable": True, "triggers": events, "jobs": jobs, "uncertain": [j["id"] for j in jobs if j["uncertain"]]})
    return facts
