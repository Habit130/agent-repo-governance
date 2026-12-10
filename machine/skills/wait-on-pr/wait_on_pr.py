"""A bounded, read-only GitHub wait with one desktop completion notice."""

import argparse
from collections import Counter
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid


DURATIONS = {"codex": 30 * 60, "copilot": 15 * 60, "role": 50 * 60, "merge": 50 * 60}
IDENTITIES = {"codex": "CODEX_THREAD_ID", "antigravity": "ANTIGRAVITY_CONVERSATION_ID",
              "claude": "CLAUDE_CODE_SESSION_ID", "dsh": "DSH_SESSION_ID",
              "opencode": "OPENCODE_SESSION_ID"}
# Harnesses whose session id is an opaque token, never printed; the rest carry a UUID thread.
OPAQUE = ("dsh", "opencode")
# The 50-minute waits stay inside a one-hour server-side prompt cache, so the one notice a
# deadline sends resumes the session on warm cache. Polls start fast and back off to five
# minutes. Wall-clock time counts a suspended machine toward the deadline.
BACKOFF = (15, 30, 60, 120, 240, 300)
# A role wait may name whose round it waits for; merge waits use their own filter.
DIRECTIONS = {"review": "Builder waiting for Reviewer", "builder": "Reviewer waiting for Builder"}
MACHINE_ACCOUNT = "Habit098"
CODEX = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"


class ReadFailure(Exception):
    """A fixed diagnostic safe to include in a notice."""


class WrongAccount(ReadFailure):
    """The active GitHub login differs from the machine's agent account."""


class Replaced(Exception):
    """The original wait lost its registration during a paginated read."""


PAGE = "pageInfo { hasNextPage endCursor } nodes"
REVIEW = "id state lastEditedAt"
THREAD_COMMENT = "id lastEditedAt"
COMMENT = "id lastEditedAt author { login } body"
THREAD = "id isResolved comments(first: 100) { %s { %s } }" % (PAGE, THREAD_COMMENT)
QUERY = """
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    owner { login }
    pullRequest(number: $number) {
      id state headRefOid
      commits(last: 1) { nodes { commit { oid status { contexts { id context state } } } } }
      reviews(first: 100) { %s { %s } }
      reviewThreads(first: 100) { %s { %s } }
      comments(first: 100) { %s { %s } }
    }
  }
}""" % (PAGE, REVIEW, PAGE, THREAD, PAGE, COMMENT)


def snapshot(fetch, repository, number, active=lambda: True):
    def request(query, variables):
        if not active():
            raise Replaced()
        return fetch(query, variables)

    owner, repo = repository.split("/")
    root = request(QUERY, {"owner": owner, "repo": repo, "number": number})["repository"]
    pr = root["pullRequest"]
    state = pr["state"]
    if state in ("MERGED", "CLOSED"):
        return {"state": state}
    if state != "OPEN":
        raise ValueError("unknown PR state")

    def nodes(parent, typename, field, selection):
        result = parent[field]
        cursors = set()
        while True:
            yield from result["nodes"]
            info = result["pageInfo"]
            if not info["hasNextPage"]:
                return
            cursor = info["endCursor"]
            if not cursor or cursor in cursors:
                raise ValueError("incomplete GitHub page")
            cursors.add(cursor)
            query = """query($id: ID!, $after: String!) {
              node(id: $id) { ... on %s { %s(first: 100, after: $after) { %s { %s } } } }
            }""" % (typename, field, PAGE, selection)
            result = request(query, {"id": parent["id"], "after": cursor})["node"][field]

    def thread_comments(parent):
        return {c["id"]: c["lastEditedAt"]
                for c in nodes(parent, "PullRequestReviewThread", "comments", THREAD_COMMENT)}

    commit, = pr["commits"]["nodes"]
    commit = commit["commit"]
    if commit["oid"] != pr["headRefOid"]:
        raise ValueError("head changed during read")
    statuses = [] if commit["status"] is None else commit["status"]["contexts"]
    return {
        "state": state, "head": commit["oid"], "owner": root["owner"]["login"],
        "statuses": {s["context"]: (s["id"], s["state"]) for s in statuses},
        "reviews": {r["id"]: (r["state"], r["lastEditedAt"])
                    for r in nodes(pr, "PullRequest", "reviews", REVIEW)},
        "threads": {t["id"]: (t["isResolved"], thread_comments(t))
                    for t in nodes(pr, "PullRequest", "reviewThreads", THREAD)},
        "comments": {c["id"]: {"edited": c["lastEditedAt"],
                               "author": (c.get("author") or {}).get("login") or "",
                               "first": first_line(c["body"]), "body": c["body"]}
                     for c in nodes(pr, "PullRequest", "comments", COMMENT)},
    }


def first_line(body):
    lines = (body or "").splitlines()
    return lines[0].strip() if lines else ""


def added_or_edited(baseline, current, author=None, test=None):
    """Whether a top-level comment appeared or changed, optionally by author and marker."""
    for identifier, comment in current["comments"].items():
        if identifier in baseline["comments"] and baseline["comments"][identifier] == comment:
            continue
        if author is not None and comment["author"] != author:
            continue
        if test is not None and not test(comment):
            continue
        return True
    return False


def governed_author(current, comment):
    """Only the machine agent account or the repository owner can signal a handoff."""
    login = comment["author"].casefold()
    return login in (MACHINE_ACCOUNT.casefold(), current["owner"].casefold())


def merge_summary(comment):
    return "merge summary" in comment["first"].casefold()


# The governed Evidence comment opens with a head marker (`Head: <sha>`) or an Evidence
# heading; its body then names the head it is bound to.
EVIDENCE_MARKER = re.compile(r"(?i)^[^a-z0-9]*(?:evidence|head\b)")


def evidence_for(comment, head):
    """A Builder Evidence comment bound to head: a header marker plus the head SHA."""
    if EVIDENCE_MARKER.search(comment["first"]) is None:
        return False
    return re.search(r"(?<![0-9a-f])%s(?![0-9a-f])" % re.escape(head), comment["body"]) is not None


def event(baseline, current, readiness="broad"):
    if current["state"] != "OPEN":
        return current["state"].lower()
    if baseline is None:
        return None
    if readiness == "broad":
        if any(current[key] != baseline[key] for key in ("head", "statuses", "reviews", "threads")):
            return "change"
        if added_or_edited(baseline, current):
            return "change"
    elif readiness == "review":
        # Builder waiting for Reviewer: only the Reviewer's final status, its summary or
        # an owner write is atomic. Mid-round reviews and replies stay silent.
        if baseline["statuses"].get("Reviewer") != current["statuses"].get("Reviewer"):
            return "change"
        if added_or_edited(baseline, current, author=current["owner"]):
            return "change"
        if added_or_edited(baseline, current,
                           test=lambda c: governed_author(current, c) and merge_summary(c)):
            return "change"
    elif readiness == "builder":
        # Reviewer waiting for Builder: the head-bound Evidence update is the round's finish.
        if added_or_edited(baseline, current,
                           test=lambda c: governed_author(current, c) and evidence_for(c, current["head"])):
            return "change"
        if added_or_edited(baseline, current, author=current["owner"]):
            return "change"
    elif readiness == "merge":
        if any(current[key] != baseline[key] for key in ("head", "statuses", "reviews")):
            return "change"
        if added_or_edited(baseline, current, author=current["owner"]):
            return "change"
    else:
        raise ValueError("unknown readiness %s" % readiness)
    return None


class Slot:
    """One registration per chat and PR, across worktrees. Replacements never signal a PID."""

    def __init__(self, root, repo, number, thread, harness="codex"):
        self.pr = "%s#%d" % (repo.lower(), number)
        self.thread = thread
        self.harness = harness
        # Preserve existing Codex registrations during an install/upgrade.
        identity = thread if harness == "codex" else harness + ":" + thread
        key = hashlib.sha256((identity + "/" + self.pr).encode()).hexdigest()
        self.directory = root / key
        self.directory.mkdir(mode=0o700, exist_ok=True)
        self.active = self.directory / "active"

    @contextmanager
    def locked(self):
        with (self.directory / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def current(self):
        try:
            return self.active.read_text()
        except FileNotFoundError:
            return ""

    def receipt(self, nonce):
        return self.directory / (nonce + ".json")

    @staticmethod
    def write(path, text):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(text)
        tmp.replace(path)

    def start(self):
        with self.locked():
            nonce = str(uuid.uuid4())
            self.write(self.active, nonce)
            return nonce

    def stop(self, notice=None, registration=None):
        with self.locked():
            if registration is not None and self.current() != registration:
                return "late or duplicate"
            result = "stopped"
            if notice is not None:
                if self.current() != notice or not self.receipt(notice).is_file():
                    return "late or duplicate"
                result = json.loads(self.receipt(notice).read_text())["event"]
            self.write(self.active, "")
            return result

    def deliver(self, nonce, kind, reason, failures, send):
        with self.locked():
            receipt = self.receipt(nonce)
            if self.current() != nonce or receipt.exists():
                return
            record = {"pr": self.pr, "wait": kind, "event": reason, "nonce": nonce,
                      "attempted_at": time.time(), "read_failures": dict(failures),
                      "outcome": "attempt started; result unknown"}
            self.write(receipt, json.dumps(record))
            message = "wait-on-pr %s event=%s nonce=%s" % (self.pr, reason, nonce)
            if failures:
                message += " (read failures: %s)" % ", ".join(
                    "%s x%d" % item for item in sorted(failures.items()))
            try:
                record["outcome"] = send(message)
            except subprocess.TimeoutExpired:
                record["outcome"] = "queue timeout; delivery unknown"
            except OSError:
                record["outcome"] = "queue could not run"
            self.write(receipt, json.dumps(record))


def watch(slot, kind, read, send, clock=time.time, sleep=time.sleep, readiness="broad"):
    nonce = slot.start()
    print("Registration nonce=%s" % nonce, flush=True)
    next_read = clock()
    deadline = next_read + DURATIONS[kind]
    failures = Counter()
    baseline = None
    interval = 0

    def active():
        return slot.current() == nonce

    while active():
        now = clock()
        if now >= deadline:
            slot.deliver(nonce, kind, "deadline", failures, send)
            break
        if now < next_read:
            # Short chunks keep a replacement, a stop and the deadline noticeable while asleep.
            sleep(min(2, next_read - now, deadline - now))
            continue
        next_read = now + BACKOFF[min(interval, len(BACKOFF) - 1)]
        interval += 1
        try:
            current = read(deadline, active)
        except Replaced:
            break
        except ReadFailure as error:
            if clock() >= deadline:
                continue
            if baseline is None and isinstance(error, WrongAccount):
                raise
            failures[str(error)] += 1
            if baseline is None:
                print("Baseline unavailable (%s); retrying at the next interval." % error, flush=True)
            continue
        if clock() >= deadline or not active():
            continue
        if baseline is None:
            if failures:
                print("Recheck GitHub for activity during baseline recovery.", flush=True)
            harness_name = getattr(slot, "harness", None)
            where = "%s session" % harness_name if harness_name in OPAQUE else "thread " + slot.thread
            print("Armed %s for %s in %s, nonce %s" % (slot.pr, kind, where, nonce), flush=True)
        reason = event(baseline, current, readiness)
        if reason:
            slot.deliver(nonce, kind, reason, failures, send)
            break
        if baseline is None:
            baseline = current
    return nonce


def github_cli(env):
    config = Path(env.get("XDG_CONFIG_HOME") or Path(env["HOME"]) / ".config") / "gh"
    override = env.get("GH_CONFIG_DIR")
    token_names = {"GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN"}
    if token_names.intersection(env) or (override and Path(override).resolve() != config.resolve()):
        raise ValueError("use the machine agent account without authentication overrides")
    # The approved process runs an installed executable outside the worktree.
    gh = shutil.which("gh", path=os.defpath + ":/opt/homebrew/bin:/usr/local/bin")
    if gh is None:
        raise ValueError("gh unavailable in the system or Homebrew bin directories")
    return gh


def github_read(gh, repo, number, deadline, active=lambda: True, clock=time.monotonic):
    def api(arguments, data=None):
        if not active():
            raise Replaced()
        remaining = deadline - clock()
        if remaining <= 0:
            raise ReadFailure("GitHub timeout")
        try:
            response = subprocess.run(
                [gh, "api", "--hostname", "github.com"] + arguments, input=data, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd="/", timeout=min(30, remaining))
        except subprocess.TimeoutExpired:
            raise ReadFailure("GitHub timeout")
        except OSError:
            raise ReadFailure("gh unavailable")
        if clock() >= deadline:
            raise ReadFailure("GitHub timeout")
        if response.returncode:
            raise ReadFailure("gh exit %d" % response.returncode)
        return response.stdout

    if api(["user", "--jq", ".login"]).strip().casefold() != MACHINE_ACCOUNT.casefold():
        raise WrongAccount("GitHub is not using the machine agent account")

    def fetch(query, variables):
        payload = json.loads(api(["graphql", "--input", "-"], json.dumps({"query": query, "variables": variables})))
        if payload.get("errors"):
            raise ReadFailure("GitHub query failed")
        return payload["data"]

    try:
        return snapshot(fetch, repo, number, active)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ReadFailure("incomplete GitHub response")


def private_root():
    # The sandbox and the approved terminal share this directory even with different TMPDIRs.
    root = Path("/tmp") / ("governance-wait-on-pr-%d" % os.getuid())
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("wait directory is not private")
    return root


def print_notice(message):
    try:
        print(message, flush=True)
    except OSError:
        return "print failed; delivery unknown"
    return "printed; resume unconfirmed"


def codex_queue(thread):
    help_text = subprocess.run([CODEX, "queue", "--help"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               text=True, timeout=10)
    if help_text.returncode or not all(flag in help_text.stdout for flag in ("--thread", "--message", "--resume")):
        raise ValueError("bundled queue unavailable; use the current Codex wait")

    def send(message):
        result = subprocess.run([CODEX, "queue", "--thread", thread, "--message", message, "--resume"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        if result.returncode:
            return "queue exit %d; delivery unknown" % result.returncode
        return "queue exited 0; resume unconfirmed"

    return send


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for action in ("read", "stop", "arm"):
        sub = subs.add_parser(action)
        sub.add_argument("repo", metavar="OWNER/REPO")
        sub.add_argument("number", type=int, metavar="PR")
        if action in ("arm", "stop"):
            sub.add_argument("--harness", choices=IDENTITIES, default="codex")
        if action == "stop":
            target = sub.add_mutually_exclusive_group()
            target.add_argument("--notice", type=uuid.UUID)
            target.add_argument("--registration", type=uuid.UUID)
        if action == "arm":
            sub.add_argument("kind", choices=DURATIONS)
            sub.add_argument("--direction", choices=DIRECTIONS)
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", args.repo) or args.number < 1:
        parser.error("expected OWNER/REPO and a positive PR number")

    if args.action == "read":
        facts = github_read(github_cli(os.environ), args.repo, args.number, time.monotonic() + 60)
        print("%s#%d %s" % (args.repo, args.number, facts["state"].lower()))
        return

    harness = args.harness
    present = {name for name, key in IDENTITIES.items() if key in os.environ}
    if present != {harness}:
        parser.error("expected only %s for this wait" % IDENTITIES[harness])
    raw = os.environ[IDENTITIES[harness]]
    if harness in OPAQUE:
        if re.fullmatch(r"[A-Za-z0-9_-]+", raw) is None:
            parser.error("invalid %s" % IDENTITIES[harness])
        thread = raw
    else:
        try:
            thread = str(uuid.UUID(raw))
        except ValueError:
            parser.error("invalid %s" % IDENTITIES[harness])
    if args.action == "arm" and args.direction and args.kind != "role":
        parser.error("--direction names the round a role wait hands off")

    slot = Slot(private_root(), args.repo, args.number, thread, harness)
    if args.action == "stop":
        print(slot.stop(str(args.notice) if args.notice else None,
                        str(args.registration) if args.registration else None))
        return

    gh = github_cli(os.environ)
    send = codex_queue(thread) if harness == "codex" else print_notice
    clock = time.time
    readiness = "merge" if args.kind == "merge" else (args.direction or "broad")

    def read(deadline, active):
        return github_read(gh, args.repo, args.number, deadline, active, clock)

    watch(slot, args.kind, read, send, clock=clock, sleep=time.sleep, readiness=readiness)


if __name__ == "__main__":
    try:
        main()
    except ReadFailure as error:
        sys.exit(str(error))
    except ValueError as error:
        sys.exit(str(error))
    except (OSError, subprocess.TimeoutExpired):
        sys.exit("Local waiter unavailable; report the outstanding condition.")
