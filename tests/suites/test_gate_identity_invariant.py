"""The stored-template invariant for governance-gate identity from version 7."""

import ast
import re
import textwrap
import unittest

import support
from govlib import store


GATE = ".github/governance/gate.py"
WORKFLOW = ".github/workflows/governance-gate.yml"
APP_ID = 15368
PRODUCER_NAMES = {"GATE_WORKFLOW", "GATE_EVENT"}
IDENTITY_NAMES = PRODUCER_NAMES | {"ACTIONS_APP"}
GATE_EVENT = "pull_request_target"
OPERATOR_EQUALITY = {"eq", "ne"}
PYTHON_HEREDOC = re.compile(
    r"(?m)^[^\n]*\bpython(?:3(?:\.\d+)?)?\b[^\n]*?<<-?\s*['\"]?(?P<end>\w+)['\"]?[^\n]*\n"
    r"(?P<program>[\s\S]*?)^[ \t]*(?P=end)[ \t]*$"
)
TEXT_BINDING = re.compile(r"\b(?:ACTIONS_APP|GATE_WORKFLOW|GATE_EVENT)\s*(?:=(?!=)|:)")
TEXT_LITERAL = re.compile(r"(?<![\w.])15_?368(?![\w.])|" + re.escape(WORKFLOW))
TEXT_PRODUCER = re.compile(
    r"\b(?:GATE_WORKFLOW|GATE_EVENT)\b.*(?:==|!=)|(?:==|!=).*\b(?:GATE_WORKFLOW|GATE_EVENT)\b"
)


def python_identity_problems(path, program):
    tree = ast.parse(program, filename=path)
    nodes = list(ast.walk(tree))

    # The historical companion set is independently checked against the v5 manifest.
    # Only the existing path entry is evidence about that inventory.
    historical_paths = set()
    if path == ".github/governance/merge_watch.py":
        for statement in tree.body:
            if (isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Set)
                    and any(isinstance(name, ast.Name) and name.id == "V5_COMPANION_PATHS"
                            for name in statement.targets)):
                historical_paths.update(statement.value.elts)

    producer_names = set(PRODUCER_NAMES)
    operator_modules = set()
    operator_functions = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            operator_modules.update(alias.asname or alias.name for alias in node.names
                                    if alias.name == "operator")
        if isinstance(node, ast.ImportFrom) and node.module == "gate":
            producer_names.update(alias.asname or alias.name for alias in node.names
                                  if alias.name in PRODUCER_NAMES)
        if isinstance(node, ast.ImportFrom) and node.module == "operator" and node.level == 0:
            operator_functions.update(alias.asname or alias.name for alias in node.names
                                      if alias.name in OPERATOR_EQUALITY)

    def producer_reference(node):
        return (isinstance(node, ast.Name) and node.id in producer_names
                or isinstance(node, ast.Attribute) and node.attr in PRODUCER_NAMES
                or isinstance(node, ast.Constant) and node.value == GATE_EVENT)

    def operator_equality(function):
        # Recognize direct calls through ordinary imports of operator.eq or operator.ne.
        return (isinstance(function, ast.Name) and function.id in operator_functions
                or isinstance(function, ast.Attribute) and function.attr in OPERATOR_EQUALITY
                and isinstance(function.value, ast.Name) and function.value.id in operator_modules)

    bindings = [(target, node.value) for node in nodes if isinstance(node, ast.Assign)
                for target in node.targets]
    bindings.extend((node.target, node.value) for node in nodes if isinstance(node, ast.AnnAssign))
    # Follow local aliases so comparing workflows or events under new names still
    # requires using the canonical predicate.
    while True:
        aliases = {target.id for target, value in bindings
                   if isinstance(target, ast.Name) and producer_reference(value)}
        if aliases <= producer_names:
            break
        producer_names.update(aliases)

    for node in nodes:
        if isinstance(node, ast.Constant):
            if node.value in (APP_ID, str(APP_ID)):
                yield node.lineno, "Actions app ID literal"
            if node.value == WORKFLOW and node not in historical_paths:
                yield node.lineno, "gate workflow path literal"
        if isinstance(node, (ast.Name, ast.Attribute)) and isinstance(node.ctx, ast.Store):
            name = node.id if isinstance(node, ast.Name) else node.attr
            if name in IDENTITY_NAMES:
                yield node.lineno, "gate identity binding " + name
        if isinstance(node, ast.Compare) or isinstance(node, ast.Call) and operator_equality(node.func):
            if any(producer_reference(part) for part in ast.walk(node)):
                yield node.lineno, "designated gate producer comparison"
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if {"designated", "gate"} <= set(node.name.split("_")):
                yield node.lineno, "designated gate producer definition"


def template_identity_problems(path, source):
    if path == GATE:
        return
    if path.endswith(".py"):
        yield from python_identity_problems(path, source)
        return

    for match in PYTHON_HEREDOC.finditer(source):
        offset = source.count("\n", 0, match.start("program"))
        for line, problem in python_identity_problems(path, textwrap.dedent(match["program"])):
            yield offset + line, problem

    # Strip parsed here-documents and skip comments. Prose may mention an ID or path.
    remaining = PYTHON_HEREDOC.sub(lambda match: "\n" * match[0].count("\n"), source)
    prose = path.endswith(".md")
    code = not prose
    for line, text in enumerate(remaining.splitlines(), 1):
        if prose and text.lstrip().startswith("```"):
            code = not code
        if not text.lstrip().startswith(("#", "<!--")):
            if TEXT_BINDING.search(text) or (code and TEXT_LITERAL.search(text)):
                yield line, "gate identity literal or binding"
            if code and TEXT_PRODUCER.search(text):
                yield line, "designated gate producer comparison"


def gate_identity_problems(template_store, versions):
    for version in versions:
        for entry in template_store.manifest(version)["templates"]:
            path = entry["path"]
            source = support.read_text(template_store.template_path(version, path))
            for line, problem in template_identity_problems(path, source):
                yield "v%d %s:%d: %s" % (version, path, line, problem)


class DraftGateIdentity(unittest.TestCase):
    def test_functional_equality_checks_also_reimplement_the_designated_producer(self):
        for statement, comparison in (
            ("import operator", "operator.eq(run['path'], GATE_WORKFLOW)"),
            ("import operator as op", "op.ne(run['event'], GATE_EVENT)"),
            ("from operator import eq as same", "same(run['path'], GATE_WORKFLOW)"),
        ):
            with self.subTest(comparison=comparison):
                source = f"{statement}\nfrom gate import GATE_EVENT, GATE_WORKFLOW\nresult = {comparison}\n"
                problems = list(template_identity_problems(".github/governance/handoff_recheck.py", source))
                self.assertEqual(problems, [(3, "designated gate producer comparison")])

    def test_owner_can_declare_the_event_policy_using_the_gate_constants(self):
        source = """python3 - <<'PY'
import operator
import gate
policy = {
    "conditions": {"workflow_path": {"include": [gate.GATE_WORKFLOW]}},
    "rules": [{"parameters": {"allowed_events": [gate.GATE_EVENT]}}],
}
active = operator.eq(policy.get("enforcement"), "active")
PY
"""
        self.assertEqual(list(template_identity_problems(".github/governance/owner.sh", source)), [])

    def test_gate_identity_and_producer_have_one_source_from_version_seven_onward(self):
        templates = store.Store(support.REAL_STORE)
        versions = [version for version in templates.versions() if version >= 7]
        self.assertIn(7, versions)
        errors = list(gate_identity_problems(templates, versions))
        self.assertEqual(errors, [], "\n" + "\n".join(errors))
