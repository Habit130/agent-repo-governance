"""The optional merge-handoff notification hook (#520): installed, checked, never blocking.

Install publishes one executable hook at `~/.agents/governance/hooks/merge-handoff-notify`
that invokes the installed machine notification wrapper under the isolated system
Python. The hook is a two-line shell entry: it must stay byte-stable so Machine check
can audit it read-only, and Install can repair drift by republishing the same bytes.
"""

import os
import shlex
import stat

from machinelib import MachineError

HOOK = "merge-handoff-notify"
WRAPPER = "scripts/merge_handoff_notify.py"
PYTHON = "/usr/bin/python3"


def hook_path(home):
    return os.path.join(home.hooks, HOOK)


def wrapper_path(home):
    return os.path.join(home.tools, WRAPPER)


def hook_content(home):
    """The hook's exact bytes: isolated system Python running the installed wrapper."""
    parts = [PYTHON, "-I", "-B", "-S", wrapper_path(home)]
    return ("#!/bin/sh\nexec %s\n" % shlex.join(parts)).encode("utf-8")


def _write_hook(target, content):
    """Write the hook bytes through a temporary sibling, so a reader never sees half a file."""
    temporary = target + ".new"
    with open(temporary, "wb") as handle:
        handle.write(content)
    os.chmod(temporary, 0o755)
    os.rename(temporary, target)


def publish(home):
    """Publish the hook, repairing drift; a foreign occupant is refused untouched."""
    target = hook_path(home)
    if os.path.islink(target) or (os.path.lexists(target) and not os.path.isfile(target)):
        raise MachineError("merge-handoff notify hook 路径不是普通文件；请在外部终端检查后重试")
    content = hook_content(home)
    if os.path.isdir(home.hooks) and os.path.islink(home.hooks):
        raise MachineError("merge-handoff notify hooks 目录是链接；请在外部终端核对位置后重试")
    current = None
    if os.path.isfile(target):
        with open(target, "rb") as handle:
            current = handle.read()
    if current == content and os.access(target, os.X_OK):
        return
    if not os.path.isdir(home.hooks):
        os.makedirs(home.hooks)
    _write_hook(target, content)


def problems(home):
    """Why the hook is not in place, read-only; an empty list when it is."""
    target = hook_path(home)
    failures = []
    if os.path.islink(home.hooks):
        failures.append("hooks 目录是链接；请在外部终端核对位置后重新安装")
    if not os.path.lexists(target):
        failures.append("merge-handoff notify hook 不存在；请重新安装")
        return failures
    if os.path.islink(target) or not os.path.isfile(target):
        failures.append("merge-handoff notify hook 不是普通文件；请在外部终端检查后重新安装")
        return failures
    try:
        with open(target, "rb") as handle:
            content = handle.read()
    except OSError:
        failures.append("merge-handoff notify hook 无法读取；请检查访问权限并重新安装")
        return failures
    if content != hook_content(home):
        failures.append("merge-handoff notify hook 内容与 install 写入的不同；请重新安装")
    elif not (os.stat(target).st_mode & stat.S_IXUSR):
        failures.append("merge-handoff notify hook 不可执行；请重新安装")
    if not os.path.isfile(wrapper_path(home)):
        failures.append("merge-handoff notify wrapper 不存在；请重新安装")
    return failures
