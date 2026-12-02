"""Check the consolidated conditions against the text a rendered version supplies."""

import re

from materialized_version_support import flat
from policy_rows_312 import ROWS as ROWS_312
from policy_rows_316 import ROWS as ROWS_316
from policy_rows_317 import ROWS as ROWS_317
from policy_rows_318 import ROWS as ROWS_318
from policy_rows_319 import ROWS as ROWS_319
from policy_rows_summary import moved_summary_rows, summary_relocations


ROWS = (*ROWS_312, *ROWS_316, *ROWS_317, *ROWS_318, *ROWS_319)


def condition_failures(version, read):
    failures = []
    rows = [entry(version) if callable(entry) else entry for entry in ROWS]
    if version >= 7:
        rows = [summary_relocations(row) for row in rows]
        rows.extend(moved_summary_rows())
    for row in rows:
        for role, clauses in (("home", row.home), ("pointer", row.pointers), ("red", row.red), *row.branches):
            for clause in clauses:
                section = clause.section
                where = f"row {row.number}, {role}, {section.path}, {section.heading or 'whole file'}"
                try:
                    body = flat(section.read(read(section.path)))
                except (AssertionError, FileNotFoundError) as error:
                    failures.append(f"{where}: {error}")
                    continue
                if role == "red":
                    if re.search(clause.text, body):
                        failures.append(f"{where}: found old text matching {clause.text!r}")
                elif clause.text not in body:
                    failures.append(f"{where}: missing {clause.text!r}")
    return failures
