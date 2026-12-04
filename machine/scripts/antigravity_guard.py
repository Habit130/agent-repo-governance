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
    | (?P<here_string>[0-9]*<<<)                # optional adjacent file descriptor
    | << | [<>]& | &>>? | [;&|\n<>]            # other shell operators outside quotes
    | (?: [^ \t\r\n"'\\;&|<>] | \\[^\n]       # pieces of one shell word
        | "(?:\\.|[^"\\])*" | '[^']*' )+
""", re.VERBOSE)
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def join_continuations(line):
    """Shell removes an unescaped backslash-newline outside single quotes and comments."""
    if "\\\n" not in line:
        return line
    result = []
    quote = None
    word_start = True
    chars = iter(line)
    for char in chars:
        if char == "\\" and quote != "'":
            escaped = next(chars, "")
            if escaped != "\n":
                result.extend((char, escaped))
                word_start = False
            continue
        if quote:
            if char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
        elif char == "#" and word_start:
            result.append(char)
            for char in chars:
                result.append(char)
                if char == "\n":
                    break
            continue
        result.append(char)
        word_start = quote is None and char in " \t\r\n;&|<>"
    return "".join(result)


def command_words(line, interactive):
    line = join_continuations(line)
    words = []
    here_string_operand = False
    pos = 0
    while pos < len(line):
        match = _TOKEN.match(line, pos)
        if match is None:
            if not interactive:
                raise ValueError("Incomplete shell word")
            # Punctuation in unfinished interactive prose can be data. Start afresh
            # on the next line without treating same-line punctuation as a command.
            yield words
            boundary = line.find("\n", pos)
            if boundary == -1:
                return
            pos = boundary + 1
            words = []
            here_string_operand = False
            continue
        raw = match[0]
        pos = match.end()
        if raw == "<<":
            break
        if raw in (";", "&", "|", "\n"):
            yield words
            words = []
            here_string_operand = False
        elif match.lastgroup == "here_string":
            here_string_operand = True
        elif not raw.isspace() and not raw.startswith("#"):
            if here_string_operand:
                here_string_operand = False
            else:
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
    for words in command_words(line, interactive=call["name"] == "manage_task"):
        if restricted(words, prefixes):
            return {"decision": "deny", "reason": "Command restricted by machine governance."}
    return {"decision": "allow"}


if __name__ == "__main__":
    try:
        response = decision(json.load(sys.stdin)["toolCall"], [rule.split() for rule in sys.argv[1:]])
    except (KeyError, TypeError, ValueError, RecursionError):
        response = {"decision": "deny", "reason": "Invalid Antigravity tool input."}
    print(json.dumps(redact(response)))
