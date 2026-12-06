"""Resolve governance section references within one rendered tree or the adopted documents."""

import ast
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
import html
import io
import posixpath
import re
import tokenize
from urllib.parse import unquote, urlsplit

from materialized_version_support import UNROUTED, covers, pointer_targets


def repository_paths(root):
    return {"AGENTS.md", ".claude/CLAUDE.md"} | {
        path.relative_to(root).as_posix() for folder in ("docs/agents", "docs/build")
        for path in (root / folder).rglob("*.md")
    }


def rendered_paths(root):
    return {p.relative_to(root).as_posix() for p in root.rglob("*")
            if p.is_file() and p.suffix in (".md", ".py", ".sh", ".yml", ".yaml")}


# In shell and YAML, an unquoted hash following whitespace starts a comment.
COMMENT_TOKENS = re.compile(r"""'(?:[^']|'')*'|"(?:\\.|[^"\\])*"|\\.|(?<!\S)(?P<comment>\#.*)""")


def script_comment(line):
    for token in COMMENT_TOKENS.finditer(line):
        if token.lastgroup == "comment":
            return token[0][1:].lstrip()
    return ""


def prose(path, text):
    """Keep source line numbers while removing examples and executable code."""
    lines = text.splitlines()
    if path.endswith(".py"):
        kept = [""] * len(lines)
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT:
                kept[token.start[0] - 1] = token.string.lstrip("# ")
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if ast.get_docstring(node, clean=False) is not None:
                    literal = node.body[0]
                    kept[literal.lineno - 1:literal.end_lineno] = lines[literal.lineno - 1:literal.end_lineno]
        lines = kept
    elif not path.lower().endswith(".md"):
        lines = [script_comment(line) for line in lines]

    marker = None
    list_indent = 0
    indented_code = False
    for index, line in enumerate(lines):
        fence = re.match(r"^\s*(`{3,}|~{3,})(.*)$", line)
        if marker is not None:
            if fence and fence[1].startswith(marker) and not fence[2].strip():
                marker = None
            lines[index] = ""
        elif fence:
            marker = fence[1]
            lines[index] = ""
        elif path.endswith(".md") and line.strip():
            indent = len(line) - len(line.lstrip())
            if indent < list_indent:
                list_indent = 0
            after_blank = index == 0 or not lines[index - 1].strip()
            if indent >= list_indent + 4 and (after_blank or indented_code):
                lines[index] = ""
                indented_code = True
                continue
            indented_code = False
            bullet = re.match(r"^\s*(?:[-+*]|\d+\.)\s+", line)
            if bullet:
                list_indent = bullet.end()
    return lines


def name(text):
    return " ".join(text.strip().strip("`").rstrip(".:").casefold().split())


@dataclass(frozen=True)
class Target:
    title: str
    start: int
    end: int


class Sections:
    def __init__(self, lines):
        headings = []
        labels = []
        self.anchors = {}
        self.targets = defaultdict(list)
        self.whole = Target("", 0, len(lines))
        for index, line in enumerate(lines):
            heading = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
            if heading:
                headings.append((index, len(heading[1]), heading[2]))
            for bold in re.finditer(r"^\s*(?:(?:[-+*]|\d+\.)\s+)?\*\*([^*]+)\*\*", line):
                indent = len(line) - len(line.lstrip())
                labels.append((index, indent, bold[1]))
            item = re.match(r"\s*(?:\|\s*)?(\d+)\.\s", line)
            if item:
                self.targets[item[1]].append(Target(item[1], index, index + 1))
        for i, (start, indent, title) in enumerate(labels):
            next_label = next((pos for pos, depth, _ in labels[i + 1:]
                               if pos > start and depth <= indent), len(lines))
            next_heading = next((pos for pos, _, _ in headings if pos > start), len(lines))
            target = Target(title, start, min(next_label, next_heading))
            self.targets[name(title)].append(target)
            short = re.sub(r" \(#\d+\)$", "", name(title))
            if short != name(title):
                self.targets[short].append(target)
        definitions = link_definitions(lines)
        for i, (start, level, title) in enumerate(headings):
            end = next((pos for pos, depth, _ in headings[i + 1:] if depth <= level), len(lines))
            target = Target(title, start, end)
            self.targets[name(title)].append(target)
            slug = heading_slug(title, definitions)
            anchor = slug
            suffix = 0
            while anchor in self.anchors:
                suffix += 1
                anchor = f"{slug}-{suffix}"
            self.anchors[anchor] = target
        self.longest_first = sorted(self.targets, key=len, reverse=True)
        self.scopes = sorted(self.anchors.values(), key=lambda target: target.end - target.start)

    def procedure_at(self, line):
        return next((part for part in self.scopes if part.start <= line < part.end), self.whole)

    def numbered_table(self, lines):
        first = next((n for n, text in enumerate(lines) if re.match(r"^\|\s*1\. ", text)), None)
        return self.procedure_at(first) if first is not None else self.whole

    def title_prefix(self, text):
        # A heading can itself contain "and" or "with". Prefer its full spelling,
        # but never let a shorter heading hide an unknown suffix in a citation.
        stop = r"(?=$|[.,:;)\]|\"\n]|\s+(?:and|or|to|as|for|says?|bounds|when|with|section|above|below)\b|\s*\()"
        for title in self.longest_first:
            if text.casefold().startswith(title) and re.match(stop, text[len(title):]):
                return text[:len(title)]
        return None

    def find(self, title, parent):
        return next((target for target in self.targets.get(name(title), ())
                     if parent.start <= target.start < parent.end), None)


FILE = re.compile(r"(?<![\w/.-])`?((?:[.\w-]+/)*[\w-]+\.md)`?(?=,|'s |’s )")
NUMBER = re.compile(r"\b(?:steps?|items?)\s+(\d+(?:\s*(?:to|and|[–-])\s*\d+)*)", re.I)
# A prose citation can run into another clause without closing punctuation.
END_TITLE = re.compile(r"[,.:;()\]\n|\"]|\s+(?:(?:for|when|under|above|below|says?|bounds|as)\b|"
                       r"with\b|and (?=[A-Z]|steps?\b|items?\b)|or (?=[A-Z]))")


LOCAL = re.compile(r"\b(?:[Ff]ollow|[Ss]ee|under) (?=[A-Z])")
STEP_BEFORE = re.compile(r"\b((?:step|item) (\d+)) (?:of|in) (?:the )?$", re.I)
ARROW = re.compile(r"(?<!\[)\b([A-Z][a-z]+) → (?=[A-Z])")


DEFINITION = re.compile(r"^ {0,3}\[([^\]]+)\]:\s*(<[^>]+>|\S+)")


@dataclass(frozen=True)
class MarkdownLink:
    start: int
    end: int
    label: str
    href: str


BRACKETS = re.compile(r"\\[^\n]|\[|\]|\n[ \t]*\n")
PATH_TOKEN = re.compile(r"\\[^\n]|[^()\\\s]+|[()]")
LINK_END = re.compile(r"""(?:\s+(?:"(?:\\.|[^"])*"|'(?:\\.|[^'])*'|\((?:\\.|[^()])*\)))?\s*\)""")


def inline_destination(text, pos):
    """Read an angle destination or a path with balanced parentheses, then an optional title."""
    while pos < len(text) and text[pos].isspace():
        pos += 1
    start = pos
    if text.startswith("<", pos):
        angle = re.match(r"<([^<>\n]*)>", text[pos:])
        if not angle:
            return None
        href = angle[1]
        pos += angle.end()
    else:
        depth = 0
        while (token := PATH_TOKEN.match(text, pos)):
            if token[0] == ")" and depth == 0:
                break
            if token[0] == "(":
                depth += 1
            elif token[0] == ")":
                depth -= 1
            pos = token.end()
        if depth:
            return None
        href = text[start:pos]
    end = LINK_END.match(text, pos)
    if end:
        return end.end(), href


def link_definitions(lines):
    definitions = {}
    for line in lines:
        match = DEFINITION.match(line)
        if match:
            definitions.setdefault(name(match[1]), match[2])

    return definitions


def markdown_links(text, definitions):
    openings = []
    consumed = 0
    for token in BRACKETS.finditer(text):
        if token.start() < consumed:
            continue
        if token[0] == "[":
            openings.append(token.start())
        elif token[0].startswith("\n"):
            openings.clear()
        elif token[0] == "]" and openings:
            start = openings.pop()
            label = text[start + 1:token.start()]
            end = token.end()
            if text.startswith("(", end):
                destination = inline_destination(text, end + 1)
                if not destination:
                    continue
                end, href = destination
            else:
                if not definitions or text.startswith(":", end):
                    continue
                ref = re.match(r"\[([^\]\n]*)\]", text[end:])
                key = name(ref[1] or label) if ref else name(label)
                if key not in definitions:
                    continue
                href = definitions[key]
                if ref:
                    end += ref.end()
            consumed = end
            yield MarkdownLink(start, end, label, href)


# Comments and code spans can cross source lines. Keep positions for diagnostics.
LITERAL = re.compile(r"<!--.*?(?:-->|\Z)|(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)", re.S)


def markdown_prose(root, path, keep_code):
    text = "\n".join(prose(path, (root / path).read_text(encoding="utf-8")))

    def mask(match):
        if keep_code and match[1]:
            return match[0]
        return re.sub(r"[^\n]", " ", match[0])

    return LITERAL.sub(mask, text)


def heading_slug(title, definitions):
    for link in reversed(list(markdown_links(title, definitions))):
        title = title[:link.start] + link.label + title[link.end:]
    # Preserve underscores inside code or identifiers. Only paired emphasis
    # delimiters around words disappear from the rendered heading.
    parts = []
    for span in re.split(r"((?<!`)(?:`+)[^`]+`+)", title):
        if not span.startswith("`"):
            span = re.sub(r"(?<![\w\\])(_{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", span)
            span = html.unescape(re.sub(r"</?[A-Za-z][^>]*>", "", span))
        parts.append(span)
    return re.sub(r"[^\w -]", "", "".join(parts).lower()).strip().replace(" ", "-")


def overview_link_failures(root):
    """Check Markdown links from the repository overview and glossary, including same-page links."""
    root = root.resolve()
    anchors = {}
    failures = []
    for source in ("README.md", "GLOSSARY.md"):
        text = markdown_prose(root, source, keep_code=False)
        for link in markdown_links(text, link_definitions(text.splitlines())):
            url = urlsplit(link.href.removeprefix("<").removesuffix(">"))
            path = re.sub(r"\\([^\w\s])", r"\1", unquote(url.path)) or source
            if url.scheme or url.netloc or not path.lower().endswith(".md"):
                continue
            target = (root / path.lstrip("/")).resolve()
            anchor = unquote(url.fragment)
            if target.is_relative_to(root) and target.is_file():
                if not anchor:
                    continue
                if target not in anchors:
                    markup = markdown_prose(root, target.relative_to(root).as_posix(), keep_code=True)
                    anchors[target] = Sections(markup.splitlines()).anchors
                if anchor in anchors[target]:
                    continue
                problem = f"missing #{anchor}"
            else:
                problem = "missing file"
            line = text.count("\n", 0, link.start) + 1
            failures.append(f"{source}:{line}: {text[link.start:link.end]} → {path}: {problem}")
    return failures


def references(text, lines, source, indexes):
    """Yield the source location, pointer, destination and any following qualifiers."""
    paths = indexes
    for link in markdown_links(text, link_definitions(lines)):
        url = urlsplit(link.href.removeprefix("<").removesuffix(">"))
        if url.scheme or url.netloc:
            continue
        path = posixpath.normpath(posixpath.join(posixpath.dirname(source), url.path)) if url.path else source
        tail = text[link.end:]
        numbered_contract = path.endswith((".py", ".sh")) and (
            NUMBER.match(tail.lstrip(", ")) or STEP_BEFORE.search(text[:link.start]))
        local_fragment = (url.fragment and path.endswith(".md")
                          and not any(covers(outside, path) for outside in UNROUTED))
        if path in paths or numbered_contract or local_fragment:
            yield link.start, text[link.start:link.end], path, unquote(url.fragment), tail
    for file in FILE.finditer(text):
        candidates = pointer_targets(source, file[1])
        path = next((p for p in candidates if p in paths), None)
        if path is None and re.match(r"(?:,\s+|'s )(?:[A-Z][a-z]|step |item )", text[file.end():]):
            if not any(covers(outside, p) for outside in UNROUTED for p in candidates):
                path = candidates[0]
        if path:
            yield file.start(), file[0], path, "", text[file.end():]
    for arrow in ARROW.finditer(text):
        path = "docs/agents/" + arrow[1].lower() + ".md"
        if path in paths:
            yield arrow.start(), arrow[0], path, "", ", " + text[arrow.end():]
    for cue in LOCAL.finditer(text):
        tail = text[cue.end():]
        if ARROW.match(tail):
            continue
        path = source
        # An unqualified continuation can name the section of the last cited
        # file: e.g. "under Evidence comment" after a review.md citation.
        previous = list(FILE.finditer(text, 0, cue.start()))
        if previous and not indexes[source].title_prefix(tail):
            last = previous[-1]
            context = text[last.end():cue.start()]
            if "\n" not in context:
                path = next((p for p in pointer_targets(source, last[1]) if p in paths), source)
        yield cue.start(), cue[0], path, "", ", " + tail
    for paren in re.finditer(r"(?<![\]\w])\(([A-Z][\w -]+)\)(?=[.,;:]|\s*(?:\||\n|$)|\s+and\b)", text):
        if paren[1].isupper() or re.match(r"[A-Z]+\d* for ", paren[1]):
            continue
        if not text[:paren.start()].endswith(("'s form ", "’s form ")):
            yield paren.start(), "(", source, "", ", " + paren[1] + ")"
    # Standalone steps belong to the current procedure. Qualified references
    # above (including a link or file *after* the number) already have a file.
    for number in NUMBER.finditer(text):
        after = text[number.end():]
        if re.match(r" (?:of|in) (?:the )?[`\[]", after):
            continue
        yield number.start(), "", source, "", ", " + number[0]


def standalone_scope(index, lines, source, path, line, text, start):
    if path != source:
        return index.numbered_table(lines)
    scope = index.procedure_at(line)
    if source == "docs/agents/build.md" and scope.title == "CI":
        return index.numbered_table(lines)
    # These role passages refer back to the role's main steps across sections.
    # The wording identifies the reference, while the role file supplies the target.
    before = text[max(0, start - 45):start].lower()
    after = NUMBER.match(text, start).end()
    if (before.endswith(("reading and claiming (", "branch from ", "pr opens at ", "restart at "))
            or text[after:].startswith("'s evidence and review")
            or (before.endswith(" as ") and text[after:].startswith(" says"))):
        return index.find("Steps", index.whole) or scope
    return scope


def qualifiers(tail, index):
    """Each comma narrows the target. 'and' introduces another target in the same file."""
    form = re.match(r"^('s form \()([^()]+)\)", tail)
    if form:
        yield form[1], form[2], [form[2]]
        return
    while True:
        sep = re.match(r"^(,\s+|(?:'s|’s)\s+|\s+and\s+)", tail)
        if not sep:
            return
        tail = tail[sep.end():]
        number = NUMBER.match(tail)
        if number:
            values = []
            for part in re.split(r"\s+and\s+", number[1], flags=re.I):
                bounds = re.split(r"\s*(?:to|[–-])\s*", part, flags=re.I)
                first, last = int(bounds[0]), int(bounds[-1])
                # A range longer than the whole document cannot resolve.
                if last < first or last - first > index.whole.end:
                    values.append(part)
                else:
                    values.extend(str(n) for n in range(first, last + 1))
            yield sep[1], number[0], values
            tail = tail[number.end():]
            continue
        if not re.match(r"(?:[A-Z]|`[\w-]+`(?![/\w]))", tail):
            return
        stop = END_TITLE.search(tail)
        title = index.title_prefix(tail) or (tail[:stop.start()] if stop else tail)
        if not title or ".md" in title or re.match(r"`?[^ ]+\.(?:md|py|sh|json)", tail):
            return
        yield sep[1], title, [title]
        tail = tail[len(title):]


# These adopted-document citations explicitly point beyond the ticket's Markdown set.
ADOPTED_CONTRACTS = {".github/governance/gate.py", ".github/governance/merge_watch.py"}


def section_failures(root, paths, outside_contracts=()):
    texts = {path: prose(path, (root / path).read_text(encoding="utf-8")) for path in sorted(paths)}
    indexes = {path: Sections(lines) for path, lines in texts.items()}
    failures = []
    for source, lines in texts.items():
        # Flatten soft line breaks while keeping hard paragraph boundaries and line numbers.
        parts = []
        starts = []
        offset = 0
        for line in lines:
            starts.append(offset)
            part = line.strip() + (" " if line.strip() else "\n")
            parts.append(part)
            offset += len(part)
        text = "".join(parts)
        consumed_numbers = set()
        for start, pointer, path, anchor, tail in references(text, lines, source, indexes):
            line = bisect_right(starts, start) - 1
            where = f"{source}:{line + 1}"
            standalone_number = not pointer
            if standalone_number and start in consumed_numbers:
                continue
            if path not in indexes:
                # A trailing step still belongs to the named file when that file
                # is missing or intentionally outside the adopted Markdown set.
                number = re.match(r",\s*(" + NUMBER.pattern + ")", tail, re.I)
                if number:
                    consumed_numbers.add(start + len(pointer) + number.start(1))
                    pointer += number[0]
                if path not in outside_contracts:
                    failures.append(f"{where}: {pointer} → {path}: missing file")
                continue
            index = indexes[path]
            parent = (standalone_scope(index, texts[path], source, path, line, text, start)
                      if standalone_number else index.whole)
            cursor = start + len(pointer)
            if anchor:
                parent = index.anchors.get(anchor)
                if parent is None:
                    failures.append(f"{where}: {pointer} → {path}: missing #{anchor}")
                    continue
            peers = parent
            for separator, literal, names in qualifiers(tail, index):
                pointer += (separator if pointer and not pointer.endswith((" ", "(")) else "") + literal
                if separator.strip() == "and":
                    parent = peers
                else:
                    peers = parent
                literal_start = text.find(literal, cursor)
                if literal_start >= 0:
                    if NUMBER.fullmatch(literal):
                        consumed_numbers.add(literal_start)
                    cursor = literal_start + len(literal)
                if parent == index.whole and literal.lower().startswith("step"):
                    parent = index.find("Steps", parent) or parent
                matches = [index.find(title, parent) for title in names]
                if not all(matches):
                    failures.append(f"{where}: {pointer} → {path}: missing {literal}")
                    break
                parent = matches[-1]
            else:
                before = STEP_BEFORE.search(text[:start])
                if before and index.find(before[2], parent) is None:
                    failures.append(f"{where}: {before[0]}{pointer} → {path}: missing {before[1]}")
    return failures
