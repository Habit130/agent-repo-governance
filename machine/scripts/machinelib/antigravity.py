"""Manage the desktop hook independently of the machine/ directory swapped on each install."""

from contextlib import contextmanager, nullcontext
import fcntl
import json
import os
from pathlib import Path
import shlex
from tempfile import NamedTemporaryFile

from machinelib import MachineError, rules

GROUP = "agent-repo-governance"
SCRIPT = "scripts/antigravity_guard.py"
PYTHON = "/usr/bin/python3"


def guard_argv(guard):
    return [PYTHON, "-I", "-B", "-S", str(guard), *rules.FORBIDDEN_COMMANDS]


def group(guard):
    argv = guard_argv(guard)
    return {"PreToolUse": [{"matcher": "run_command|manage_task", "hooks": [
        {"type": "command", "command": shlex.join(argv), "timeout": 10}
    ]}]}


def paths(home):
    guard = Path(home.governance, "hooks", "antigravity_guard.py")
    hooks = Path(home.gemini, "config", "hooks.json")
    for path in (guard, hooks):
        parent = path.parent
        while parent != Path(home.root):
            if parent.is_symlink():
                raise MachineError("Antigravity hook 位于链接目录；请在外部终端核对位置后重试")
            parent = parent.parent
    return guard, hooks


@contextmanager
def staged(target, content):
    """Keep the old file available until the complete candidate is ready."""
    with NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            yield temporary
        finally:
            temporary.unlink(missing_ok=True)


def read_optional(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise MachineError("Antigravity hook 路径不是普通文件；请在外部终端检查并保留原配置")
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def parse_groups(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError
        return result

    try:
        data = {} if raw is None else json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        if not isinstance(data, dict):
            raise ValueError
        json.dumps(data, allow_nan=False)
        return data
    except (ValueError, RecursionError):
        raise MachineError("Antigravity hooks.json 无法安全合并；请在外部终端修复 JSON 对象和重复键")


def save_groups(path, before, groups, remove_empty=False):
    if before != read_optional(path):
        raise MachineError("Antigravity hooks.json 已被其他程序修改；请关闭配置编辑器后重试")
    if not groups and remove_empty:
        path.unlink(missing_ok=True)
        return
    with staged(path, (json.dumps(groups, indent=2, ensure_ascii=True) + "\n").encode()) as updated:
        if before is not None:
            updated.chmod(path.stat().st_mode & 0o777)
        updated.replace(path)


def origin_state(receipt):
    value = read_optional(receipt)
    if value not in (None, b"absent", b"present"):
        raise MachineError("Antigravity hook 恢复记录损坏；请按外部终端手动恢复步骤核对配置")
    return value


@contextmanager
def locked(directory):
    fd = os.open(directory, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def validate(home, candidate):
    for line, expected in ((rules.FORBIDDEN_COMMANDS[0], "deny"), (rules.LISTING, "allow")):
        call = {"name": "run_command", "args": {"CommandLine": line}}
        payload = json.dumps({"hookEventName": "PreToolUse", "toolCall": call}).encode()
        code, out, _ = home.run(guard_argv(candidate), stdin=payload, timeout=10)
        try:
            response = json.loads(out)
        except (ValueError, RecursionError):
            response = None
        if code or not isinstance(response, dict) or response.get("decision") != expected:
            raise MachineError("Antigravity guard 自检失败；请在外部终端检查 Python 并重新安装")


@contextmanager
def edit(home, installing=False):
    guard, hooks = paths(home)
    try:
        if installing:
            guard.parent.mkdir(parents=True, exist_ok=True)
            hooks.parent.mkdir(parents=True, exist_ok=True)
        with locked(guard.parent) if guard.parent.is_dir() else nullcontext():
            yield guard, hooks
    except OSError:
        raise MachineError("Antigravity hook 文件操作失败；请在外部终端检查目录、访问权限并重试") from None


def install(home, content):
    with edit(home, installing=True) as (guard, hooks):
        before = read_optional(hooks)
        data = parse_groups(before)
        receipt = guard.with_name("initial-hooks")
        origin = origin_state(receipt)
        current = read_optional(guard)
        if origin is None and (GROUP in data or current is not None):
            raise MachineError("Antigravity hook 名称或脚本路径已被占用；请在外部终端核对归属后重试")
        with staged(guard, content) as candidate:
            validate(home, candidate)
            if candidate.read_bytes() != content:
                raise MachineError("Antigravity guard 自检后内容已改变；请检查安装源码后重试")
            if origin is None:
                with staged(receipt, b"absent" if before is None else b"present") as initial:
                    initial.replace(receipt)
            if current != content:
                candidate.replace(guard)
        if data.get(GROUP) != group(guard):
            data[GROUP] = group(guard)
            save_groups(hooks, before, data)


def recover(home):
    with edit(home) as (guard, hooks):
        receipt = guard.with_name("initial-hooks")
        origin = origin_state(receipt)
        before = read_optional(hooks)
        data = parse_groups(before)
        if GROUP in data:
            if origin is None:
                raise MachineError("Antigravity hook 缺少恢复记录；请按外部终端手动恢复步骤核对配置")
            del data[GROUP]
            save_groups(hooks, before, data, remove_empty=origin == b"absent")
        if origin is not None:
            guard.unlink(missing_ok=True)
            receipt.unlink()


def problems(home):
    try:
        guard, hooks = paths(home)
    except MachineError as error:
        return [str(error)]
    failures = []
    try:
        if parse_groups(read_optional(hooks)).get(GROUP) != group(guard):
            failures.append("Antigravity hook 登记缺失或已更改；请重新安装")
        if origin_state(guard.with_name("initial-hooks")) is None:
            failures.append("缺少恢复记录；请按外部终端手动恢复步骤核对配置")
    except MachineError as error:
        failures.append(str(error))
    except OSError:
        failures.append("无法读取登记或恢复记录；请检查访问权限并重新安装")
    try:
        installed = read_optional(guard)
        if installed is None or installed != read_optional(Path(home.tools, SCRIPT)):
            failures.append("Antigravity guard 脚本缺失或内容已改变；请重新安装")
    except (OSError, MachineError):
        failures.append("无法读取 Antigravity guard 脚本或发布副本；请检查访问权限并重新安装")
    code, _, _ = home.run([PYTHON, "-I", "-B", "-S", "-c", "import json, re, shlex"], timeout=10)
    if code:
        failures.append("Antigravity guard 的 /usr/bin/python3 运行时不可用；请在外部终端修复 Python")
    return failures
