"""Build an auditable per-case JSON/HTML report from real pytest JUnit output.

Usage: python extra/selective_write_test_report.py RESULTS.xml OUTPUT_DIRECTORY
No test outcomes are inferred from test names or expected results.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import html
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

# Requirement and oracle descriptions for feature-specific cases. Parameters
# remain in each case's original pytest name, including expected values.
FEATURE_CASES = {
    "test_write_selection": (
        "FR1, FR2, FR7",
        (
            "Reopened file year/title/comments equal parameter values; "
            "database comments stay replace; mtime is current."
        ),
    ),
    "test_preview_is_read_only": (
        "FR4",
        (
            "Only year differences appear; write is not called; bytes and "
            "database record are unchanged."
        ),
    ),
    "test_empty_selection_is_read_only": (
        "FR1, FR2",
        "No synchronization, byte changes or database changes, including force.",
    ),
    "test_invalid_selection_writes_nothing": (
        "FR5",
        (
            "UserError precedes all writes; both files and all database "
            "records remain unchanged."
        ),
    ),
    "test_unselected_changes_do_not_trigger_write": (
        "FR1, FR4",
        (
            "Equal selected year produces no output and no write despite "
            "other differences."
        ),
    ),
    "test_force_writes_only_selected_equal_field": (
        "FR1, FR7",
        "One actual save occurs despite equal year; title and comments stay unchanged.",
    ),
    "test_query_limits_items": (
        "FR1, FR7",
        "Only the queried track gets year 2026; the other remains 2000.",
    ),
    "test_no_matches": ("FR7", "UserError reports No matching items to write."),
    "test_missing_file_does_not_stop_other_items": (
        "FR7",
        "Missing file is skipped and the remaining track gets year 2026.",
    ),
    "test_read_error_does_not_write": (
        "FR7",
        "ReadError is handled without calling write.",
    ),
    "test_plugin_field_is_valid_and_previewed": (
        "FR1, FR4, FR5",
        "Registered custom field is shown and written; title remains unchanged.",
    ),
    "test_excluding_all_fields_does_not_force_write": (
        "FR2",
        "Excluding every writable field prevents synchronization even with force.",
    ),
    "test_write_failure_continues_to_next_item": (
        "FR1, FR7, QR1",
        (
            "Conflicting file stays byte-identical; a subsequent "
            "nonconflicting file is updated."
        ),
    ),
    "test_missing_option_argument_is_rejected": (
        "FR5",
        (
            "Each missing CLI value exits with status 2; bytes and "
            "database state remain unchanged."
        ),
    ),
    "test_empty_database_values_do_not_clear_unselected_tags": (
        "FR1, FR2, QR1",
        (
            "Year becomes 2026; comments and lyrics stay nonempty on disk "
            "while database values stay empty."
        ),
    ),
    "test_real_preview_is_read_only": (
        "FR4",
        (
            "Only parameter expected_fields are shown; both files' "
            "bytes/mtime and all database records stay unchanged without "
            "mocking writes."
        ),
    ),
    "test_force_with_real_changed_values": (
        "FR1, FR2, FR7",
        (
            "Short/long force writes year 2026 while preserving comments; "
            "title follows selection."
        ),
    ),
    "test_multiple_tracks_are_written": (
        "FR1, FR7",
        "Both MP3 and FLAC get year 2026 while retaining disk title and comments.",
    ),
    "test_unrestricted_write_after_restricted_write": (
        "FR7",
        (
            "A later unrestricted write updates title/comments too; "
            "selection does not leak."
        ),
    ),
    "test_selective_alias_conflict_preserves_file": (
        "QR1",
        (
            "Shared-storage conflict raises WriteError and leaves original "
            "bytes unchanged."
        ),
    ),
    "test_selecting_both_aliases_allows_write": (
        "FR1, QR1",
        "Selecting albumtype and albumtypes permits the new single/live list.",
    ),
    "test_clearing_month_cannot_remove_unselected_day": (
        "QR1",
        "Clearing month alone raises WriteError naming day and preserves file bytes.",
    ),
    "test_selective_write_preserves_shared_storage": (
        "FR1, QR1",
        (
            "Selected component changes; paired component and day remain "
            "unchanged on each format."
        ),
    ),
    "test_empty_selection_has_no_side_effects": (
        "FR1",
        (
            "write/try_write with empty fields opens no MediaFile, sends "
            "no events, changes no bytes or mtime."
        ),
    ),
    "test_invalid_selection_before_events": (
        "FR5",
        "Non-writable bitrate raises ValueError before any plugin event.",
    ),
    "test_extra_tags_obey_selection": (
        "FR1",
        "Additional year tag is written; unselected title is preserved.",
    ),
    "test_listener_receives_full_payload_but_cannot_expand_selection": (
        "FR1, QR2",
        (
            "Listener sees full payload; only its selected year change is "
            "saved; write/after_write order is retained."
        ),
    ),
    "test_listener_removing_selected_tags_skips_save": (
        "FR1, QR2",
        "No save occurs when a listener removes all selected payload keys.",
    ),
    "test_selective_custom_path": (
        "FR1, FR7",
        (
            "Only the alternate file's year changes; its title and "
            "original file's year remain unchanged."
        ),
    ),
    "test_selective_try_write_reports_failure": (
        "FR7",
        "try_write returns False for a write failure.",
    ),
    "test_selective_write_protects_excluded_fields": (
        "FR1, FR2, QR2",
        (
            "Zero clears selected title and year is updated; unselected "
            "comments remain keep."
        ),
    ),
    "test_selective_write_filters_plugin_added_tag": (
        "FR1, QR2",
        "Artwork bytes survive zero inserting an unselected images key.",
    ),
    "test_database_update_remains_independent_of_file_selection": (
        "FR7, QR2",
        (
            "Zero's explicit database update still clears database "
            "comments while file comments remain keep."
        ),
    ),
    "test_selective_write_extended_tag_from_item": (
        "FR1, FR5, QR2",
        "Plugin-added custom tag becomes new while unselected title stays keep.",
    ),
    "test_write_does_not_scrub_excluded_tags": (
        "FR2, QR2",
        "With scrub loaded, year updates and excluded comments remain keep.",
    ),
    "test_scrub_command_still_restores_database_tags": (
        "FR7, QR2",
        (
            "Explicit scrub after selective write restores year and "
            "comments from database."
        ),
    ),
    "test_cli_exclusion_survives_zero_listener": (
        "FR2, QR2",
        (
            "CLI exclusion preserves comments despite zero clearing the "
            "write-event payload."
        ),
    ),
    "test_preview_does_not_run_zero_database_updates": (
        "FR4, QR2",
        (
            "Preview with zero update_database enabled changes neither "
            "bytes nor database record."
        ),
    ),
}


def source_details(root: Path, case: ET.Element) -> tuple[str, str]:
    """Recover descriptions and original assertions for legacy regression cases."""
    filename = case.get("file", "").replace("\\", "/")
    source = root / filename
    name = case.get("name", "").split("[", 1)[0]
    if not filename or not source.is_file():
        return (
            name.replace("_", " "),
            (
                "Existing regression test must complete without assertion or "
                "unexpected exception."
            ),
        )
    tree = ast.parse(source.read_text(encoding="utf-8"))
    line = int(case.get("line", "-1")) + 1
    candidates = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    if not candidates:
        return (
            name.replace("_", " "),
            (
                "Existing regression test must complete without assertion or "
                "unexpected exception."
            ),
        )
    node = min(candidates, key=lambda candidate: abs(candidate.lineno - line))
    description = ast.get_docstring(node) or name.removeprefix("test_").replace(
        "_", " "
    )
    oracles = [
        ast.unparse(n) for n in ast.walk(node) if isinstance(n, ast.Assert)
    ]
    exceptions = [
        ast.unparse(n)
        for n in ast.walk(node)
        if isinstance(n, ast.Call)
        and ("raises" in ast.unparse(n.func) or "assert" in ast.unparse(n.func))
    ]
    expected = (
        "\n".join(oracles + exceptions)
        or "Existing regression test and fixture checks complete without "
        "an unexpected exception."
    )
    return description, expected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("junit", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    cases = []
    for case in ET.parse(args.junit).iter("testcase"):
        name = case.get("name", "")
        identity = case.get("classname", "") + "::" + name
        method = name.split("[", 1)[0]
        description, expected = source_details(root, case)
        requirement = "FR7: existing regression behavior"
        scope = "existing regression"
        if method in FEATURE_CASES:
            requirement, expected = FEATURE_CASES[method]
            scope = "selective write"
        details = [
            child
            for child in case
            if child.tag in {"failure", "error", "skipped"}
        ]
        if any(child.tag in {"failure", "error"} for child in details):
            status = "FAIL"
        elif details:
            status = "SKIP"
        else:
            status = "PASS"
        actual = "\n".join(
            (child.get("message", "") + "\n" + (child.text or "")).strip()
            for child in details
        )
        if not actual:
            actual = (
                "Pytest completed this case without a failed assertion or "
                "unexpected exception."
            )
        cases.append(
            {
                "test_case_id": "TC-"
                + hashlib.sha256(identity.encode()).hexdigest()[:12],
                "requirement": requirement,
                "scope": scope,
                "description": description,
                "expected_result": expected,
                "actual_result": actual,
                "status": status,
                "pytest_case": identity,
                "source_file": case.get("file", ""),
                "duration_seconds": float(case.get("time", "0")),
            }
        )
    summary = dict(Counter(case["status"] for case in cases))
    args.output.mkdir(parents=True, exist_ok=True)
    result = {
        "junit_source": str(args.junit),
        "summary": summary,
        "cases": cases,
    }
    (args.output / "cases.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    rows = []
    for case in cases:
        values = [
            case[key]
            for key in (
                "test_case_id",
                "requirement",
                "description",
                "expected_result",
                "actual_result",
                "status",
                "pytest_case",
            )
        ]
        rows.append(
            "<tr>"
            + "".join(
                "<td><pre>" + html.escape(str(value)) + "</pre></td>"
                for value in values
            )
            + "</tr>"
        )
    heading = html.escape(str(summary))
    document = (
        "<!doctype html><html lang='en'><meta "
        "charset='utf-8'><title>Selective write test results</title>"
        "<style>body{font:14px "
        "system-ui;margin:24px}table{border-collapse:collapse;width:100"
        "%}"
        "th,td{border:1px solid #bbb;padding:8px;text-align:left;vertical-align:top}"
        "th{background:#eef}pre{white-space:pre-wrap;overflow-wrap:anyw"
        "here;margin:0;font:inherit}</style>"
        "<h1>Automated test results</h1><p>" + heading + "</p>"
        "<p>One row per executed or skipped pytest parameter instance. "
        "IDs are deterministic hashes of pytest identities. "
        "Actual results come from JUnit, not inferred expectations. "
        "SKIP is not PASS. Legacy regression expectations "
        "are their original source assertions; parameter values remain "
        "in the pytest identity.</p>"
        "<table><thead><tr><th>Test "
        "ID</th><th>Requirement</th><th>Description</th><th>Expected "
        "result</th>"
        "<th>Actual result</th><th>Status</th><th>Pytest identity / "
        "parameters</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></html>"
    )
    (args.output / "cases.html").write_text(document, encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
