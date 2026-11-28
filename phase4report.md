# Assignment 4: Build and Test a New Feature

**Course:** ENGG*4450 - Large-Scale Software Architecture  
**Project:** beets music library management system  
**Feature:** Issue #3720 - Selective metadata writing using `beet write`  
**Branch:** `phase4`  
**Implementation commit:** `5d73020`  
**Date:** November 28, 2026

This report covers assignment steps 2, 3, and 4: the development process, implementation and verification, and automated testing.

## Step 2: Describe the development process

Work followed incremental implementation and verification: inspect the architecture, implement field selection and forwarding, add preservation checks, and expand automated testing. Existing helpers and fixtures were reused to keep changes consistent with beets.

Git separates the work on `phase4` from `main`. Implementation-only commit `5d73020` has been pushed to `origin/phase4`. Tests and documentation remain local and uncommitted at the user's request.

Tools included pytest for automated execution, Ruff for lint and formatting checks, mypy for scoped type checks, and Git for version control. These tools complement behavioral tests by detecting structural and type errors.

Codex assisted with inspection, implementation, tests, documentation, and execution. The team remains responsible for understanding and reviewing the results. No completed independent teammate review, Scrum ceremonies, or Jira updates are claimed.

**Remaining:** Add actual task assignments, Jira sprint/status evidence, and the team's justification and evaluation of its chosen process model.

## Step 3: Build and verify the functions

| Production file | Change |
|---|---|
| [beets/library/field_filter.py](beets/library/field_filter.py) | Adds `FieldFilter` to validate names and resolve inclusions and exclusions. Distinguishes unrestricted writing from an empty selection. |
| [beets/ui/commands/write.py](beets/ui/commands/write.py) | Adds CLI options, validates before writing, limits preview differences, and forwards selections. |
| [beets/library/models.py](beets/library/models.py) | Adds restrictions to `Item.write()`, `Item.try_write()`, and `Item.try_sync()`. Filters tags after plugin callbacks and checks preservation before saving. |

The implementation reuses MediaFile and existing query, error-handling, and synchronization paths. It adds no database schema or production dependency. A restricted write is refused before saving if shared storage would alter an unselected registered field.

Verification combined inspection, static checks, unit tests, real-file integration tests, and regression tests. The following are recorded findings grouped by discovery technique, not an exhaustive defect census.

| Discovery technique | Count and type | Root cause and outcome |
|---|---|---|
| MediaFile inspection and real-file tests | 1 production preservation defect | Shared storage could change unselected metadata. Added a pre-save preservation check during implementation. |
| Scoped mypy analysis | 1 production type defect | `WriteError` received a string instead of an exception. Wrapped the reason in `ValueError` during implementation. |
| Automated test development | 1 test assertion defect | Reloaded artwork objects were compared by identity. Corrected the test to compare image contents. |
| Regression tests and environment inspection | 1 environment finding | `NO_COLOR=1` conflicted with existing color tests. Cleared it for the test process. |
| Full-suite testing and isolated reproduction | 1 unresolved environment/test-portability finding | Windows denied symlink creation in `ImportFeedsTest.test_link_creates_symlink`. Recorded as `TEST-ENV-001`; no production fix or weakened assertion was introduced. |

The unresolved failure does not use selective writing. It has low product impact but prevents a fully passing local suite. Proposed follow-up: separately apply the repository's symlink-capability testing convention and verify the success case on a capable runner.

No new selective-writing production defect was found during the comprehensive testing pass. Passing tests support the tested scenarios, not every format or plugin. Restrictions cannot prevent arbitrary plugins from independently modifying files, and multi-file commands do not roll back earlier successful writes.

## Step 4: Build and run an automated test suite

The tests reuse beets' `TestHelper`, `IOMixin`, plugin helpers, temporary libraries, and existing audio fixtures. They cover inclusion, exclusion, precedence, short and long options, validation, duplicates, empty selections, force mode, queries, missing files, and unrestricted behavior.

Temporary MP3 and FLAC files, plus M4A where applicable, verify metadata before and after writing. Preview tests check file bytes, modification times, and persisted database records. Integration tests cover multiple tracks, plugin-added fields, `zero`, and `scrub`. Existing write, update, modify, and import tests provide regression coverage.

| Test area | Location |
|---|---|
| CLI behavior | [test/ui/commands/test_write.py](test/ui/commands/test_write.py) |
| Item writing and preservation | [test/test_library.py](test/test_library.py) |
| Plugin compatibility | [test/plugins/test_plugin_mediafield.py](test/plugins/test_plugin_mediafield.py), [test/plugins/test_zero.py](test/plugins/test_zero.py), [test/plugins/test_scrub.py](test/plugins/test_scrub.py) |

Recorded execution used Windows, Python 3.12.14, MediaFile 0.17.0, and pytest 9.1.1.

| Test scope | Passed | Skipped | Failed |
|---|---:|---:|---:|
| Feature-specific parameter cases (current run) | 108 | 0 | 0 |
| Relevant regression suite (current run) | 720 | 104 | 0 |
| Earlier full-suite attempt (before test removal) | 2,759 | 213 | 1 |

The current relevant suite was rerun after removing the dedicated class-level test suite. Feature cases are included in the relevant-suite total, not additional results. The full-suite result is historical; the full suite was not rerun for this removal. Both regression runs also reported eight passing subtests. Skips are not passes. The full-suite failure is the symlink finding in Step 3.

[The verification summary](extra/phase4-test-results.rst) contains reproduction commands. The [relevant-suite case report](.reports/functional-verification/relevant-report/cases.html) and [full-suite case report](.reports/testing-audit/full-report/cases.html) provide test IDs, requirements, descriptions, expected results, actual results, and statuses derived from pytest output. Detailed cases are kept outside this report, as required by the assignment.

