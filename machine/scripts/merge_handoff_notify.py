#!/usr/bin/env python3
"""Optional merge-handoff Bark notification wrapper (ticket #520).

Reads one JSON payload on stdin from a version 10+ handoff confirmation and,
only when that confirmation requires a manual Maintainer merge, sends one
concise Apple Watch push through the local `bark-notify` utility. It writes
nothing to stdout ever; every failure degrades to at most one redacted
single-line diagnostic on stderr and exit code 0, so a handoff is never
blocked. Credentials never reach argv, stdin or disk: `bark-notify` reads
the macOS Keychain itself.

Environment (all optional, for habit and for offline tests):
  GOVERNANCE_BARK_NOTIFY                    bark-notify path or PATH name
  GOVERNANCE_MERGE_HANDOFF_NOTIFY_DISABLE   set to disable notifications
  GOVERNANCE_MERGE_HANDOFF_NOTIFY_SANDBOX   set to also notify for sandboxes
  GOVERNANCE_MERGE_HANDOFF_NOTIFY_DIR       dedup directory override
  GOVERNANCE_MERGE_HANDOFF_NOTIFY_TIMEOUT   bark-notify timeout seconds (<= 18)
"""

import fcntl
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys

# The shared output redactor, beside this script in a checkout
# (generator/govern-repository/scripts) and in the installed layout
# (~/.agents/skills/govern-repository/scripts).
_HERE = os.path.dirname(os.path.abspath(__file__))
for _candidate in (
    os.path.join(_HERE, "..", "..", "generator", "govern-repository", "scripts"),
    os.path.join(_HERE, "..", "..", "..", "skills", "govern-repository", "scripts"),
):
    if os.path.isfile(os.path.join(_candidate, "govlib", "secrets.py")):
        sys.path.insert(0, os.path.realpath(_candidate))
        break

try:
    from govlib.secrets import redact  # noqa: E402
except Exception:
    # A broken generator install must not break the caller: exit 0 silently,
    # like every other degradation path in this wrapper.
    raise SystemExit(0)


SCHEMA_VERSION = 1
MAX_PAYLOAD_BYTES = 3900
DEFAULT_TIMEOUT = 18.0
SANDBOXES = ("habit130/governance-sandbox", "habit130/governance-sandbox-private")
BARK_ENV = "GOVERNANCE_BARK_NOTIFY"
DISABLE_ENV = "GOVERNANCE_MERGE_HANDOFF_NOTIFY_DISABLE"
SANDBOX_ENV = "GOVERNANCE_MERGE_HANDOFF_NOTIFY_SANDBOX"
DIR_ENV = "GOVERNANCE_MERGE_HANDOFF_NOTIFY_DIR"
TIMEOUT_ENV = "GOVERNANCE_MERGE_HANDOFF_NOTIFY_TIMEOUT"
_RISKS = ("low", "medium", "high")


def _enabled(env, name):
    return env.get(name) not in (None, "", "0")


def _timeout(env):
    try:
        value = float(env.get(TIMEOUT_ENV, ""))
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT
    if not value > 0:  # also rejects NaN, whose comparisons are all false
        return DEFAULT_TIMEOUT
    # The override exists for offline tests; production stays at the hard 18s.
    return min(max(value, 0.1), DEFAULT_TIMEOUT)


def _find_bark(env):
    """The bark-notify executable, or None when this machine has none."""
    override = env.get(BARK_ENV)
    if override:
        if "/" in override:
            found = override if os.path.isabs(override) else os.path.join(os.getcwd(), override)
        else:
            found = shutil.which(override, path=env.get("PATH", ""))
        if found and os.path.isfile(found) and os.access(found, os.X_OK):
            return found
        return None
    found = shutil.which("bark-notify", path=env.get("PATH", ""))
    if found:
        return found
    home = env.get("HOME") or os.path.expanduser("~")
    for base in (os.path.join(home, ".local", "bin"), os.path.join(home, "bin"),
                 "/opt/homebrew/bin", "/usr/local/bin"):
        path = os.path.join(base, "bark-notify")
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def _dedup_dir(env):
    """The user-owned 0700 dedup directory, or None when it cannot be trusted."""
    override = env.get(DIR_ENV)
    root = override if override else os.path.join("/tmp", "governance-merge-handoff-notify-%d" % os.getuid())
    try:
        os.makedirs(root, mode=0o700, exist_ok=True)
        info = os.lstat(root)
    except OSError:
        return None
    if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
            or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700):
        return None
    return root


def _marker(directory, repository, pr, head_sha):
    key = "%s\0%d\0%s" % (repository.casefold(), pr, head_sha)
    return os.path.join(directory, hashlib.sha256(key.encode("utf-8")).hexdigest() + ".notified")


def _truncated(text, limit):
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    return encoded[:max(limit, 0)].decode("utf-8", "ignore")


def _payload(repository, pr, head_sha, risk_tier, title, url):
    # PR text never leads a positional argument and never crowds out the fields
    # habit needs to act: fixed fields first, then the title in the room left.
    short = redact(repository.rsplit("/", 1)[-1])
    heading = "Merge handoff: %s#%d (%s)" % (short, pr, risk_tier)
    fixed = "%s %s" % (head_sha[:7], redact(url))
    room = MAX_PAYLOAD_BYTES - len(heading.encode("utf-8")) - len(fixed.encode("utf-8")) - 1
    if room < 0:
        # A pathological repository or URL alone overflows the cap; heading and
        # body share the budget so their sum still never exceeds it.
        body = _truncated(fixed, MAX_PAYLOAD_BYTES)
        return _truncated(heading, MAX_PAYLOAD_BYTES - len(body.encode("utf-8"))), body
    shown = _truncated(redact(title), room)
    body = ("%s\n%s" % (fixed, shown)) if shown else fixed
    return heading, body


def _diagnose(message, detail=""):
    detail = " ".join(str(detail).split())
    text = "merge-handoff-notify: %s" % message
    if detail:
        text += ": " + detail
    try:
        sys.stderr.write(redact(text) + "\n")
    except OSError:
        pass


def _validated(data):
    """(repository, pr, head_sha, risk_tier, title, url) or None to skip silently."""
    version = data.get("schema_version") if isinstance(data, dict) else None
    if not isinstance(data, dict) or isinstance(version, bool) \
            or not isinstance(version, int) or version != SCHEMA_VERSION:
        return None
    if data.get("manual_merge_required") is not True:
        return None
    repository, pr, head_sha = data.get("repository"), data.get("pr"), data.get("head_sha")
    risk_tier, title, url = data.get("risk_tier"), data.get("title"), data.get("url")
    if not isinstance(repository, str) or "/" not in repository or repository.startswith("/") \
            or repository.endswith("/") or any(c.isspace() for c in repository):
        return None
    if not isinstance(pr, int) or isinstance(pr, bool) or pr < 1:
        return None
    if not isinstance(head_sha, str) or not head_sha or len(head_sha) > 128:
        return None
    if risk_tier not in _RISKS:
        return None
    if not isinstance(title, str) or not title or not isinstance(url, str) or not url:
        return None
    return repository, pr, head_sha, risk_tier, title, url


def _run(env):
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    except ValueError:
        return 0
    fields = _validated(data)
    if fields is None or _enabled(env, DISABLE_ENV):
        return 0
    repository, pr, head_sha, risk_tier, title, url = fields
    if repository.casefold() in SANDBOXES and not _enabled(env, SANDBOX_ENV):
        return 0
    bark = _find_bark(env)
    if bark is None:
        return 0
    directory = _dedup_dir(env)
    if directory is None:
        return 0
    heading, body = _payload(repository, pr, head_sha, risk_tier, title, url)
    marker = _marker(directory, repository, pr, head_sha)
    try:
        lock = open(os.path.join(directory, "lock"), "a")
    except OSError:
        return 0
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if os.path.exists(marker):
                return 0
            try:
                result = subprocess.run(
                    [bark, heading, body, "--target", "watch"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE, timeout=_timeout(env),
                )
            except subprocess.TimeoutExpired:
                _mark(directory, repository, pr, head_sha)
                _diagnose("推送结果不确定（超时），已记录去重标记，不再重试")
                return 0
            except OSError:
                return 0
            detail = result.stderr.decode("utf-8", "replace") if result.stderr else ""
            if result.returncode == 0:
                _mark(directory, repository, pr, head_sha)
            elif result.returncode == 2:
                _mark(directory, repository, pr, head_sha)
                _diagnose("推送结果不确定，已记录去重标记，不再重试", detail)
            else:
                _diagnose("bark-notify 失败（exit %d）" % result.returncode, detail)
            return 0
        except OSError:
            return 0


def _mark(directory, repository, pr, head_sha):
    key = "%s\0%d\0%s" % (repository.casefold(), pr, head_sha)
    name = hashlib.sha256(key.encode("utf-8")).hexdigest() + ".notified"
    try:
        with open(os.path.join(directory, name), "w") as handle:
            handle.write("\n")
    except OSError:
        pass


def main():
    try:
        return _run(os.environ)
    except Exception:  # a notification must never block or leak into a handoff
        return 0


if __name__ == "__main__":
    sys.exit(main())
