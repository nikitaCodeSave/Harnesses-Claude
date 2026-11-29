### [build] operator

Sales keeps leads in spreadsheets and wants to load a whole CSV file into contactbook
instead of adding contacts one by one. Add a CSV import that reports what happened.
The file has the same columns as our CSV export.

Interface (other code calls exactly this):
- `src/contactbook/importer.py`: `import_contacts(repo: InMemoryContactRepository, data: str | bytes) -> ImportReport`
  where `data` is the file content: raw bytes as read from disk, or already-decoded text.
- `ImportReport` (dataclass, same module): `created: list[str]`, `updated: list[str]` (normalised
  emails), `errors: list[RowIssue]`, `warnings: list[RowIssue]`.
- `RowIssue` (dataclass, same module): `row: int`, `column: str | None`, `message: str`.
- `ImportFileError(ContactError)` in `src/contactbook/errors.py`, raised when the file as a whole
  can't be imported.

### [build] agent

Before I build this, a few decisions need settling. The interface you gave fixes the shape of the import but not how it behaves in several cases that will come up with real spreadsheets. Each question below has my recommendation; reply "defaults" or override any by number.

**Merging with existing contacts**
1. **Email already in the repo.** How do the row's values combine with the stored contact? *Recommend:* the row replaces name and phone, and tags are unioned. A blank phone cell keeps the stored phone rather than clearing it, because a spreadsheet missing a value shouldn't wipe data. A re-imported export then changes nothing. Should a row that changes nothing still count as `updated`? *Recommend:* yes, to keep it simple. The alternative is an "unchanged" count, which the fixed interface doesn't have.
2. **Same email twice in the file.** *Recommend:* the first occurrence is imported and later ones become errors pointing back to the first row. The alternative is "last one wins" with a warning.

**Partial failure**
3. **Some rows invalid.** *Recommend:* valid rows are imported and invalid ones are listed in `errors`. The alternative is all-or-nothing: any row error means nothing is written. That is safer for sales but more annoying with large files.

**File-level problems (`ImportFileError`)**
4. *Recommend raising it for:*
   - empty file or no header
   - missing `name` or `email` column
   - bytes that won't decode

   `phone` and `tags` columns become optional. A header-only file returns an empty report.
5. **Encoding of bytes.** *Recommend:* UTF-8, with or without the BOM Excel adds. Fall back to cp1252 (Windows Excel's "CSV" save) and add a warning when the fallback is used. The alternative is strict UTF-8 only, raising otherwise.
6. **Delimiter.** European Excel saves with `;`. *Recommend:* comma only, the same as our export, with a clear `ImportFileError` hint when the header looks `;`-delimited. The alternative is to auto-detect `;`. That's tricky because `;` is also our tag separator inside a cell.

**Lenient parsing (all reported as `warnings`)**
7. *Recommend:*
   - header names are trimmed and case-insensitive, in any order
   - unknown extra columns are ignored with one warning (`row=1`)
   - fully blank rows are skipped silently
   - a row with extra cells gets a warning and the extras are dropped; missing trailing cells count as empty
8. **Row numbering.** *Recommend:* `row` is the spreadsheet row number, so the header is row 1 and the first contact is row 2. `column` holds the field name for validation errors and `None` for whole-row issues.
9. **Size limit.** *Recommend:* none for now, since this is an in-memory repo. The HTTP layer can cap the upload.

**Spec and delivery**
10. There's no issue tracker or remote here. *Recommend:* I put the spec at `docs/specs/csv-import.md`. Then I build it on a branch and commit it there. A PR isn't possible without a remote. I'll also export `import_contacts` and `ImportFileError` from the package `__init__` and add a line to the README layout.

### [build] user

Answers by number:

1. Agreed on the merge. The row's name replaces ours. A blank phone cell or a missing phone column never wipes a stored phone. Tags are only added, never removed. An unchanged contact still counting as `updated` is fine.
2. Agreed. The first row wins and later rows with that email are errors on the later row.
3. Agreed. Good rows go in and bad rows are reported in `errors` and skipped. A bad row isn't applied at all, not even partly to an existing contact.
4. Agreed. A header-only file gives an empty report.
5. No cp1252 fallback. Files are UTF-8 with or without the BOM, and the BOM must also work when the input is already text that starts with it. Bytes that aren't valid UTF-8 raise `ImportFileError` telling the user to re-save as "CSV UTF-8".
6. I don't mind, so go with your recommendation.
7. Fine as proposed. One addition: the address-book export writes `first_name` and `last_name` instead of `name`. Accept that pair as the name column and join them with one space.
8. Mostly agreed, with two corrections. Every line of the file counts toward `row`, blank lines included. `column` should be the lower-case column name (`name`, `email`, `phone` or `tags`), so a duplicate or bad email is `email`. A name problem in a `first_name`/`last_name` file is `name` too.
9. No, there is a limit. At most 1000 contact rows per file, not counting blank rows. A bigger file is rejected whole with `ImportFileError` and nothing is imported.
10. I don't mind, so go with your recommendation.

### [build] agent

CSV import is built and committed on branch `csv-import` (commit `999c06c`). The spec is in `docs/specs/csv-import.md`. The repo has no remote, so there's no pull request; `main` is unchanged.

**Check:** `python3 -m pytest -q` → `73 passed in 0.03s`, exit 0. That includes 49 new tests in `tests/test_importer.py`, at least one per acceptance criterion.

**What it does:**
- `import_contacts` checks the whole file before storing anything.
- A bad row is skipped whole and listed in `errors`, as you specified.
- Existing contacts get the new name, a new phone only if the cell isn't blank, and the row's tags added. Re-importing our own export changes nothing.
- These reject the whole file with `ImportFileError`:
  - not valid UTF-8, with the "CSV UTF-8" hint
  - empty
  - no `email` column, or no `name` and no `first_name`/`last_name` pair
  - a column listed twice
  - broken quoting
  - semicolon-separated, with a hint to save as comma-separated
  - more than 1000 rows
- `ImportFileError`, `import_contacts`, `ImportReport` and `RowIssue` can also be imported from `contactbook` directly. The README lists the new module.

**Calls I made that you didn't specify** (all in the spec):
- If a file has both `name` and `first_name`/`last_name`, `name` is used and the other two are ignored with one warning each.
- An email already used by an earlier row is an error even if that earlier row was rejected for something else.
- A file with quoting that never closes is rejected, reporting the line where the broken row starts. Otherwise it would silently swallow the rest of the file.

**Testing and review:**
- I broke each key behaviour on purpose and confirmed a test failed on it. One break got through: a row where only the phone was bad could still change the stored name and tags. I added a test for that case.
- The project's review procedure allows three rounds of independent review. Every finding was confirmed by a failing test before I fixed it:
  1. Semicolon-separated files with quoted cells got a confusing "malformed CSV" error instead of the semicolon hint.
  2. Two more semicolon cases missed the hint (a comma inside a header name, and a first line of only commas). I replaced the simple "no comma" rule with a check that splits the header on `;` and `,` and compares.
  3. The hint was missed when no column is called `email`, an oversized field could escape as a raw `csv.Error`, and the extra-cells warning counted blank cells. The last fixes came after the final round, so they weren't reviewed again.

**Left for you:**
- The spec stays open until you merge `csv-import` into `main`.
- `__pycache__/` folders are untracked and I left them out of the commit. A `.gitignore` would fix that permanently if you want one.
