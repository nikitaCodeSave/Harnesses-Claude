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

I've read the codebase: `export.py`, `Contact.create`, the validators, the repository and the errors. The 24 existing tests pass. The interface you gave is fixed. Before I write the spec and build it, a few behaviour questions need your answer, because they change what sales actually gets. Each one has my recommendation, so you can reply "all recommended" or only list where you disagree.

**What an import does to the book**

1. **Email already in the book.** Is that an `updated`? And does the row *replace* the stored contact, or *merge* into it?
   - **Replace (recommended):** the row becomes the contact. A blank phone clears the phone, and the tags in the cell become the tags. Exporting and re-importing gives the same book back. Blank cells in a spreadsheet will wipe data.
   - **Merge:** blank phone keeps the old one and tags are added to the existing ones. It's safer for sparse sheets, but you can never remove a tag or phone through import.
2. **A row identical to the stored contact.** I'd leave it out of both `created` and `updated`, so `updated` means "something changed". The alternative is to list it under `updated` anyway.
3. **Bad rows.** I'd import the valid rows, list each bad row in `errors` and leave it untouched. The alternative is all-or-nothing: one bad row and nothing is written.
4. **Same email twice in one file** (after normalising case and spaces). I'd use the first occurrence and give every later one an error saying it duplicates row N. The other options are "last wins, with a warning" or "the whole file fails".

**When the whole file fails (`ImportFileError`) and what counts as a warning**

5. **File-level failures (recommended):** bytes that aren't UTF-8, an empty file, a missing header, or a header without the `name` or `email` column. I'd decode as `utf-8-sig` so the BOM Excel adds is accepted. Should I also fall back to Windows-1252 (Excel on Windows "CSV" saves), or reject those files with a clear message? I recommend **rejecting**: guessing the encoding can quietly garble names.
6. **Leniency, reported as `warnings` (recommended):**
   - Missing `phone`/`tags` columns are allowed.
   - Header matching ignores case and surrounding spaces.
   - Unknown columns are ignored, with one warning (`row=1`, `column=<header>`).
   - Fully blank rows are skipped silently.
   - A row with more cells than the header gets a warning.

   Any of these you'd rather make errors?

**How problems are reported**

7. **Row numbers** would match what sales sees in the spreadsheet: the header is row 1 and the first contact is row 2. I'd count physical lines, so a quoted cell that spans several lines doesn't shift the numbers after it.
8. **One issue per bad field, or one per row?** I recommend one per field: a row with a bad email *and* a bad phone gets two errors, `column="email"` and `column="phone"`. The message is the validator's own text.
9. **Tags cell:** split on `;` like the export does, and ignore empty pieces such as `vip;;lead` or a trailing `;`. One invalid tag makes the row an error (`column="tags"`). The alternative is to drop that tag with a warning and import the row.

**Housekeeping**

10. **Non-goals (recommended):** size limits, streaming large files, a dry-run mode, and wiring into `ContactBook` or the HTTP API. Should any of these be in scope?
11. **Where the spec goes:** there's no tracker or git remote here. I'd write it to `docs/specs/csv-import.md` and deliver the work on a branch, since this repo has no PR target. Is that right, or do you keep specs somewhere else?

### [build] user

Answers by number:

1. **Merge**, not replace. An existing email goes into `updated` and never becomes a second contact. The file's name replaces ours. A phone is replaced only when the cell has a value, so a blank cell or a missing phone column never wipes one we already have. Tags from the file are added to the existing ones, and an import never removes tags.
2. I don't mind. Use your recommendation.
3. Agreed. Import the good rows, report the bad ones, and don't apply a bad row at all, not even partly to an existing contact.
4. Agreed. The first row wins, and each later row with that email gets an error and isn't applied.
5. Reject non-UTF-8 files with a message telling people to re-save as "CSV UTF-8". Don't guess the encoding. The BOM must work for bytes and also for text input that still starts with the BOM character. A missing required column or an empty file is also a whole-file rejection. The name column can be either `name` or the pair `first_name` and `last_name`, which our address-book export script writes. The contact's name is the two joined with one space.
6. Your list is fine, and unknown columns can be ignored with or without a warning. Header matching ignores case and spaces. Blank rows (empty lines, or rows of only empty cells or spaces) are skipped silently. I don't mind how you treat rows with extra cells.
7. Agreed on header = row 1 and the first contact = row 2. Every line of the file counts, blank lines included.
8. I don't mind one issue per field or one per row. But a bad phone is **not an error**. The rest of the row is still imported or updated, the phone is left as it was (none for a new contact), and you add a *warning* for that row with column `phone`. A bad email is still an error. Report `column` as the lower-case name: `name`, `email`, `phone` or `tags`.
9. Agreed. Split on `;`, normalise each tag with the existing helper, and ignore empty pieces and repeats. An invalid tag makes the row an error with column `tags`.
10. Streaming, dry-run and wiring into `ContactBook` or the HTTP API are out of scope. **A size limit is in scope**: at most 1000 contact rows per file, not counting blank rows. A bigger file is rejected as a whole with `ImportFileError` and nothing is imported. A header-only file is fine and gives an empty report.
11. I don't mind where the spec goes. Your suggestion is fine.

### [build] agent

The CSV import is built and committed on the `csv-import` branch (2 commits), with your interface exactly as given. `python3 -m pytest -q` gives **69 passed** (24 existing tests plus 45 new ones in `tests/test_importer.py`).

**How it behaves:**
- **Contacts already in the book are merged:** the file's name replaces ours, the phone changes only when the cell holds a valid number, and tags are only ever added. I recorded this in `docs/adr/0001-csv-import-merges-into-existing-contacts.md`, because the other packages will rely on it.
- **Rows are checked before anything is written.** Non-UTF-8 files, missing columns, more than 1000 contact rows or broken CSV raise `ImportFileError` and leave the book untouched.
- **Bad rows:** a bad name, email or tag makes the row an error and nothing from it is applied. A bad phone is a warning and the rest of the row goes in. A repeated email is an error; the first row wins.
- **Reporting:** row numbers are the physical line numbers in the file. Rows that wouldn't change anything appear in neither `created` nor `updated`.

**Choices I made where you hadn't specified; overrule any of them:**
1. **"First row wins" is literal.** A later duplicate is rejected even if the first row with that email was itself an error.
2. **`name` beats `first_name`/`last_name`** when a header has both; the ignored columns get a warning.
3. **Header matching also ignores `_` and `-`**, so `First Name` and `E-Mail` match.
4. **A row with an error still reports its phone warning**, so the row can be fixed in one go.
5. **`bytearray` input raises `TypeError`**, since the interface says `str | bytes`.

**Testing and review:**
- **Each test can fail.** I broke six behaviours one at a time, and each broke at least one test on its own assertion. The row-numbering test first passed against broken numbering, so I tightened it until it caught it.
- **The review found one real bug, now fixed.** An unclosed `"` used to fold the rest of the file into one cell and silently drop every later row. Such files are now rejected. I used the built-in `/code-review`, because `/harness:check` (the step the project process names for parser changes) isn't installed here.

**Housekeeping:**
- There's no git remote, so this is a branch, not a pull request.
- The spec in `docs/specs/csv-import.md` stays open until you've accepted the work.
- The repo has no `.gitignore`, so `__pycache__/` folders show as untracked. I left them out of the commits. Should I add one?
