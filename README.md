# EPM Metadata Validator

Catch metadata problems **before** they break an import: duplicate members, orphans, hierarchy cycles, invalid storage types and naming-convention violations in dimension files.

![python](https://img.shields.io/badge/python-3.10%2B-blue) ![dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

## The problem

In planning and consolidation systems, dimensions (accounts, entities, products...) are maintained in files and loaded into the application. A single bad row, such as a parent that does not exist, a repeated name or a cycle in the hierarchy, can make a whole import fail or, worse, load a wrong hierarchy. Reading hundreds of rows by eye does not scale, and naming standards drift over time.

## What it does

A small, dependency-free Python CLI that reads a metadata CSV and applies a set of rules, reporting each issue with severity, rule id, row and a clear message.

| Rule | Severity | Checks |
|---|---|---|
| `DUPLICATE_MEMBER` | error | same name used by more than one non-shared member |
| `ORPHAN_PARENT_MISSING` | error | parent does not exist in the file |
| `HIERARCHY_CYCLE` | error | A -> B -> A loops (reported once, with the path) |
| `SELF_PARENT` | error | member is its own parent |
| `SHARED_WITHOUT_BASE` | error | shared member without a base member |
| `STORAGE_INVALID` / `ACCOUNT_TYPE_INVALID` | error | value outside the allowed list |
| `NAME_FORBIDDEN_CHARS` / `NAME_WHITESPACE` / `NAME_TOO_LONG` / `NAME_EMPTY` | error | naming rules |
| `NAME_PATTERN` | warning | name outside the naming convention |
| `ALIAS_DUPLICATE` | warning | same alias used by several members |
| `LABEL_ONLY_LEAF` | warning | Label Only member with no children |

Exit codes make it usable in a pipeline: `0` pass, `1` validation failed, `2` file/format problem.

## Example

```text
$ epm-validate examples/invalid_accounts.csv
[ERROR] DUPLICATE_MEMBER (row 4, 'Product Sales'): name appears 2 times as a non-shared member
[ERROR] NAME_FORBIDDEN_CHARS (row 7, 'Marketing/Ads'): contains forbidden character(s): /
[ERROR] ORPHAN_PARENT_MISSING (row 7, 'Marketing/Ads'): parent 'Operating Expenses' does not exist
[ERROR] STORAGE_INVALID (row 9, 'Bonus'): 'Sometimes' is not one of ['Store', ...]
[ERROR] HIERARCHY_CYCLE (row 13, 'Region A'): cycle: Region A -> Region B -> Region A
...
15 members checked: 11 error(s), 2 warning(s)
RESULT: FAIL
```

## Usage

```bash
pip install -e ".[dev]"
epm-validate examples/valid_accounts.csv            # exit code 0
epm-validate examples/invalid_accounts.csv --format json
epm-validate file.csv --strict                      # warnings also fail the run
pytest                                              # 10 tests
```

Expected columns: `Member, Parent, Alias, Data Storage, Account Type`.

Rules are plain Python (`Rules` dataclass in `validator.py`), so a team can change the name length, forbidden characters, naming pattern or allowed values:

```python
from epm_validator.validator import Rules, load, validate

issues = validate(load("accounts.csv"), Rules(max_name_length=40))
```

## Important notes

- The sample files are **fictional**. No client data is used.
- The rules and allowed values are **examples inspired by common planning-application practice. They are not the official Oracle specification.** Adjust `Rules` to your application's documented limits before relying on it.

## Design decisions

- **Pure functions over a list of `Member` objects**: `validate()` has no I/O, so every rule is unit tested without touching files.
- **No third-party dependencies**: easy to run in a restricted environment and in CI.
- **Issues are data, not exceptions**: the whole file is checked in one pass and everything wrong is reported together, not one error at a time.

## Next steps

- Load rules from a YAML/JSON file
- Support multiple dimensions and cross-dimension checks
- Export the report to Excel for functional reviewers
