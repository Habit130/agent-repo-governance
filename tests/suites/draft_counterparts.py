"""Draft counterparts and coverage guard for newest-released behavior suites (#358)."""

import ast
import importlib
import inspect
import os
import unittest

import owner_support
import support
from govlib import store


BEHAVIOR_RUNNER_CALLS = frozenset({
    "verdict",
    "decide",
    "load_gate",
    "_load_watch",
    "_load_watch_template",
    "replay_branch_rules",
    "audit_command",
    "run_owner",
    "run_case",
    "companion_inventory_mismatches",
    "assert_reader_boundary",
    "run_helper",
    "replay",
})

BEHAVIOR_SCRIPTS = (
    "gate.py",
    "merge_watch.py",
    "handoff_recheck.py",
    "branch_rules.py",
    "owner.sh",
)


def store_versions(store_root=None):
    """Return (newest_released, draft) for the template store."""
    templates = store.Store(support.REAL_STORE if store_root is None else str(store_root))
    released = templates.released()
    newest_released = released[-1] if released else None
    unreleased = [v for v in templates.versions() if not templates.is_released(v)]
    draft = unreleased[-1] if unreleased and (newest_released is None or unreleased[-1] > newest_released) else None
    return newest_released, draft


def draft_version(store_root=None):
    """Return the current draft version number, or None when the store is all-released."""
    return store_versions(store_root)[1]


def draft_class(base_cls, *, name=None, methods=None, exclude=(), overrides=None):
    """Build a unittest.TestCase subclass running base_cls behavior methods on the draft."""
    draft = draft_version()
    loader = unittest.TestLoader()
    base_methods = list(loader.getTestCaseNames(base_cls))
    base_set = set(base_methods)
    if methods is not None:
        missing = sorted(set(methods) - base_set)
        if missing:
            raise ValueError("%s lacks methods: %s" % (base_cls.__name__, ", ".join(missing)))
        selected = set(methods)
    else:
        selected = set(base_methods)
    missing_excl = sorted(set(exclude) - base_set)
    if missing_excl:
        raise ValueError("%s lacks excluded methods: %s" % (base_cls.__name__, ", ".join(missing_excl)))
    selected -= set(exclude)

    overrides = dict(overrides or {})
    for method_name in overrides:
        if method_name in exclude:
            raise ValueError("%s cannot both exclude and override %s" % (base_cls.__name__, method_name))

    namespace = {
        "__module__": base_cls.__module__,
        "__doc__": "Draft counterpart of %s." % base_cls.__name__,
        "VERSION": draft,
        "DRAFT_COUNTERPART_OF": base_cls,
        "DRAFT_OVERRIDE_METHODS": tuple(sorted(overrides)),
    }
    for method_name in base_methods:
        if method_name not in selected:
            namespace[method_name] = None
    for method_name, func in overrides.items():
        namespace[method_name] = func
        selected.add(method_name)

    if draft is None:
        for method_name in sorted(selected):
            func = namespace.get(method_name) or getattr(base_cls, method_name)
            namespace[method_name] = unittest.skip("store has no draft")(func)

    class_name = name or ("Draft" + base_cls.__name__)
    return type(class_name, (base_cls,), namespace)


def owner_counterpart_source_version(cases, store_root=None):
    """Select which owner fixture version provides draft counterparts."""
    newest_released, _ = store_versions(store_root)
    if newest_released is None or not cases:
        return None
    versions = [case.get("version", 1) for _, case in cases]
    return newest_released if newest_released in versions else max(versions)


class _AstIndex:
    """Cache parsed module ASTs and function lookups across suite inspection."""

    def __init__(self):
        self._trees = {}
        self._funcs_by_file = {}

    def _parse(self, filename):
        if filename not in self._trees:
            with open(filename, encoding="utf-8") as handle:
                source = handle.read()
            tree = ast.parse(source, filename=filename)
            self._trees[filename] = tree
            by_loc = {}
            top_funcs = {}
            top_assigns = {}
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    by_loc[(node.name, node.lineno)] = node
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    top_funcs[node.name] = node
                elif isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            top_assigns[target.id] = node.value
            self._funcs_by_file[filename] = (by_loc, top_funcs, top_assigns)
        return self._trees[filename], self._funcs_by_file[filename]

    def func_node(self, func):
        raw = inspect.unwrap(func)
        code = getattr(raw, "__code__", None)
        if code is None or not os.path.isfile(code.co_filename):
            return None, {}, {}
        _, (by_loc, top_funcs, top_assigns) = self._parse(code.co_filename)
        node = by_loc.get((code.co_name, code.co_firstlineno))
        if node is None:
            for (name, lineno), candidate in by_loc.items():
                end = getattr(candidate, "end_lineno", lineno)
                if name == code.co_name and lineno <= code.co_firstlineno <= end:
                    node = candidate
                    break
        return node, top_funcs, top_assigns


def _is_int(value):
    return type(value) is int


def _const_int(node):
    if isinstance(node, ast.Constant) and _is_int(node.value):
        return node.value
    return None


def _const_str(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _int_collection(node):
    if isinstance(node, (ast.DictComp, ast.ListComp, ast.SetComp, ast.GeneratorExp)) and node.generators:
        return _int_collection(node.generators[0].iter)
    if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        vals = [_const_int(elt) for elt in node.elts]
        if vals and all(val is not None for val in vals):
            return set(vals)
    elif isinstance(node, ast.Dict):
        vals = [_const_int(key) for key in node.keys]
        if vals and all(val is not None for val in vals):
            return set(vals)
    return None


def _reachable_ast(cls, method_name, index):
    """Collect reachable (func_obj, ast_node, top_assigns) from cls.method_name."""
    raw = getattr(cls, method_name, None)
    if raw is None:
        return []
    queue = [raw]
    seen_funcs = set()
    collected = []
    while queue:
        func = queue.pop(0)
        unwrapped = inspect.unwrap(func)
        key = id(unwrapped)
        if key in seen_funcs:
            continue
        seen_funcs.add(key)
        node, top_funcs, top_assigns = index.func_node(unwrapped)
        if node is None:
            continue
        collected.append((unwrapped, node, top_assigns))
        try:
            closure = inspect.getclosurevars(unwrapped)
        except TypeError:
            closure = None
        module = inspect.getmodule(unwrapped)
        if closure is not None:
            for value in list(closure.nonlocals.values()) + list(closure.globals.values()):
                if callable(value) and not isinstance(value, type):
                    vcode = getattr(inspect.unwrap(value), "__code__", None)
                    if vcode and (vcode.co_filename.startswith(support.REPO)
                                  or inspect.getmodule(value) is module):
                        queue.append(value)
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                if isinstance(child.func, ast.Attribute) and isinstance(child.func.value, ast.Name):
                    if child.func.value.id == "self":
                        target = getattr(cls, child.func.attr, None)
                        if callable(target):
                            queue.append(target)
                elif isinstance(child.func, ast.Name) and module is not None:
                    target = getattr(module, child.func.id, None)
                    if callable(target) and not isinstance(target, type):
                        tcode = getattr(inspect.unwrap(target), "__code__", None)
                        if tcode and (tcode.co_filename.startswith(support.REPO)
                                      or inspect.getmodule(target) is module):
                            queue.append(target)
            elif isinstance(child, ast.Attribute) and isinstance(child.value, ast.Name) and child.value.id == "self":
                attr_val = getattr(cls, child.attr, None)
                if isinstance(attr_val, dict):
                    for item in attr_val.values():
                        if callable(item):
                            queue.append(item)
    return collected


def _call_name(call):
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def _is_behavior_case(cls, method_name, index):
    """Return True if (cls, method_name) exercises any governed/owner script."""
    reachable = _reachable_ast(cls, method_name, index)
    if not reachable:
        return False
    # A method directly calling subprocess.run on one of the 5 scripts counts too.
    for _, node, _ in reachable:
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                name = _call_name(child)
                if name in BEHAVIOR_RUNNER_CALLS:
                    return True
                if name in ("run", "run_cli", "Popen"):
                    dumped = ast.dump(child)
                    if any(script in dumped for script in BEHAVIOR_SCRIPTS):
                        return True
    return False


def _uses_dynamic_versions(reachable):
    """Return True when the reachable AST iterates over store.versions() or similar."""
    for _, node, _ in reachable:
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                name = _call_name(child)
                if name in ("versions", "companion_inventory_mismatches"):
                    return True
    return False


def _pins_version(cls, reachable, newest, draft):
    """Return a short reason string if reachable behavior is pinned to newest without draft."""
    if _uses_dynamic_versions(reachable):
        return None

    cls_version = getattr(cls, "VERSION", None)
    if _is_int(cls_version) and cls_version == newest:
        return "class VERSION == %d" % newest

    for func, node, top_assigns in reachable:
        # Check closure variables if any bind version=<newest> or gate_v<newest>/watch_v<newest>.
        try:
            closure = inspect.getclosurevars(func)
        except TypeError:
            closure = None
        if closure is not None:
            for val in closure.nonlocals.values():
                val_name = getattr(val, "__name__", "")
                if val_name.endswith("_v%d" % newest):
                    return "closure uses %s" % val_name

        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                cname = _call_name(child)
                for kw in child.keywords:
                    if kw.arg == "version" and _const_int(kw.value) == newest:
                        return "argument version=%d" % newest
                if cname in ("load_gate", "_load_watch", "_load_watch_template"):
                    for arg in child.args:
                        if _const_int(arg) == newest:
                            return "%s(%d)" % (cname, newest)
                if cname in ("govern", "run_cli") and any(
                    _const_str(elt) == str(newest) for sub in ast.walk(child) for elt in [sub]
                ):
                    if "--version" in ast.dump(child):
                        return "--version %d" % newest
                if cname == "update":
                    for kw in child.keywords:
                        if kw.arg == "version" and _const_int(kw.value) == newest:
                            return "update(version=%d)" % newest
            elif isinstance(child, ast.Name):
                if child.id in ("gate_v%d" % newest, "watch_v%d" % newest):
                    return "uses %s" % child.id
            elif isinstance(child, ast.For):
                if isinstance(child.iter, ast.Call) and _call_name(child.iter) == "range":
                    if len(child.iter.args) >= 2 and _const_int(child.iter.args[1]) == newest + 1:
                        return "range(..., %d)" % (newest + 1)
                coll = _int_collection(child.iter)
                if coll is None and isinstance(child.iter, ast.Name) and child.iter.id in top_assigns:
                    coll = _int_collection(top_assigns[child.iter.id])
                if coll and newest in coll and draft not in coll:
                    return "version loop %s" % sorted(coll)
                if (isinstance(child.iter, ast.Call) and isinstance(child.iter.func, ast.Attribute)
                        and child.iter.func.attr == "items"):
                    target = child.iter.func.value
                    if isinstance(target, ast.Name) and target.id in top_assigns:
                        coll = _int_collection(top_assigns[target.id])
                        if coll and newest in coll and draft not in coll:
                            return "version mapping %s" % sorted(coll)
            elif isinstance(child, ast.Assign):
                if _const_int(child.value) == newest:
                    for target in child.targets:
                        if isinstance(target, ast.Subscript) and _const_str(target.slice) == "version":
                            return 'case["version"] = %d' % newest
    return None


def _suite_modules():
    import run as runner

    return [(mod_name, importlib.import_module(mod_name)) for _, mod_name, _ in runner.SUITES]


def missing_draft_counterparts(suite_modules=None, store_root=None, owner_cases=None, owner_seam_cls=None):
    """Return sorted descriptions of newest-released behavior cases lacking a draft counterpart."""
    newest_released, draft = store_versions(store_root)
    if newest_released is None or draft is None:
        return []

    if suite_modules is None:
        suite_modules = _suite_modules()
    if owner_cases is None:
        owner_cases = list(owner_support.cases())
    if owner_seam_cls is None:
        import test_owner

        owner_seam_cls = test_owner.SeamD

    loader = unittest.TestLoader()
    discovered = []
    counterparts = {}
    for mod_name, module in suite_modules:
        for attr in sorted(dir(module)):
            value = getattr(module, attr)
            if isinstance(value, type) and issubclass(value, unittest.TestCase):
                methods = list(loader.getTestCaseNames(value))
                if not methods:
                    continue
                base = getattr(value, "DRAFT_COUNTERPART_OF", None)
                if base is not None:
                    counterparts.setdefault(base, []).append((value, set(methods)))
                else:
                    discovered.append((mod_name, value, methods))

    index = _AstIndex()
    missing = []
    for mod_name, cls, methods in discovered:
        if cls is owner_seam_cls:
            continue
        for method_name in methods:
            if not _is_behavior_case(cls, method_name, index):
                continue
            reachable = _reachable_ast(cls, method_name, index)
            pin_reason = _pins_version(cls, reachable, newest_released, draft)
            if pin_reason is None:
                continue
            covered = any(
                getattr(draft_cls, "VERSION", None) == draft and method_name in draft_methods
                for draft_cls, draft_methods in counterparts.get(cls, ())
            )
            if not covered:
                missing.append(
                    "%s.%s.%s (pinned to v%d via %s, missing v%d draft counterpart)"
                    % (mod_name, cls.__name__, method_name, newest_released, pin_reason, draft)
                )

    draft_owner_map = getattr(owner_seam_cls, "DRAFT_CASE_VERSIONS", {})
    seam_methods = set(loader.getTestCaseNames(owner_seam_cls))
    for case_name, case in owner_cases:
        if case.get("version", 1) == newest_released:
            entry = draft_owner_map.get(case_name)
            if not entry or entry[1] != draft or entry[0] not in seam_methods:
                missing.append(
                    "test_owner.SeamD owner fixture %r (pinned to v%d, missing v%d draft counterpart)"
                    % (case_name, newest_released, draft)
                )

    return sorted(missing)
