"""Rule-based validation of dimension metadata files (CSV), EPM-style.

The file format mimics a metadata import for a planning application: one row per
member with its parent, alias, data storage and account type. All names and
rules here are examples. They are configurable and are NOT the official Oracle spec.
"""

from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ERROR, WARNING = "ERROR", "WARNING"


@dataclass(frozen=True)
class Rules:
    max_name_length: int = 80
    forbidden_chars: str = '"[]|\\/'
    name_pattern: str = r"^[A-Za-z0-9][A-Za-z0-9 _\-\.&]*$"
    valid_storage: tuple = ("Store", "Never Share", "Shared", "Dynamic Calc", "Label Only")
    valid_account_types: tuple = ("Expense", "Revenue", "Asset", "Liability", "Equity", "Statistical")
    root_parents: tuple = ("", )  # members with these parents are roots


@dataclass(frozen=True)
class Issue:
    severity: str
    rule: str
    row: int  # 1-based data row (header excluded); 0 = file-level
    member: str
    message: str

    def __str__(self) -> str:
        where = f"row {self.row}" if self.row else "file"
        return f"[{self.severity}] {self.rule} ({where}, '{self.member}'): {self.message}"


@dataclass
class Member:
    row: int
    name: str
    parent: str
    alias: str
    storage: str
    account_type: str


REQUIRED_COLUMNS = ("Member", "Parent", "Alias", "Data Storage", "Account Type")


def load(path: str | Path) -> list[Member]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"Missing required column(s): {', '.join(missing)}")
        return [
            Member(
                row=i,
                name=r["Member"],
                parent=r["Parent"],
                alias=r["Alias"],
                storage=r["Data Storage"],
                account_type=r["Account Type"],
            )
            for i, r in enumerate(reader, start=1)
        ]


def validate(members: list[Member], rules: Rules | None = None) -> list[Issue]:
    rules = rules or Rules()
    issues: list[Issue] = []
    add = lambda sev, rule, m, msg: issues.append(Issue(sev, rule, m.row, m.name, msg))  # noqa: E731
    pattern = re.compile(rules.name_pattern)

    # --- per-member rules -------------------------------------------------
    for m in members:
        if not m.name.strip():
            add(ERROR, "NAME_EMPTY", m, "member name is empty")
            continue
        if m.name != m.name.strip():
            add(ERROR, "NAME_WHITESPACE", m, "name has leading or trailing spaces")
        if len(m.name) > rules.max_name_length:
            add(ERROR, "NAME_TOO_LONG", m, f"{len(m.name)} chars (max {rules.max_name_length})")
        bad = sorted({c for c in m.name if c in rules.forbidden_chars})
        if bad:
            add(ERROR, "NAME_FORBIDDEN_CHARS", m, f"contains forbidden character(s): {' '.join(bad)}")
        elif not pattern.match(m.name.strip()):
            add(WARNING, "NAME_PATTERN", m, "name does not match the naming convention")
        if m.storage not in rules.valid_storage:
            add(ERROR, "STORAGE_INVALID", m, f"'{m.storage}' is not one of {list(rules.valid_storage)}")
        if m.account_type and m.account_type not in rules.valid_account_types:
            add(ERROR, "ACCOUNT_TYPE_INVALID", m, f"'{m.account_type}' is not one of {list(rules.valid_account_types)}")
        if m.parent == m.name:
            add(ERROR, "SELF_PARENT", m, "member is its own parent")

    # --- duplicates (shared members legitimately repeat a name) ------------
    base_members = [m for m in members if m.storage != "Shared"]
    counts = Counter(m.name for m in base_members)
    for m in base_members:
        if counts[m.name] > 1:
            add(ERROR, "DUPLICATE_MEMBER", m, f"name appears {counts[m.name]} times as a non-shared member")

    # --- hierarchy ---------------------------------------------------------
    names = {m.name for m in base_members}
    for m in members:
        if m.parent not in rules.root_parents and m.parent not in names:
            add(ERROR, "ORPHAN_PARENT_MISSING", m, f"parent '{m.parent}' does not exist")
        if m.storage == "Shared" and m.name not in names:
            add(ERROR, "SHARED_WITHOUT_BASE", m, "shared member has no base member with the same name")

    issues.extend(_find_cycles(base_members, rules))

    # --- alias hygiene -----------------------------------------------------
    alias_counts = Counter(m.alias.strip().lower() for m in base_members if m.alias.strip())
    for m in base_members:
        a = m.alias.strip().lower()
        if a and alias_counts[a] > 1:
            add(WARNING, "ALIAS_DUPLICATE", m, f"alias '{m.alias}' is used by {alias_counts[a]} members")

    # --- structure ---------------------------------------------------------
    children = defaultdict(list)
    for m in members:
        children[m.parent].append(m)
    for m in members:
        if m.storage == "Label Only" and not children.get(m.name):
            add(WARNING, "LABEL_ONLY_LEAF", m, "Label Only member has no children")
    return sorted(issues, key=lambda i: (i.row, i.rule))


def _find_cycles(members: list[Member], rules: Rules) -> list[Issue]:
    parent_of = {m.name: m.parent for m in members}
    row_of = {m.name: m.row for m in members}
    reported: set[str] = set()
    out: list[Issue] = []
    for start in parent_of:
        seen, node = [], start
        while node in parent_of and node not in rules.root_parents:
            if node in seen:
                cycle = seen[seen.index(node):]
                key = "|".join(sorted(cycle))
                if len(cycle) > 1 and key not in reported:
                    reported.add(key)
                    out.append(
                        Issue(ERROR, "HIERARCHY_CYCLE", row_of[cycle[0]], cycle[0], "cycle: " + " -> ".join(cycle + [cycle[0]]))
                    )
                break
            seen.append(node)
            node = parent_of[node]
    return out


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    members: int = 0

    @property
    def errors(self) -> int:
        return sum(i.severity == ERROR for i in self.issues)

    @property
    def warnings(self) -> int:
        return sum(i.severity == WARNING for i in self.issues)

    @property
    def ok(self) -> bool:
        return self.errors == 0


def run(path: str | Path, rules: Rules | None = None) -> Report:
    members = load(path)
    return Report(issues=validate(members, rules), members=len(members))
