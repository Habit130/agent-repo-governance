"""Antigravity PreToolUse filter. Treat tool input as data; never run it or echo it."""

import json
import re
import shlex
import sys

from govlib.secrets import redact

# Keep quotes and escapes until command boundaries have been recognized. Recognize
# only literal shell words; stop at a here-document rather than classifying its data.
_TOKEN = re.compile(r"""
    [ \t\r]+ | \#[^\n]*                        # whitespace or a shell comment
    | << | [<>]& | &>>? | [;&|\n<>]            # shell operators outside quotes
    | (?: [^ \t\r\n"'\\;&|<>] | \\[^\n]       # pieces of one shell word
        | "(?:\\.|[^"\\])*" | '[^']*' )+
""", re.VERBOSE)
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def command_words(line):
    words = []
    pos = 0
    while pos < len(line):
        match = _TOKEN.match(line, pos)
        if match is None or match[0] == "<<":
            break
        raw = match[0]
        pos = match.end()
        if raw in (";", "&", "|", "\n"):
            yield words
            words = []
        elif not raw.isspace() and not raw.startswith("#"):
            # Only quote-removal is supported. No interpolation or evaluation.
            words.extend(shlex.split(raw))
    yield words


def restricted(words, prefixes):
    start = 0
    while start < len(words) and (words[start] in ("command", "env", "nohup")
                                  or _ASSIGNMENT.match(words[start])):
        start += 1
    return any(words[start:start + len(prefix)] == prefix for prefix in prefixes)


def decision(call, prefixes):
    args = call["args"]
    if call["name"] == "run_command":
        line = args["CommandLine"]
    elif call["name"] == "manage_task" and args["Action"] == "send_input":
        line = args["Input"]
    else:
        return {"decision": "allow"}
    if not isinstance(line, str):
        raise ValueError
    if any(restricted(words, prefixes) for words in command_words(line)):
        return {"decision": "deny", "reason": "Command restricted by machine governance."}
    return {"decision": "allow"}


if __name__ == "__main__":
    try:
        response = decision(json.load(sys.stdin)["toolCall"], [rule.split() for rule in sys.argv[1:]])
    except (KeyError, TypeError, ValueError):
        response = {"decision": "deny", "reason": "Invalid Antigravity tool input."}
    print(json.dumps(redact(response)))
