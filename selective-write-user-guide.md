# User Guide: Selective Metadata Writing

The new options let you choose which metadata fields `beet write` copies **from the beets database to your audio files**. Run these commands against your existing beets library.

| Task | Command |
|---|---|
| Write only the year | `beet write -F year` |
| Write year and title | `beet write -F year -F title` |
| Preserve comments while writing other fields | `beet write -e comments` |
| Preserve comments and lyrics | `beet write -e comments -e lyrics` |
| Write only matching tracks | `beet write -F year artist:Beatles` |
| Preview selected changes without modifying files or database records | `beet write -p -F year` |
| Force writing while respecting field restrictions | `beet write -f -F year` |

Use `--field` instead of `-F`, or `--exclude-field` instead of `-e`, if you prefer long options. Repeat the option for each field. Names are case-sensitive; comma-separated lists are not supported.

**Exclusions take precedence.** For example, `beet write -F year -F title -e title` writes only year. If the selection becomes empty, nothing is written, even with force enabled.

Unknown or non-writable field names produce an error. Some fields share underlying tag storage; if writing a selected field would change an unselected field, the write is refused before saving that file. Select both related fields only when you intend to change both.

Running `beet write` without either new option retains its original behavior. These restrictions apply to the write command, not importing.
