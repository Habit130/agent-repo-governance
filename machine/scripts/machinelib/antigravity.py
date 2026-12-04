"""Manage the desktop hook independently of the machine/ directory swapped on each install."""

from contextlib import contextmanager
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shlex
from tempfile import TemporaryDirectory
from typing import NamedTuple, Tuple
from zipfile import ZipFile, ZipInfo

from machinelib import MachineError, rules

GROUP = "agent-repo-governance"
SCRIPT = "scripts/antigravity_guard.py"
PYTHON = "/usr/bin/python3"


def bundle(script, redactor):
    """Freeze the guard and its shared output redactor in one replaceable Python zipapp."""
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for name, data in (("__main__.py", script), ("govlib/__init__.py", b""),
                           ("govlib/secrets.py", redactor)):
            archive.writestr(ZipInfo(name), data)
    return output.getvalue()


def guard_argv(guard):
    return [PYTHON, "-I", "-B", "-S", str(guard), *rules.FORBIDDEN_COMMANDS]


def group(guard):
    argv = guard_argv(guard)
    return {"PreToolUse": [{"matcher": "run_command|manage_task", "hooks": [
        {"type": "command", "command": shlex.join(argv), "timeout": 10}
    ]}]}


def paths(home):
    guard = Path(home.governance, "hooks", "antigravity_guard.pyz")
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
    with TemporaryDirectory(dir=target.parent) as scratch:
        temporary = Path(scratch, target.name)
        temporary.write_bytes(content)
        temporary.chmod(0o600)
        yield temporary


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


def digest(content):
    return hashlib.sha256(content).hexdigest().encode("ascii")


def group_digest(group_data):
    return digest(json.dumps(group_data, sort_keys=True, separators=(",", ":")).encode())


class Receipt(NamedTuple):
    initial: bytes
    archive_hash: bytes
    group_hashes: Tuple[bytes, ...]

    def encode(self):
        return b" ".join((self.initial, self.archive_hash, *self.group_hashes))


def installation_record(receipt):
    raw = read_optional(receipt)
    if raw is None:
        return None
    fields = raw.split(b" ")
    if (len(fields) not in (3, 4) or fields[0] not in (b"absent", b"present")
            or not all(re.fullmatch(rb"[0-9a-f]{64}", value) for value in fields[1:])):
        raise MachineError("Antigravity hook 恢复记录损坏；请按外部终端手动恢复步骤核对配置")
    return Receipt(fields[0], fields[1], tuple(fields[2:]))


def registered_hash(data, record):
    if GROUP not in data:
        return None
    actual = group_digest(data[GROUP])
    if record is None or actual not in record.group_hashes:
        raise MachineError("无法确认 Antigravity 同名组的登记归属。请在外部终端核对：若为已修改或禁用的受管组，"
                           "按手动恢复步骤仅移除该组后重新安装；若为个人组，请改名保留后重试")
    return actual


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
            Path(home.root).mkdir(parents=True, exist_ok=True)
        # The home exists before the first managed directory. Both operations take
        # this same lock before observing or publishing any registration state.
        with locked(home.root):
            if installing:
                guard.parent.mkdir(parents=True, exist_ok=True)
                hooks.parent.mkdir(parents=True, exist_ok=True)
            yield guard, hooks
    except OSError:
        raise MachineError("Antigravity hook 文件操作失败；请在外部终端检查目录、访问权限并重试") from None


def install(home, content):
    with edit(home, installing=True) as (guard, hooks):
        before = read_optional(hooks)
        data = parse_groups(before)
        receipt = guard.with_name("initial-hooks")
        record = installation_record(receipt)
        current = read_optional(guard)
        prior_hash = registered_hash(data, record)
        expected = group(guard)
        if record is None and current is not None:
            raise MachineError("Antigravity hook 名称或脚本路径已被占用；请在外部终端核对归属后重试")
        with staged(guard, content) as candidate:
            validate(home, candidate)
            if candidate.read_bytes() != content:
                raise MachineError("Antigravity guard 自检后内容已改变；请检查安装源码后重试")
            initial = record.initial if record else (b"absent" if before is None else b"present")
            expected_hash = group_digest(expected)
            # Both registrations are ours across an interrupted schema update.
            hashes = (expected_hash, prior_hash) if prior_hash and prior_hash != expected_hash else (expected_hash,)
            next_record = Receipt(initial, digest(content), hashes)
            if record != next_record:
                with staged(receipt, next_record.encode()) as updated:
                    updated.replace(receipt)
            if current != content:
                candidate.replace(guard)
        if prior_hash != expected_hash:
            data[GROUP] = expected
            save_groups(hooks, before, data)


def recover(home):
    with edit(home) as (guard, hooks):
        receipt = guard.with_name("initial-hooks")
        record = installation_record(receipt)
        before = read_optional(hooks)
        data = parse_groups(before)
        if registered_hash(data, record) is not None:
            del data[GROUP]
            save_groups(hooks, before, data, remove_empty=record.initial == b"absent")
        if record is not None:
            guard.unlink(missing_ok=True)
            receipt.unlink()


def problems(home):
    try:
        guard, hooks = paths(home)
    except MachineError as error:
        return [str(error)]
    failures = []
    record = None
    try:
        data = parse_groups(read_optional(hooks))
        record = installation_record(guard.with_name("initial-hooks"))
        if record is None:
            failures.append("缺少恢复记录；请按外部终端手动恢复步骤核对配置")
        if registered_hash(data, record) != group_digest(group(guard)):
            failures.append("Antigravity hook 登记缺失或版本待更新；请重新安装")
    except MachineError as error:
        failures.append(str(error))
    except OSError:
        failures.append("无法读取登记或恢复记录；请检查访问权限并重新安装")
    try:
        installed = read_optional(guard)
        if installed is None or (record and digest(installed) != record.archive_hash):
            failures.append("Antigravity guard 脚本缺失或内容已改变；请重新安装")
    except (OSError, MachineError):
        failures.append("无法读取 Antigravity guard 脚本；请检查访问权限并重新安装")
    code, _, _ = home.run([PYTHON, "-I", "-B", "-S", "-c", "import json, re, shlex"], timeout=10)
    if code:
        failures.append("Antigravity guard 的 /usr/bin/python3 运行时不可用；请在外部终端修复 Python")
    return failures
