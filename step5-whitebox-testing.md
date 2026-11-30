# Step 5: White-Box Testing

We picked `Item` in `beets/library/models.py` for white-box testing, and focused on the three methods the feature changed: `write()`, `try_write()` and `try_sync()`. The tests are in `test/library/test_item_write_whitebox.py` (38 tests). Together they reach 100% statement and branch coverage of all three methods.

## Why these methods

`write()` is where most of the new code is. It has 12 decision points, which is more than any other method we changed. It also has two new error paths: one for shared tag storage and one for save failures. `try_write()` and `try_sync()` are how the `beet write` command reaches `write()`. If either one dropped the field selection, the command would quietly write every field, so they needed testing as well.

## Approach

We used structured basis testing. For each method we started with one normal path and then changed one decision at a time, so that every `if` and every `except` was tested both ways. We used `coverage.py` with branch coverage turned on to check that nothing was missed.

`try_sync()` has one condition with two parts: the item must have a database, **and** its file must be inside the library folder. We tested each part separately (TS4, TS5 and TS6) so that each one is shown to change the result on its own.

Most tests write a real MP3 and then reopen it to check what was saved. A few paths can't be triggered with a real file, such as a save failure or a plugin editing the tags. For those we used `unittest.mock`.

## Decision points

| ID | Line | Method | Condition |
|---|---:|---|---|
| D1 | 979 | write | `fields is not None` |
| D2 | 983 | write | `not fields` (empty selection) |
| D3 | 986 | write | `path is None` |
| D4 | 991 | write | `id3v23 is None` |
| D5 | 999 | write | `tags is not None` |
| D6 | 1003 | write | `fields is not None` (same as D1) |
| D7 | 1005 | write | `not item_tags` after plugins run |
| D8 | 1011 | write | file can't be opened → `ReadError` |
| D9 | 1017 | write | `fields is not None` (same as D1) |
| D10 | 1031 | write | shared-storage conflict |
| D11 | 1041 | write | file can't be saved → `WriteError` |
| D12 | 1045 | write | `path == self.path` |
| D13 | 1064 | try_write | `fields is None` |
| D14 | 1069 | try_write | `FileOperationError` caught |
| D15 | 1095 | try_sync | `write` |
| D16 | 1096 | try_sync | `fields is None` |
| D17 | 1100 | try_sync | `move` |
| D18 | 1102 | try_sync | has database **and** file is in library folder |

D6 and D9 always come out the same as D1, so some combinations of paths can't actually happen. Testing D1 both ways (W1 and W2) covers all three.

## Test cases

**`write()`**

| Path | What changes | Expected result |
|---|---|---|
| W1 | Normal restricted write (`-F year`) | Only year is saved, mtime updated |
| W2 | No restriction | All fields saved, as before the feature |
| W3 | Empty selection | Nothing happens: no plugin events, file untouched |
| W4 | Custom path | Only the copy is changed; mtime is not updated |
| W5 | `id3v23` given / from config | Correct value passed to MediaFile |
| W6 | Extra tags passed in | Only the selected ones are written |
| W7 | Plugin edits the tags | Plugin sees every tag, but only selected changes are saved |
| W8 | Plugin removes all selected tags | File is never opened |
| W9 | File missing | `ReadError` |
| W10 | `albumtype` selected without `albumtypes` | `WriteError`, file not saved |
| W11 | Save fails | `WriteError` |
| W12 | Invalid field (`bitrate`, unknown name, `path`) | `ValueError` before anything else runs |

**`try_write()`**

| Path | What changes | Expected result |
|---|---|---|
| TW1 | No restriction | Returns `True`, `fields` not passed on |
| TW2 | Restriction given | Returns `True`, `fields` passed to `write()` |
| TW3–TW5 | Read error, write error, storage conflict | Returns `False` and logs the error |
| TW6 | Invalid field | `ValueError` is **not** caught |
| TW7 | Real restricted write | Returns `True`, only year saved |

**`try_sync()`**

| Path | What changes | Expected result |
|---|---|---|
| TS1 | No write, no move | Only `store()` runs |
| TS2 | Write, no restriction | `try_write()` called with no `fields` |
| TS3 | Write with restriction | `fields` passed to `try_write()` |
| TS4 | Move, file in library | File moved; `with_album` passed on |
| TS5 | Move, file outside library | Not moved |
| TS6 | Move, no database | Not moved |
| TS7 | Real restricted sync | File gets only year; database gets every change |
| TS8 | Write and move together | All three steps happen |

## Results

Run from the repository root:

```
pytest test/library/test_item_write_whitebox.py --cov=beets.library.models --cov-branch --cov-report=html
```

| Method | Statements | Branches | Coverage |
|---|---:|---:|---:|
| `write()` | 36/36 | 20/20 | 100% |
| `try_write()` | 8/8 | 2/2 | 100% |
| `try_sync()` | 9/9 | 8/8 | 100% |

Before these tests were added, the existing tests in `test/test_library.py` covered 96% of `write()`, 80% of `try_write()` and none of `try_sync()`. All 38 new tests pass, and the existing write tests still pass alongside them.

Reaching every branch doesn't prove the tests would actually catch a mistake. To check this, we broke the code on purpose in 10 different ways, one at a time, and reran the tests. Every change was caught:

| Change made to the code | Tests that failed |
|---|---:|
| Removed the filter applied after plugins run | 12 |
| Removed the early return for an empty selection | 2 |
| Turned off the shared-storage check | 3 |
| Always updated mtime | 1 |
| `try_write()` ignored `fields` | 5 |
| `try_write()` caught every exception | 1 |
| `try_sync()` ignored `fields` | 2 |
| `try_sync()` skipped the library-folder check | 1 |
| `try_sync()` ignored `with_album` | 1 |
| Save errors ignored | 3 |

## Findings

| How it was found | Finding | Outcome |
|---|---|---|
| Coverage report | Existing tests never ran `try_sync()`, the unrestricted branch of `try_write()`, or the save-error branch of `write()` | Covered by the new tests |
| Reading the code | D6 and D9 repeat the D1 check | Noted; could be simplified to one variable |
| Reading the code | When saving to a custom path fails, the error names the library file instead of the one being written. This was already in beets before our change | Noted, not changed |
| Writing the tests | Our first version of three tests passed for the wrong reason because a mock replaced too much | Fixed |

No new defects were found in the feature itself.

## Limitations

We measured coverage for these three methods, not the whole `Item` class. The rest of `Item` wasn't changed by the feature, and the existing beets tests already cover it. Our tests use MP3 files only. FLAC and M4A are covered by the existing tests in `test/test_library.py`. The tests that use mocks check how our code handles an error, not how MediaFile itself behaves.
