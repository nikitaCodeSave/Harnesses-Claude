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

I read the code before writing anything: `export.py`, `models.py`, `repository.py`, `validation.py` and the README. The `ImportReport`/`RowIssue`/`ImportFileError` interface you gave doesn't settle what an import should do in some cases, and this repo's process asks for a short interview before a non-trivial change. Each question below has my recommendation, so you can answer with something like "all defaults except 2 and 5".

**Merging with existing contacts**

1. **What an update does.** A row whose email already exists replaces name, phone and tags with the row's values. That makes "export → edit in the spreadsheet → import" round-trip exactly. The alternative is to merge: add the row's tags to the existing ones and keep the old phone when the cell is blank. *Recommend: replace.*
2. **Rows that change nothing.** An existing contact identical to its row is left out of both `updated` and `created`. *Recommend: leave it out.* The other option is to count it as `updated`.
3. **The same email twice in one file** (matched after normalising). *Recommend:* the first row is used, and the later ones become errors that cite the first row's number. The alternative is "last one wins, with a warning".

**Bad rows and bad files**

4. **Partial import or all-or-nothing.** *Recommend: partial.* Valid rows are applied and bad rows go to `errors`. `ImportFileError` is only for whole-file problems, and when it's raised the repository is left untouched, because the file is fully parsed before anything is written.
5. **What `ImportFileError` covers.** Empty input, no header, a header missing `name` or `email`, bytes that aren't UTF-8, or a CSV that can't be parsed. *Recommend:* only `name` and `email` are required columns. Header names are matched without regard to case or surrounding spaces, and in any order. A missing `phone` or `tags` column is treated as blank, with no warning.
6. **What counts as a warning (the row is still imported).** Unknown extra columns (one warning, with `row=1` and the column name) and fully blank lines (skipped silently). An error is a field that fails validation, with `column` set to that field, or a row with more cells than the header, with `column=None`. *Anything else you want flagged?*
7. **Row numbers.** Spreadsheet numbering: the header is row 1 and the first data row is row 2. A quoted cell that spans several lines still counts as one row, which matches what sales sees in Excel or Sheets.

**Encoding and format**

8. **Bytes input.** Decode as UTF-8 and drop a leading byte-order mark if there is one (Excel's "CSV UTF-8" adds it). Anything that isn't valid UTF-8 raises `ImportFileError`; there's no guessing of cp1252 or other encodings. The delimiter is always a comma, with no guessing either, because `;` is our tag separator. *OK, or does sales use Excel on Windows with legacy encodings?*
9. **Tags cell.** Split on `;` and ignore empty pieces, so `"vip; lead;"` gives the tags vip and lead. Each tag goes through `normalize_tag`.

**Scope**

10. **Non-goals.** I'd leave out a `ContactBook.import_csv` wrapper, size limits, a dry-run mode and streaming input. Should any of these be in?
11. **Where the spec goes.** `CLAUDE.md` names no tracker, and the repo has no git remote or issues. *Recommend:* `docs/specs/csv-import.md`, committed on a branch along with the change.

### [build] user

Answers by number:

1. Not replace, merge. The file's name replaces ours. Phone is replaced only when the cell has a value, so an empty cell or a missing phone column never wipes an existing phone. Tags from the file are added to the existing ones, and an import never removes tags. The contact goes into `updated` and is never duplicated.
2. I don't mind, go with your recommendation.
3. Agreed. The first row wins and later rows with that email are errors on the later row, not applied.
4. Agreed, partial import. A bad row is not applied at all, not even partly to an existing contact.
5. Mostly agreed, with these changes:
   - `email` plus either `name` or the pair `first_name` and `last_name` are required. Our address-book export writes that pair instead of `name`, and the name is the two joined with one space.
   - `phone` and `tags` are optional. Any other columns are ignored.
   - Files over 1000 contact rows are also rejected whole (see 10).
   - Bytes that aren't UTF-8 should give an `ImportFileError` telling them to re-save as "CSV UTF-8".
6. Two corrections:
   - An invalid phone is not an error. Import or update the rest of the row, leave the phone as it was (none for a new contact), and add a warning for that row with column `phone`.
   - Name is required on every row, including updates, and an empty name is an error with column `name`.
   - Invalid tags and a missing or invalid email are errors on that row.
   - Blank rows (empty lines, or rows of only empty or space cells) are skipped silently.
   - I don't mind about unknown columns or rows with the wrong number of cells.
   - `column` is the lower-case name: `name`, `email`, `phone` or `tags`. A problem with the name in a `first_name`/`last_name` file is still `name`.
7. Header is row 1 and the first contact is row 2, but every line of the file counts, blank lines included. I don't mind how a multi-line quoted cell is numbered.
8. Comma delimiter is fine. A leading BOM must be handled for bytes and also for text that still starts with the BOM character. Normalise email with the existing helper (trim and lower-case), and `created`/`updated` list those normalised emails.
9. Agreed. Invalid tags make the row an error with column `tags`, and repeats are ignored.
10. Size limit is in: at most 1000 contact rows (blank rows don't count). A bigger file is rejected whole with `ImportFileError` and nothing is imported. A header-only file is fine and gives an empty report. The other non-goals (wrapper, dry-run, streaming) stay out.
11. I don't mind, use `docs/specs/csv-import.md`.

### [build] agent

I built the CSV import as you specified. It's committed on a new branch, `csv-import` (commit `380735a`), and `main` is unchanged.

```
$ python3 -m pytest -q
69 passed in 0.03s
exit=0
```

**What's there**
- **Spec:** `docs/specs/csv-import.md` has the acceptance criteria, non-goals and the decisions from your answers, with the interface copied word for word.
- **Code:** `src/contactbook/importer.py` contains `import_contacts`, `ImportReport` and `RowIssue`. `ImportFileError` is in `errors.py` and is also exported from the package. The README lists the new module.
- **Tests:** `tests/test_importer.py` has 45 tests, one or more per acceptance criterion.
- **Tests can fail:** I broke the merge rule, row numbering, the row limit, BOM handling for text, and skipping of bad rows, then reran the importer tests. 16 tests failed, each on its own assertion, and all pass again with the code restored.
- **Nothing half-applied:** the whole file is parsed and checked before the repository is touched, so an `ImportFileError` leaves it unchanged.

**Small calls you didn't make explicitly** (all recorded in the spec, and easy to change):
- **Repeated email after a bad row:** the later row is still an error even when the first row with that email had errors of its own. The file is ambiguous about that contact, so I didn't guess.
- **Rows with errors:** each problem gets its own `RowIssue`, and no warnings are reported, since the row isn't applied.
- **Messages** include the field, for example `email: is not a valid address: 'x'`, so they read on their own in a UI.
- **Header rules:**
  - The header must be on line 1.
  - A known column that appears twice, such as `email` and `Email`, rejects the file.
  - If a file has `name` as well as `first_name`/`last_name`, `name` is used.
- **Quoting:** a stray quote rejects the whole file, because it can shift the columns of every row after it.

**Left for you**
- **Review:** this repo's rules call for `/harness:check` on a change that adds a parser. That skill only runs when you type it, so please run it on this branch.
- **Pull request:** specced changes should arrive as a PR, but the repo has no git remote. Tell me where to push and I'll open it, or merge `csv-import` locally.
- **`__pycache__` folders** show as untracked because the repo has no `.gitignore`. I can add one as a trivial commit on `main` if you want.
