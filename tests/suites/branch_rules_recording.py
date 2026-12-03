"""Replay GitHub responses against the protection command from rendered review policy."""

import base64
import json
import os
import re
import shlex
import subprocess
import tempfile
from urllib.parse import quote

import owner_support as ow
import support
from materialized_version_support import summary_section
from standins import environment


# From version 7, every failure the protection audit prints ends with the remediation the
# Merge summary writer relays to habit (merge-summary.md, Checks first, item 4; ticket #406).
RERUN = "have habit rerun the owner script"
RETRY = "check agent access and retry"
REMEDIES = (
    (r"GitHub CLI did not start", "make the GitHub CLI runnable for the agent account, then retry"),
    (r"invalid governance record", "repair it on the default branch"),
    (r"could not be verified: .* unreadable", RETRY),
    (r"private rules unavailable", "have habit renew student verification or make the repository public"),
    (r"unreadable", RETRY),
    (r"^\w+ ruleset missing$", RERUN),
    (r"^\w+ attribution ambiguous across effective IDs ",
     "have habit rename the extra same-name ruleset, then rerun the owner script"),
    (r"^\w+ #\d+: target (tag|push) \(expected branch\)$",
     "have habit rename the conflicting tag or push ruleset, then rerun the owner script"),
    (r"^\w+ #\d+: enforcement (disabled|evaluate) \(expected active\)$", "have habit re-enable the ruleset"),
    (r"^\w+ #\d+ scope \{.*\}$",
     "if it excludes the default branch, have habit correct its scope or rename it before rerunning "
     "the owner script"),
    (r"^\w+ #\d+ missing confirmed required check: ", RERUN),
    (r"^\w+ #\d+ missing [a-z_, ]+$", RERUN),
    (r"^\w+ #\d+: governance-gate.*; expected governance-gate@15368$", RERUN),
    (r"^\w+ #\d+: (current_user_can_bypass|bypass_actors) ",
     "confirm this command runs as the agent account, then have habit rerun the owner script"),
)
FACTS = (
    r"^\S+ \((public|private)\), default branch \S+$",
    r"^\w+ #\d+ active: ",
    r"^\w+ #\d+: governance-gate@15368(, governance-gate@15368)*$",
    r"^Full bypass_actors membership is hidden from non-admins and verified by the owner script\.$",
    r"^Protection verified$",
)


def remediation_failures(stdout):
    """Each printed failure without the remediation its fact calls for."""
    failures = []
    for line in stdout.splitlines():
        if any(re.search(fact, line) for fact in FACTS):
            continue
        fact, separator, remedy = line.rpartition("; remediation: ")
        expected = next((cure for pattern, cure in REMEDIES if separator and re.search(pattern, fact)), None)
        if expected is None or remedy != expected:
            failures.append(f"{line!r}: expected remediation {expected!r}")
    return failures


def record_text(names, version=6):
    header = (f"version: {version}\nagent_account: agent\nsensitive_paths:\n"
              "confirmed:\n  sensitive_paths:\n  required_checks:\n")
    return header + "".join("    - " + json.dumps(name) + "\n" for name in names)


def replay_branch_rules(self, filename, confirmed_checks=None):
    target = summary_section(self.VERSION, "Checks first")
    section = target.read(self.text(target.path))
    commands = re.findall(r"`(python3 [^`]+)`", section)
    self.assertEqual(len(commands), 1, "Checks first must give the writer the read-only command")
    command = shlex.split(commands[0])
    # Apple's Python defaults to a separate cache directory. Test in-tree caching.
    command[1:1] = ["-X", "pycache_prefix="]
    fixtures = os.path.join(support.FIXTURES, "generator")
    with open(os.path.join(fixtures, filename)) as handle:
        fixture = json.load(handle)
    with open(os.path.join(fixtures, fixture["gate_recording"])) as handle:
        gate = json.load(handle)["ruleset"]
    branch = fixture["branch"]
    # The released recordings keep their original fields. Draft replay also reads
    # the detail endpoint, with the non-admin bypass fields from the GitHub recording.
    bypass_detail = ({key: gate[key] for key in ("current_user_can_bypass", "bypass_actors")}
                     if getattr(self, "VERSION", 0) >= 7 else {})
    listed = [{"id": i, "name": name, "target": "branch", "enforcement": "active"}
              for i, name in ((41, "Gate"), (42, "Merge"), (51, "Other"))]
    for row in fixture["cases"]:
        for visibility in [row["visibility"]] if "visibility" in row else ["PUBLIC", "PRIVATE"]:
            with self.subTest(case=row["name"], visibility=visibility):
                rules = [dict(rule, ruleset_id=row.get("gate_rule_id", 41)) for rule in gate["rules"]]
                check_rule = next(rule for rule in rules if rule["type"] == "required_status_checks")
                if "checks_rule_id" in row:
                    check_rule["ruleset_id"] = row["checks_rule_id"]
                if "checks" in row:
                    check_rule["parameters"] = {"required_status_checks": row["checks"]}
                if "other_checks" in row:
                    rules.append({"type": "required_status_checks", "ruleset_id": 51,
                                  "parameters": {"required_status_checks": row["other_checks"]}})
                rules.append({"type": "update", "ruleset_id": row.get("merge_rule_id", 42)})
                ref = quote(branch, safe="")
                branch_read = ["api", "--paginate", "--slurp", *ow.api("/rules/branches/" + ref)[1:]]
                response = (ow.http_error(branch_read, row["http_error"], row.get("message", "Unavailable"))
                            if "http_error" in row else ow.ok(branch_read, [rules[:2], rules[2:]]))
                gate_meta = dict(listed[0], name=row.get("gate_name", "Gate"), target=row.get("gate_target", "branch"),
                                 enforcement=row.get("gate_enforcement", "active"))
                other_meta = dict(listed[2], name=row.get("other_name", "Other"))
                calls = [
                    ow.ok(["api", "repos/{owner}/{repo}"],
                          {"full_name": "Habit130/tally", "visibility": visibility.lower(), "default_branch": branch}),
                    ow.ok(["api", "--paginate", "--slurp", "repos/Habit130/tally/rulesets?includes_parents=false"],
                          [[gate_meta], [listed[1], other_meta]]),
                    response,
                    ow.ok(ow.api("/rulesets/41"), {**bypass_detail, "conditions": {"ref_name": {
                        "include": row.get("gate_scope", ["~DEFAULT_BRANCH"]), "exclude": []}}}),
                    ow.ok(ow.api("/rulesets/42"), {**bypass_detail, "conditions": {"ref_name": {
                        "include": ["~DEFAULT_BRANCH"], "exclude": []}}}),
                ]
                if bypass_detail:
                    calls.append(ow.ok(ow.api("/rulesets/51"), bypass_detail))
                if "confirmed_checks" in fixture or confirmed_checks is not None:
                    names = row.get("confirmed_checks", fixture.get("confirmed_checks", confirmed_checks))
                    record_call = ow.api("/contents/.github/governance/record.yml?ref=" + ref)
                    if "record_error" in row:
                        calls.append(ow.http_error(record_call, row["record_error"], "Unavailable"))
                    else:
                        record = row.get("record_text", record_text(names, version=getattr(self, "VERSION", 6)))
                        encoded = base64.b64encode(record.encode("utf-8")).decode("ascii")
                        calls.append(ow.ok(record_call, {"encoding": "base64", "content": encoded}))
                root = tempfile.mkdtemp(dir=self.tmp)
                recording = os.path.join(root, "gh.json")
                with open(recording, "w") as handle:
                    json.dump({"tool": "gh", "calls": calls}, handle)
                env = environment.environment(os.path.join(root, "scratch"), recording)
                env.pop("PYTHONDONTWRITEBYTECODE", None)
                run = subprocess.run(command, cwd=self.dest, env=env, capture_output=True, text=True)
                cache = os.path.join(self.dest, ".github", "governance", "__pycache__")
                self.assertFalse(os.path.exists(cache), "The protection audit must leave the governed tree clean")
                self.assertEqual(run.stderr, "")
                self.assertEqual(run.returncode, row["exit"], run.stdout)
                self.assertIn(branch, run.stdout)
                self.assertIn(visibility.lower(), run.stdout)
                for evidence in row["evidence"]:
                    self.assertIn(evidence, run.stdout)
                self.assertEqual("Protection verified" in run.stdout, row["exit"] == 0)
                if getattr(self, "VERSION", 0) >= 7:
                    self.assertEqual(remediation_failures(run.stdout), [], run.stdout)
