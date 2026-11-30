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

I've read the package. Before I write the spec, there are a few decisions the interface leaves open. I've put my recommendation on each, so you can just say "agree" or change specific ones.

**1. When a row's email already exists, what does the update do?** The `updated` list means existing contacts get updated, but there are two ways to do it:
- **(a) Replace:** the row becomes the contact, so an empty phone or tags cell clears that field. This makes export, edit, re-import round-trip exactly.
- **(b) Merge:** empty cells leave the stored value alone, and tags are added to the existing ones. This is safer when a sales sheet only has name and email, but you can't clear a field by importing.
- **Recommendation: (a) when the column is in the file, and leave the field alone when the column is missing entirely.** A sheet with only `name,email` won't wipe phones, and a full export round-trips. This is hard to undo once sales relies on it, so it's your call.

**2. When some rows are bad, does anything get imported?**
- **(a) Partial:** valid rows go in and bad rows end up in `errors`.
- **(b) All-or-nothing:** any error means nothing is written.
- **Recommendation: (a).** The report having both `created` and `errors` suggests this, and a 2,000-row leads sheet with three typos shouldn't fail as a whole. For (a), I'd check every row first and then write, so the repository is never left half-updated by an unexpected exception.

**3. The same email appears twice in one file.** Recommendation: the first row wins, and each later row is an **error** ("duplicate of row N"). Silently letting the last row win would hide mistakes in the data.

**4. Errors vs warnings.** Errors mean the row was skipped: missing or invalid name or email, an invalid phone, a duplicate in the file. Warnings mean the row was imported but something was noted. My proposed warnings:
- a single invalid tag is dropped and the rest of the row is imported (or should a bad tag be an error?)
- unknown extra columns are ignored, with one warning on the header row (`row=1`, `column=<name>`)
- a contact that's identical to the stored one is still reported in `updated`. Alternatively it could go in neither list; which do you prefer?

**5. What `ImportFileError` covers.** It's raised for an empty file, no header, a missing `name` or `email` column, a duplicate column, or bytes that can't be decoded. Headers would match case-insensitively with whitespace trimmed, columns could be in any order, and `phone` and `tags` would be optional columns. Should there also be a row or size limit?

**6. Encoding of `bytes`.** I'd use UTF-8 and strip the BOM that Excel adds with "CSV UTF-8". Excel's plain "CSV" on Windows saves as cp1252, though. Options:
- **(a)** UTF-8 only; anything else raises `ImportFileError` and tells the user to re-save as CSV UTF-8.
- **(b)** Fall back to cp1252.
- **Recommendation: (a).** Guessing an encoding can silently corrupt names like "Zoë", while the error message is actionable.

**7. Delimiter.** Excel in European locales saves with `;`, which is also our tag separator. I'd accept only `,` (the format the export writes), and treat a header that parses as a single column containing `;` as an `ImportFileError` with a clear hint. Should semicolon files be supported instead?

**8. Row numbers.** I'd use the spreadsheet row number, with the header as row 1, so sales can find the row in Excel. Fully blank rows would be skipped silently, and a row with more cells than the header would be an error.

**9. Non-goals and housekeeping.**
- No `ContactBook.import_*` method and no changes to the HTTP or CLI layers.
- `import_contacts` and the new classes get exported from `__init__`.
- There's no issue tracker configured and no git remote. Should I write the spec to `docs/specs/csv-import.md` and deliver on a branch instead of a PR?

### [build] user

Going through your points by number:

1. Merge, not replace. Please change this. An empty phone cell, or a missing phone column, never wipes a phone we already have. Phone is replaced only when the cell has a value. Tags from the file are added to the existing ones, and an import never removes tags. The name from the file replaces ours, and name is required on every row, including updates. An existing contact goes into `updated` and is never duplicated.
2. Agree, (a) partial. A bad row is not applied at all, not even partly to an existing contact.
3. Agree. The first row wins, and each later row with that email is an error on that later row and is not applied.
4. Two changes. Invalid tag: the row is an error (column `tags`), not a dropped tag. Invalid phone: this is not an error. Import or update the rest of the row, leave the phone as it was (none for a new contact), and add a warning with column `phone`. Unknown columns: ignoring them is fine, with or without a header warning, as long as it's never an error. Identical contact: I don't mind where it's listed.
5. Agree with that list. A duplicate column is your call. Two additions. Name columns: a file with `first_name` and `last_name` instead of `name` is valid. That pair counts as the name column, and the name is the two joined with one space. Row limit: yes, at most 1000 contact rows. Blank rows don't count. A bigger file is rejected as a whole with `ImportFileError` and nothing is imported. A header-only file is fine and gives an empty report.
6. Agree, (a). Also, text input that still starts with the BOM character must work too.
7. I don't mind. Comma only is fine.
8. The row number is the spreadsheet row, with the header as row 1, and every line counts, blank lines included. Blank rows, meaning empty lines or rows where all cells are empty or spaces, are skipped silently. I don't mind what happens with rows that have more cells than the header. The `column` in an issue is the lower-case `name`, `email`, `phone` or `tags`.
9. Fine. Write the spec to `docs/specs/csv-import.md` and deliver on a branch.

### [build] agent

The CSV import is built and committed on branch `csv-import` (`5d9aef7`). It still needs one review, which you'll have to start yourself.

**Done:** `python3 -m pytest -q` gives `79 passed in 0.04s`, exit 0. That's the existing 24 tests plus 55 new ones in `tests/test_importer.py`, one or more for each acceptance criterion in `docs/specs/csv-import.md`.

To check the new tests can fail, I broke the importer 9 ways, one at a time: tags overwritten instead of added, an empty cell wiping the phone, writing before all rows are checked, no duplicate-email check, the BOM kept, a bad phone treated as an error, blank lines not counted in row numbers, the limit one row too low, and a bad tag silently dropped. Each change made the tests covering that behaviour fail on their assertions, never on an import error. The code was restored after each one.

**What's in the change:**
- `src/contactbook/importer.py` has `import_contacts`, `ImportReport` and `RowIssue`, exactly as your interface specifies.
- `ImportFileError` is in `errors.py`.
- All four are also exported from the `contactbook` package.
- It checks every row first and only then writes, so a file that is rejected (for example, over 1000 rows) leaves the repository unchanged.

**Decisions I made where you left it open** (all recorded in the spec):
- A column that appears twice, like `Email` and `email`, rejects the whole file.
- If `name` and `first_name`/`last_name` are all present, `name` is used.
- Unknown columns are ignored but get one warning each on row 1 (with no column set), so a header like `Phone Number` doesn't silently drop phones.
- "First row wins" applies even when that first row was rejected: a later corrected row with the same email is still an error. This follows your wording literally, but it could annoy sales. Tell me if you'd rather the first *valid* row win.
- A row with errors reports only errors, not warnings.
- A row with extra non-blank cells (usually an unquoted comma) is an error.
- A file that looks semicolon-separated gets a hint in the error message.

**Next:**
1. Run `/harness:check docs/specs/csv-import.md`. Your setup requires it for parser changes, and it can only be started by you.
2. There's no git remote, so there's no pull request. The branch is ready to merge or push when you are.
3. After review, the spec can be closed: every line of it is now covered by a test or the commit message.

Unrelated: the repo has no `.gitignore`, so `__pycache__/` folders show up as untracked. I left them alone. Adding a `.gitignore` would be a trivial commit on main if you want it.
