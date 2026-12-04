"""Check the consolidated conditions against the text a rendered version supplies."""

from functools import lru_cache
import re

from materialized_version_support import flat
from policy_rows_312 import ROWS as ROWS_312
from policy_rows_316 import ROWS as ROWS_316
from policy_rows_317 import ROWS as ROWS_317
from policy_rows_318 import ROWS as ROWS_318
from policy_rows_319 import ROWS as ROWS_319
from policy_rows_summary import moved_summary_rows
from policy_rows_v7_slim import slimmed_clauses, unused_failures
from policy_text import Section


HANDOFF = "docs/agents/handoff.md"
EXAMPLES = Section(HANDOFF, "## Examples")
FINAL_HANDOFF = Section(HANDOFF, "## A final handoff")

ROWS = (*ROWS_312, *ROWS_316, *ROWS_317, *ROWS_318, *ROWS_319)


def condition_failures(version, read):
    @lru_cache(maxsize=None)
    def body_of(section):
        return flat(section.read(read(section.path)))

    failures = []
    used = set()
    rows = [entry(version) if callable(entry) else entry for entry in ROWS]
    if version >= 7:
        rows.extend(moved_summary_rows(version))
    for row in rows:
        for role, clauses in (("home", row.home), ("pointer", row.pointers), ("red", row.red), *row.branches):
            for raw_clause in clauses:
                targets = (raw_clause,) if role == "red" else slimmed_clauses(raw_clause, version, used)
                for clause in targets:
                    section = clause.section
                    if version >= 7 and section == EXAMPLES:
                        section = Section(HANDOFF) if role == "red" else FINAL_HANDOFF
                    where = f"row {row.number}, {role}, {section.path}, {section.heading or 'whole file'}"
                    try:
                        body = body_of(section)
                    except (AssertionError, FileNotFoundError) as error:
                        failures.append(f"{where}: {error}")
                        continue
                    if role == "red":
                        if re.search(clause.text, body):
                            failures.append(f"{where}: found old text matching {clause.text!r}")
                    elif clause.text not in body:
                        failures.append(f"{where}: missing {clause.text!r}")
    failures.extend(unused_failures(version, used))
    return failures
