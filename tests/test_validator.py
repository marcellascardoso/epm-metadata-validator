from pathlib import Path

import pytest

from epm_validator.cli import main
from epm_validator.validator import Member, Rules, run, validate

EXAMPLES = Path(__file__).parent.parent / "examples"


def m(row, name, parent="Root", alias="", storage="Store", acct="Expense"):
    return Member(row, name, parent, alias, storage, acct)


def rules_hit(members, **kw):
    return {i.rule for i in validate(members, Rules(**kw))}


ROOT = m(1, "Root", parent="", storage="Label Only", acct="")


def test_valid_example_passes():
    report = run(EXAMPLES / "valid_accounts.csv")
    assert report.ok and report.warnings == 0 and report.members == 12


def test_invalid_example_reports_every_planted_problem():
    report = run(EXAMPLES / "invalid_accounts.csv")
    rules = {i.rule for i in report.issues}
    assert {
        "DUPLICATE_MEMBER", "NAME_FORBIDDEN_CHARS", "NAME_WHITESPACE", "STORAGE_INVALID",
        "ACCOUNT_TYPE_INVALID", "ORPHAN_PARENT_MISSING", "SELF_PARENT", "HIERARCHY_CYCLE",
        "SHARED_WITHOUT_BASE", "ALIAS_DUPLICATE",
    } <= rules
    assert not report.ok


def test_duplicate_names_are_errors_but_shared_members_are_allowed():
    base = [ROOT, m(2, "Cash"), m(3, "Cash")]
    assert "DUPLICATE_MEMBER" in rules_hit(base)
    shared = [ROOT, m(2, "Cash"), m(3, "Cash", storage="Shared")]
    assert "DUPLICATE_MEMBER" not in rules_hit(shared)


def test_orphan_parent_detected():
    assert "ORPHAN_PARENT_MISSING" in rules_hit([ROOT, m(2, "Cash", parent="Nowhere")])


def test_cycle_detected_once():
    members = [ROOT, m(2, "A", parent="B"), m(3, "B", parent="C"), m(4, "C", parent="A")]
    cycles = [i for i in validate(members) if i.rule == "HIERARCHY_CYCLE"]
    assert len(cycles) == 1
    assert "A" in cycles[0].message and "B" in cycles[0].message and "C" in cycles[0].message


def test_name_length_limit_is_configurable():
    members = [ROOT, m(2, "x" * 30)]
    assert "NAME_TOO_LONG" not in rules_hit(members)
    assert "NAME_TOO_LONG" in rules_hit(members, max_name_length=20)


def test_label_only_without_children_is_a_warning():
    issues = validate([ROOT, m(2, "Empty", storage="Label Only")])
    hit = [i for i in issues if i.rule == "LABEL_ONLY_LEAF"]
    assert hit and hit[0].severity == "WARNING"


def test_cli_exit_codes(capsys):
    assert main([str(EXAMPLES / "valid_accounts.csv")]) == 0
    assert main([str(EXAMPLES / "invalid_accounts.csv")]) == 1
    assert main(["does-not-exist.csv"]) == 2
    out = capsys.readouterr().out
    assert "RESULT: PASS" in out and "RESULT: FAIL" in out


def test_missing_column_is_a_clear_error(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("Member,Parent\nA,\n")
    assert main([str(bad)]) == 2
    assert "Missing required column" in capsys.readouterr().err


def test_json_output_is_machine_readable(capsys):
    import json

    main([str(EXAMPLES / "invalid_accounts.csv"), "--format", "json"])
    data = json.loads(capsys.readouterr().out)
    assert data["errors"] > 0 and data["issues"][0]["rule"]
