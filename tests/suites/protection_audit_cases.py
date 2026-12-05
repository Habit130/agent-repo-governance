"""Offline pairs for the effective protection audit, from the record and #41's target."""

import base64
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from branch_rules_recording import remediation_failures
import support
from govlib import record, render, store
from materialized_version_support import flat
from policy_text import Section
from owner_support import http_error, ok
from standins import environment
from target_state import target_ruleset


BRANCH = "main"
REPO = "Habit130/tally"
RULESET_IDS = {"Gate": 41, "Merge": 42}
RECORD = ".github/governance/record.yml"
EMPTY_CONFIRMED = {"sensitive_paths": [], "required_checks": [], "review_bots": []}
BYPASS_NOTE = "Full bypass_actors membership is hidden from non-admins and verified by the owner script."
FIXTURE = Path(support.FIXTURES, "parsers", "record", "plain-scalars.yml")


def required_checks(rulesets):
    return next(rule["parameters"]["required_status_checks"] for rule in rulesets["Gate"]["rules"]
                if rule["type"] == "required_status_checks")


def protection_cases(confirmed, version):
    if version >= 7:
        checks = list(dict.fromkeys(confirmed))
        target = {name: target_ruleset(name, checks) for name in RULESET_IDS}
        for fact, rulesets, missing in target_cases(target):
            # This decision belongs to the API response, outside the owner script's target.
            visible = {name: dict(detail, current_user_can_bypass="never") for name, detail in rulesets.items()}
            yield fact, visible, missing
        return

    # Released v6 retains the cases from #348.
    target = {name: target_ruleset(name) for name in RULESET_IDS}
    gate_check, = required_checks(target)
    products = [name for name in dict.fromkeys(confirmed) if name != gate_check["context"]]
    required_checks(target).extend({"context": name} for name in products)
    yield "target", target, None
    for name in products:
        changed = copy.deepcopy(target)
        required_checks(changed).remove({"context": name})
        yield name, changed, f"Gate #41 missing confirmed required check: {name};"
        # #296: a product check can also come from a configured publisher.
        bound = copy.deepcopy(target)
        next(check for check in required_checks(bound) if check["context"] == name)["integration_id"] = 42
        yield f"{name} with publisher", bound, None

    context, publisher = gate_check["context"], gate_check["integration_id"]
    for new_publisher in (None, publisher + 1):
        changed = copy.deepcopy(target)
        pinned = next(check for check in required_checks(changed) if check["context"] == context)
        if new_publisher is None:
            del pinned["integration_id"]
        else:
            pinned["integration_id"] = new_publisher
        yield f"{context} publisher {new_publisher}", changed, f"expected {context}@{publisher}"

    for name, detail in target.items():
        label = f"{name} #{RULESET_IDS[name]}"
        for index, rule in enumerate(detail["rules"]):
            changed = copy.deepcopy(target)
            del changed[name]["rules"][index]
            kind = rule["type"]
            yield f"{name} rule {kind}", changed, f"{label} missing {kind}"

        for field, value in (("target", "tag"), ("enforcement", "disabled")):
            changed = copy.deepcopy(target)
            changed[name][field] = value
            yield f"{name} {field}", changed, f"{label}: {field} {value} (expected {detail[field]})"

        for field, refs in (("include", ["refs/heads/elsewhere"]), ("exclude", [f"refs/heads/{BRANCH}"])):
            changed = copy.deepcopy(target)
            scope = changed[name]["conditions"]["ref_name"]
            scope[field] = refs
            yield f"{name} scope {field}", changed, f"{label} scope {json.dumps(scope, sort_keys=True)}"


# Each approved exemption is scoped to this ruleset, rule, parameter and JSON value.
# Checks first audits effective rule types; the owner script checks these parameter values.
OWNER_CHECKED = {
    ("Gate", "pull_request", "required_approving_review_count"): 0,
    ("Gate", "pull_request", "dismiss_stale_reviews_on_push"): False,
    ("Gate", "pull_request", "require_code_owner_review"): False,
    ("Gate", "pull_request", "require_last_push_approval"): False,
    ("Gate", "pull_request", "required_review_thread_resolution"): False,
    ("Gate", "pull_request", "allowed_merge_methods"): ["squash"],
    ("Gate", "required_status_checks", "strict_required_status_checks_policy"): False,
    ("Gate", "required_status_checks", "do_not_enforce_on_create"): False,
    ("Merge", "update", "update_allows_fetch_and_merge"): False,
}


REMOVE = object()
LISTED_UNREADABLE = f"repos/{REPO}/rulesets?includes_parents=false unreadable response"
EFFECTIVE_UNREADABLE = f"repos/{REPO}/rules/branches/{BRANCH} unreadable response"


def with_field(target, path, value):
    """Copy the readable baseline and change exactly one field."""
    changed = copy.deepcopy(target)
    parent = changed
    for key in path[:-1]:
        parent = parent[key]
    if value is REMOVE:
        del parent[path[-1]]
    else:
        parent[path[-1]] = value
    return changed


def changed_field(target, path, value, diagnostic):
    return ".".join(map(str, path)), with_field(target, path, value), diagnostic


def unhandled(path):
    raise AssertionError("No protection pair or approved exemption for " + ".".join(map(str, path)))


def check_cases(target, path, check, label, fields=False):
    context = check["context"]
    for field, value in check.items():
        if fields and field in ("context", "integration_id"):
            yield path + (field,)
        elif field == "context":
            for unread in (REMOVE, None):
                yield changed_field(target, path + (field,), unread, f"{label}: required check details unreadable")
            if context == "governance-gate":
                yield changed_field(target, path + (field,), "other-context", "governance-gate absent")
            else:
                diagnostic = f"{label} missing confirmed required check: {context};"
                yield changed_field(target, path + (field,), f"other-{context}", diagnostic)
                yield changed_field(target, path, REMOVE, diagnostic)
                yield changed_field(target, path + ("integration_id",), 42, None)
        elif field == "integration_id" and context == "governance-gate":
            for publisher in (REMOVE, value + 1):
                yield changed_field(target, path + (field,), publisher, f"expected {context}@{value}")
            # A publisher GitHub would never return is an incomplete read, never an unpinned check.
            for publisher in (str(value), float(value), True, []):
                yield changed_field(target, path + (field,), publisher, f"{label}: required check details unreadable")
        else:
            unhandled(path + (field,))


def rule_cases(target, path, rule, label, fields=False):
    kind = rule["type"]
    for field, value in rule.items():
        if fields and field == "type":
            yield path + (field,)
            yield path + ("ruleset_id",)
        elif field == "type":
            diagnostic = f"{label} missing {kind}"
            yield changed_field(target, path + (field,), f"other-{kind}", diagnostic)
            yield changed_field(target, path, REMOVE, diagnostic)
            for unread_field, unread in ((field, REMOVE), (field, None), ("ruleset_id", None), ("ruleset_id", "41")):
                yield changed_field(target, path + (unread_field,), unread, EFFECTIVE_UNREADABLE)
        elif field == "parameters":
            if not value:
                unhandled((path[0], kind, field))
            for param, wanted in value.items():
                location = path + (field, param)
                exemption = (path[0], kind, param)
                if exemption in OWNER_CHECKED and json.dumps(wanted) == json.dumps(OWNER_CHECKED[exemption]):
                    continue
                if exemption == ("Gate", "required_status_checks", "required_status_checks"):
                    if fields:
                        yield path + (field,)
                        yield location
                    for index, check in enumerate(wanted):
                        yield from check_cases(target, location + (index,), check, label, fields)
                else:
                    unhandled((path[0], kind, param))
        else:
            unhandled(path + (field,))


def scope_cases(target, path, conditions, label, fields=False):
    for key, scope in conditions.items():
        if key != "ref_name":
            unhandled(path + (key,))
        if fields:
            yield path + (key,)
        for field in scope:
            if fields and field in ("include", "exclude"):
                yield path + (key, field)
                continue
            if field == "include":
                refs = ["refs/heads/elsewhere"]
            elif field == "exclude":
                refs = [f"refs/heads/{BRANCH}"]
            else:
                unhandled(path + (key, field))
            diagnostic = f"{label} scope {json.dumps(dict(scope, **{field: refs}), sort_keys=True)}"
            yield changed_field(target, path + (key, field), refs, diagnostic)


def actor_cases(target, path, actors, label, fields=False):
    diagnostic = f"{label}: bypass_actors"
    if not fields and not actors:
        yield changed_field(target, path, [{"actor_type": "Team", "actor_id": 8, "bypass_mode": "always"}],
                            diagnostic)
    for index, actor in enumerate(actors):
        if not fields:
            yield changed_field(target, path + (index,), REMOVE, diagnostic)
        for field, value in actor.items():
            if fields and field in ("actor_id", "actor_type", "bypass_mode"):
                yield path + (index, field)
                continue
            if field == "actor_id":
                changed = value + 1
            elif field == "actor_type":
                changed = "Team"
            elif field == "bypass_mode":
                changed = "pull_request"
            else:
                unhandled(path + (index, field))
            yield changed_field(target, path + (index, field), changed, diagnostic)


def target_cases(target, fields=False):
    """Walk checked fields or generate their readable mismatch cases."""
    if not fields:
        yield "target", target, None
    for name, detail in target.items():
        label = f"{name} #{RULESET_IDS[name]}"
        if fields:
            yield (name, "id")
            yield (name, "current_user_can_bypass")
        for field, value in detail.items():
            path = (name, field)
            if fields:
                yield path
                if field in ("name", "target", "enforcement"):
                    continue
            if field == "name":
                yield changed_field(target, path, f"other-{name}", f"{value} ruleset missing")
                for unread in (REMOVE, None):
                    yield changed_field(target, path, unread, LISTED_UNREADABLE)
            elif field in ("target", "enforcement"):
                # GitHub's other documented values each establish a setting to change.
                for changed in (("tag", "push", "repository") if field == "target" else ("disabled", "evaluate")):
                    yield changed_field(target, path, changed, f"{label}: {field} {changed} (expected {value})")
                # An absent or unrecognized value is an incomplete read, never a settings change.
                for unread in (REMOVE, None, f"other-{field}"):
                    yield changed_field(target, path, unread, f"{label}: {field} unreadable")
            elif field == "conditions":
                yield from scope_cases(target, path, value, label, fields)
            elif field == "rules":
                for index, rule in enumerate(value):
                    yield from rule_cases(target, path + (index,), rule, label, fields)
            elif field == "bypass_actors":
                yield from actor_cases(target, path, value, label, fields)
            else:
                unhandled(path)


def bypass_cases(version):
    target = {name: dict(target_ruleset(name), current_user_can_bypass="never") for name in RULESET_IDS}
    yield "admin visibility at target", target, None, None, False

    # Non-admin exemption: GitHub hides bypass_actors (omitted or null). The owner script
    # verifies membership; the audit must still verify the visible current_user_can_bypass.
    null_actors = {name: dict(detail, bypass_actors=None) for name, detail in target.items()}
    yield "null bypass_actors", null_actors, None, None, True
    agent = {name: {key: value for key, value in detail.items() if key != "bypass_actors"}
             for name, detail in target.items()}
    yield "omitted bypass_actors", agent, None, None, True

    for name in RULESET_IDS:
        label = f"{name} #{RULESET_IDS[name]}: current_user_can_bypass"
        yield f"{name} unreadable detail", agent, name, label, True
        for state, view in (("omitted", agent), ("null", null_actors)):
            # GitHub documents always, pull_requests_only, never and exempt; anything else is unreadable.
            for value in ("always", "pull_requests_only", "exempt", "pull_request", "", None, True, REMOVE):
                unread = value not in ("always", "pull_requests_only", "exempt")
                case, changed, diagnostic = changed_field(view, (name, "current_user_can_bypass"), value,
                                                          label + (" unreadable" if unread else " "))
                decision = "missing" if value is REMOVE else repr(value)
                yield f"{case} {decision} ({state} actors)", changed, None, diagnostic, True

    admin, = target["Merge"]["bypass_actors"]
    other = {"actor_id": 8, "actor_type": "RepositoryRole", "bypass_mode": "always"}
    def without(actor, key):
        return {field: value for field, value in actor.items() if field != key}

    deploy_key = {"actor_id": None, "actor_type": "DeployKey", "bypass_mode": "always"}
    org_admin = {"actor_id": None, "actor_type": "OrganizationAdmin", "bypass_mode": "always"}
    # GitHub's bypass-actor schema: actor_type is required and enumerated; Integration,
    # RepositoryRole, Team and User need an integer actor_id. Verify the returned mode.
    # From v8 the target walk checks both unreadable states of each visible actor field.
    legacy = []
    if version < 8:
        legacy = [
            ("Merge", [dict(admin, actor_type=None)], "unreadable"),
            ("Merge", [without(admin, "actor_id")], "unreadable"),
            ("Merge", [without(admin, "bypass_mode")], "unreadable"),
        ]
    for name, actors, outcome in (
        *legacy,
        ("Gate", [admin], "differs"),
        ("Gate", [org_admin], "differs"),
        ("Gate", {}, "unreadable"),
        ("Gate", "x", "unreadable"),
        ("Merge", [], "differs"),
        ("Merge", ["x"], "unreadable"),
        ("Merge", [dict(admin, actor_type="Robot")], "unreadable"),
        ("Merge", [dict(admin, bypass_mode="")], "unreadable"),
        ("Merge", [dict(admin, bypass_mode="sometimes")], "unreadable"),
        ("Merge", [dict(admin, actor_id="5")], "unreadable"),
        ("Merge", [dict(admin, actor_id=True)], "unreadable"),
        ("Merge", [deploy_key], "differs"),
        ("Merge", [without(deploy_key, "actor_id")], "differs"),
        ("Merge", [dict(deploy_key, actor_id=7)], "differs"),
        ("Merge", [dict(deploy_key, actor_id=[])], "unreadable"),
        ("Merge", [dict(deploy_key, bypass_mode="pull_request")], "unreadable"),
        ("Merge", [dict(org_admin, actor_id=1)], "differs"),
        ("Merge", [dict(org_admin, actor_id=False)], "unreadable"),
        ("Merge", [{"actor_type": "Team", "bypass_mode": "always"}], "unreadable"),
        ("Merge", [{"actor_id": "3", "actor_type": "Integration", "bypass_mode": "always"}], "unreadable"),
        ("Merge", [{"actor_id": None, "actor_type": "User", "bypass_mode": "always"}], "unreadable"),
        ("Merge", [dict(admin, bypass_mode="pull_request")], "differs"),
        ("Merge", [admin, other], "differs"),
    ):
        changed = copy.deepcopy(target)
        changed[name]["bypass_actors"] = actors
        label = f"{name} #{RULESET_IDS[name]}: bypass_actors "
        diagnostic = label + ("unreadable" if outcome == "unreadable" else "[")
        yield f"{name} actors: {actors}", changed, None, diagnostic, False


def audit_command(tree, rulesets, visibility, record_bytes, unreadable_detail=None, partial=None):
    """Project readable settings first, then vary the response the audit actually consumes."""
    prefix = f"repos/{REPO}"
    listed, effective = [], []
    calls = [ok(["api", "repos/{owner}/{repo}"],
                {"full_name": REPO, "default_branch": BRANCH, "visibility": visibility})]
    for name, detail in rulesets.items():
        ident = RULESET_IDS[name]
        listed_row = dict(id=ident, **{key: detail[key] for key in ("name", "target", "enforcement") if key in detail})
        scope = detail["conditions"]["ref_name"]
        refs = {"~DEFAULT_BRANCH", f"refs/heads/{BRANCH}"}
        rows = [{"ruleset_id": ident, **rule} for rule in detail["rules"]]
        if (detail.get("enforcement") != "active" or detail.get("target") != "branch"
                or not refs.intersection(scope["include"]) or refs.intersection(scope["exclude"])):
            rows = []
        if partial and partial[0][0] == name:
            path, value = partial
            field = path[1]
            if field in ("id", "name", "target", "enforcement"):
                listed_row = with_field(listed_row, path[1:], value)
            elif field == "rules" and len(path) > 2:
                rows = with_field(rows, path[2:], value)
            else:
                detail = with_field(detail, path[1:], value)
        listed.append(listed_row)
        effective.extend(rows)
        args = ["api", f"{prefix}/rulesets/{ident}"]
        calls.append(http_error(args, 404, "Not found") if name == unreadable_detail else ok(args, detail))
    pages = ["api", "--paginate", "--slurp"]
    calls.extend([
        ok(pages + [prefix + "/rulesets?includes_parents=false"], [listed]),
        ok(pages + [f"{prefix}/rules/branches/{BRANCH}"], [effective]),
        ok(["api", f"{prefix}/contents/{RECORD}?ref={BRANCH}"],
           {"encoding": "base64", "content": base64.b64encode(record_bytes).decode("ascii")}),
    ])
    with tempfile.TemporaryDirectory() as scratch:
        recording = Path(scratch, "gh.json")
        recording.write_text(json.dumps({"tool": "gh", "calls": calls}), encoding="utf-8")
        return subprocess.run([sys.executable, ".github/governance/branch_rules.py"], cwd=tree,
                              env=environment.environment(scratch, str(recording)),
                              capture_output=True, text=True)


# The expected whole report comes from the target and the API field's meaning. In
# particular, an unreadable field cannot add a second line advising a settings change.
RETRY = "; remediation: check agent access and retry"
GATE_ACTIVE = "Gate #41 active: deletion, non_fast_forward, pull_request, required_status_checks"
GATE_PIN = "Gate #41: governance-gate@15368"
MERGE_ACTIVE = "Merge #42 active: update"


def partial_report(target, path, value, scope_fixture):
    name, field = path[:2]
    label = f"{name} #{RULESET_IDS[name]}"
    shown = "absent" if value is REMOVE else "null"
    gate, merge = [GATE_ACTIVE, GATE_PIN], [MERGE_ACTIVE]
    section = gate if name == "Gate" else merge
    tail = []
    passed = False
    if field == "name":
        return 1, [LISTED_UNREADABLE + RETRY]
    if field == "id":
        section[:] = [f"{name} ruleset ID unreadable" + RETRY]
    elif field in ("target", "enforcement"):
        section[:] = [f"{label}: {field} unreadable ({shown}; expected {target[name][field]})" + RETRY]
    elif field == "conditions":
        section[:] = [line.format(label=label) for line in scope_fixture["expected_ruleset_lines"]]
    elif field == "current_user_can_bypass":
        section.append(f"{label}: current_user_can_bypass unreadable ({shown})" + RETRY)
    elif field == "bypass_actors":
        if len(path) == 2:
            passed = True
            tail.append(BYPASS_NOTE)
        else:
            actors = with_field(target[name][field], path[2:], value)
            section.append(f"{label}: bypass_actors unreadable ({json.dumps(actors)})" + RETRY)
    elif field == "rules":
        if len(path) == 2:
            # The detail's rules list is redundant with the independently readable effective endpoint.
            passed = True
        elif path[-1] in ("type", "ruleset_id"):
            return 1, [EFFECTIVE_UNREADABLE + RETRY]
        elif path[-1] == "integration_id":
            rule = target[name]["rules"][path[2]]
            check = rule["parameters"]["required_status_checks"][path[-2]]
            if check["context"] == "governance-gate":
                gate[-1] = ("Gate #41: governance-gate@unspecified; expected governance-gate@15368; "
                            "remediation: have habit rerun the owner script")
            else:
                passed = True
        elif path[-1] in ("context", "parameters", "required_status_checks"):
            gate[-1] = "Gate #41: required check details unreadable" + RETRY
        else:
            unhandled(path)
    else:
        unhandled(path)
    if passed:
        tail.append("Protection verified")
    return int(not passed), gate + merge + tail


class GeneratedProtectionAudit(unittest.TestCase):
    def test_omitted_and_null_fields_on_each_response(self):
        templates = store.Store(support.REAL_STORE)
        confirmed = dict(record.parse(FIXTURE.read_bytes())["confirmed"], review_bots=[])
        target = {name: target_ruleset(name, confirmed["required_checks"]) for name in RULESET_IDS}
        # Start each product check with a readable publisher so both mutations change the input.
        for check in required_checks(target):
            check.setdefault("integration_id", 42)
        visible = {name: dict(detail, current_user_can_bypass="never") for name, detail in target.items()}
        fixture = Path(support.FIXTURES, "generator", "v8-unreadable-ruleset-scope.json")
        scope_fixture = json.loads(fixture.read_text(encoding="utf-8"))
        for version in templates.versions():
            if version < 8:
                continue
            with tempfile.TemporaryDirectory() as tree:
                render.render(templates, tree, REPO, BRANCH, confirmed, version, allow_unreleased=True)
                data = Path(tree, RECORD).read_bytes()
                for visibility in ("public", "private"):
                    header = f"{REPO} ({visibility}), default branch {BRANCH}\n"
                    baseline = audit_command(tree, visible, visibility, data)
                    self.assertEqual((baseline.returncode, baseline.stderr, baseline.stdout),
                                     (0, "", header + "\n".join([GATE_ACTIVE, GATE_PIN, MERGE_ACTIVE,
                                                                "Protection verified", ""])))
                    for path in target_cases(target, fields=True):
                        source = visible
                        if path[1] == "conditions":
                            # Scope is checked only when this ID has no effective rules. Preserve that
                            # independent response while omitting one field from its readable detail.
                            source = copy.deepcopy(visible)
                            source[path[0]]["conditions"]["ref_name"] = scope_fixture["readable_scope"]
                        for value in (REMOVE, None):
                            with self.subTest(version=version, visibility=visibility, field=path,
                                              state="omitted" if value is REMOVE else "null"):
                                status, lines = partial_report(target, path, value, scope_fixture)
                                run = audit_command(tree, source, visibility, data, partial=(path, value))
                                self.assertEqual((run.returncode, run.stderr, run.stdout),
                                                 (status, "", header + "\n".join(lines) + "\n"))

    def test_target_fields_require_a_case_or_an_approved_exemption(self):
        for field, value in (("new_parameter", False), ("required_approving_review_count", 1),
                             ("required_approving_review_count", False), ("allowed_merge_methods", ["merge"])):
            target = {name: target_ruleset(name) for name in RULESET_IDS}
            rule = next(rule for rule in target["Gate"]["rules"] if rule["type"] == "pull_request")
            rule["parameters"][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(AssertionError, field):
                list(target_cases(target))

    def test_new_empty_parameters_require_a_case(self):
        target = {name: target_ruleset(name) for name in RULESET_IDS}
        rule = next(rule for rule in target["Gate"]["rules"] if rule["type"] == "deletion")
        rule["parameters"] = {}
        with self.assertRaisesRegex(AssertionError, r"Gate\.deletion\.parameters"):
            list(target_cases(target))

    def test_rule_type_pair_preserves_the_rules_parameters(self):
        target = {name: target_ruleset(name) for name in RULESET_IDS}
        original = target["Gate"]["rules"]
        index = next(i for i, rule in enumerate(original) if rule["type"] == "pull_request")
        for _, changed, diagnostic in target_cases(target):
            rules = changed["Gate"]["rules"]
            if diagnostic == "Gate #41 missing pull_request" and len(rules) == len(original):
                self.assertNotEqual(rules[index]["type"], "pull_request")
                rules[index]["type"] = "pull_request"
                self.assertEqual(changed, target)
                return
        self.fail("no isolated pull_request type pair")

    def test_record_and_target_facts_on_the_default_branch(self):
        templates = store.Store(support.REAL_STORE)
        confirmed = dict(record.parse(FIXTURE.read_bytes())["confirmed"], review_bots=[])
        for version in templates.versions():
            if version < 6:
                continue
            with tempfile.TemporaryDirectory() as tree:
                render.render(templates, tree, REPO, BRANCH, confirmed, version, allow_unreleased=True)
                record_bytes = Path(tree, RECORD).read_bytes()
                for fact, rulesets, missing in protection_cases(confirmed["required_checks"], version):
                    for visibility in ("public", "private"):
                        with self.subTest(version=version, fact=fact, visibility=visibility):
                            run = audit_command(tree, rulesets, visibility, record_bytes)
                            self.assertEqual(run.stderr, "")
                            self.assertEqual(run.returncode, 1 if missing else 0, run.stdout)
                            self.assertEqual("Protection verified" in run.stdout, missing is None)
                            if missing:
                                self.assertIn(missing, run.stdout)
                            if version >= 7:
                                self.assertEqual(remediation_failures(run.stdout), [], run.stdout)

    def test_bypass_posture_from_ruleset_details(self):
        templates = store.Store(support.REAL_STORE)
        for version in templates.versions():
            if version < 7:
                continue
            with tempfile.TemporaryDirectory() as tree:
                render.render(templates, tree, REPO, BRANCH, EMPTY_CONFIRMED, version, allow_unreleased=True)
                record_bytes = Path(tree, RECORD).read_bytes()
                for case, rulesets, unreadable, diagnostic, hidden in bypass_cases(version):
                    for visibility in ("public", "private"):
                        with self.subTest(version=version, case=case, visibility=visibility):
                            run = audit_command(tree, rulesets, visibility, record_bytes, unreadable)
                            self.assertEqual(run.stderr, "")
                            self.assertEqual(run.returncode, 1 if diagnostic else 0, run.stdout)
                            self.assertEqual("Protection verified" in run.stdout, diagnostic is None)
                            if diagnostic:
                                self.assertIn(diagnostic, run.stdout)
                            self.assertEqual(remediation_failures(run.stdout), [], run.stdout)
                            self.assertEqual(run.stdout.splitlines().count(BYPASS_NOTE), int(hidden), run.stdout)

    def test_a_github_cli_that_cannot_start_names_its_remediation(self):
        templates = store.Store(support.REAL_STORE)
        for version in templates.versions():
            if version < 7:
                continue
            with tempfile.TemporaryDirectory() as tree, tempfile.TemporaryDirectory() as empty:
                render.render(templates, tree, REPO, BRANCH, EMPTY_CONFIRMED, version, allow_unreleased=True)
                env = environment.environment(empty)
                env["PATH"] = empty
                run = subprocess.run([sys.executable, ".github/governance/branch_rules.py"], cwd=tree, env=env,
                                     capture_output=True, text=True)
                with self.subTest(version=version):
                    self.assertEqual((run.returncode, run.stderr), (1, ""))
                    self.assertIn("GitHub CLI did not start", run.stdout)
                    self.assertEqual(remediation_failures(run.stdout), [], run.stdout)

    def test_checks_first_relays_the_protection_audits_visibility_limits_and_remediation(self):
        templates = store.Store(support.REAL_STORE)
        for version in templates.versions():
            if version < 7:
                continue
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tree:
                render.render(templates, tree, REPO, BRANCH, EMPTY_CONFIRMED, version, allow_unreleased=True)
                path = "docs/agents/merge-summary.md"
                checks = Section(path, "## Checks first").read(Path(tree, path).read_text(encoding="utf-8"))
                step_three, step_four = checks.split("\n3. ", 1)[1].split("\n4. ", 1)
                # test_bypass_posture_from_ruleset_details checks the visible decision and the
                # owner-only membership note in actual command output, including successful reads.
                self.assertIn("`python3 .github/governance/branch_rules.py` from the repository root as "
                              "the agent account.", flat(step_three))
                self.assertIn("Relay any limits the script reports on what the agent can verify.", flat(step_three))
                self.assertIn("Report each missing, mismatched or unreadable fact to habit in Chinese with "
                              "the remediation from the script output.", flat(step_four))
