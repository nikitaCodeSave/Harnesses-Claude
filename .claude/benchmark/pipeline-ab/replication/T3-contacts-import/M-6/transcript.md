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

I've read the codebase (entity, validators, repository, export). Before I write the spec, there are some behaviour decisions only you can make. Each one has my recommended default, so you can reply "defaults OK" or change just the numbers you disagree with.

**Existing contacts and duplicates**
1. **Email already in the repo.** The row updates that contact. My recommendation is **full replace**: name, phone and tags become what the row says, so an empty phone cell clears the phone and the tags cell replaces the tag set. The other option is a **merge**, where empty cells keep the current value and tags are added to the existing ones. Replace means "re-import an edited export" works as expected. Merge is safer if Sales' sheets are often incomplete.
2. **Existing contact the row doesn't change.** I'd put it in neither `created` nor `updated`, and add no warning. Another option is to list it under `updated` anyway.
3. **Same email twice in one file.** I'd use the first row, then report each later row as an error ("duplicate of row N") and skip it. The other options are "last one wins, with a warning" or "reject the whole file".

**Errors**
4. **Partial import.** A row that fails validation (bad email, bad phone, missing name or an invalid tag) is skipped and reported in `errors`, with `column` set to the field that failed. Valid rows are still imported. The other option is **all-or-nothing**: if any row has an error, nothing is written. This choice matters most. Partial import suits big messy lead sheets. All-or-nothing makes a fixed file safe to simply import again.
5. **What raises `ImportFileError`** (the whole file is rejected and nothing is written):
   - bytes that aren't valid UTF-8
   - an empty file, or a header with no data rows
   - no header row, or a missing `name` or `email` column
   - a malformed CSV structure

   Alternatively, a file with only a header could return an empty report instead of an error.

**File format**
6. **Encoding.** I'd accept UTF-8 and strip a UTF-8 BOM, which Excel adds. I'd reject other encodings (Windows-1252 and similar) with `ImportFileError` rather than guessing. The other option is to fall back to cp1252 silently, but that risks garbled names.
7. **Header handling:**
   - Columns are matched by name, ignoring case and surrounding spaces, so their order doesn't matter.
   - `phone` and `tags` are optional columns.
   - Unknown extra columns are ignored, with one warning (`row=1`, `column=<name>`).
   - The delimiter is `,` only, the same as the export. Some European Excel locales save with `;`; I'd reject those files with a clear message rather than guess the delimiter.
8. **Row numbers.** `row` would be the spreadsheet row number: header = 1, first data row = 2, counting physical lines, so Sales can go straight to the row in Excel. Fully blank rows are skipped silently.
9. **Tags cell.** I'd split it on `;` like the export does, and ignore empty pieces such as a trailing `;`.
10. **Size limit.** I'd set none for now. The other option is to cap the number of rows.

**Logistics**
11. **Where the spec goes.** The project has no issue tracker configured and no git remote. I'd write it to `docs/specs/csv-import.md` and do the work on a branch `csv-import`. Without a remote I can't open a PR, so the branch would be ready for you to push. If you have a tracker you'd rather use, tell me where.

### [build] user

Answers by number:
1. Not a full replace. Use a merge: name is required on every row and the file's value replaces ours; phone is replaced only when the cell has a value (an empty cell or missing phone column never wipes an existing phone); tags from the file are ADDED to existing ones, an import never removes tags. A bad row is not applied at all, not even partly.
2. Don't mind, go with your recommendation.
3. Agreed: first row wins, each later row with that email is an error on that later row and is skipped.
4. Partial import is right, with column set on each error. One correction: a bad phone is NOT an error. Import/update the rest of the row, leave the phone as it was (none for a new contact), and add a warning for that row with column `phone`. Missing name, bad email, invalid tag are errors.
5. Mostly right, but: a header-only file is fine, return an empty report, not an error. A completely empty file is an error. Invalid UTF-8 bytes is an error telling them to re-save as "CSV UTF-8". Missing email column, or missing name column, is an error, but the name column can also be given as first_name + last_name (see 7). A file over 1000 contact rows is also an error (see 10). Malformed CSV structure: don't mind.
6. Agreed: UTF-8, strip BOM for bytes, and also handle text input that still starts with the BOM character. Reject other encodings.
7. Case-insensitive, space-trimmed, any order, phone/tags optional: agreed. Addition: our address-book export writes `first_name` and `last_name` instead of `name`; accept that pair as the name column, with the name being the two joined with one space (problems with it are reported under column `name`). Unknown columns: ignore or warn, just never an error. Delimiter: don't mind, go with your recommendation.
8. Agreed, with detail: every line of the file counts toward the row number, blank lines included. Rows that are empty or only spaces/commas are skipped silently, no warning. `column` in reports is the lower-case name: name, email, phone or tags.
9. Agreed: split on `;`, normalise each tag with the existing helper, ignore empty pieces and repeats; an invalid tag makes the row an error (column `tags`).
10. Set a limit: at most 1000 contact rows per file (blank rows don't count). A bigger file is rejected as a whole with ImportFileError and nothing is imported; people should split it.
11. Don't mind, go with your recommendation.
Also: normalise emails with the existing helper (trim + lower-case); created/updated list normalised emails.

### [build] agent

I've built the CSV import following your answers, on a new branch `csv-import`; nothing is committed yet. `python3 -m pytest -q` exits 0 with 71 passed in 0.05s, including 47 new tests in `tests/test_importer.py`.

**What changed**
- **Spec:** `docs/specs/csv-import.md` has what and why, the interface you fixed (copied verbatim), the acceptance criteria as checks, non-goals, and each decision with what it was chosen over.
- **`src/contactbook/importer.py`:** contains `import_contacts`, `ImportReport` and `RowIssue` as you specified. It reads and checks the whole file (decoding, header, 1000-row limit) before writing anything, so an `ImportFileError` leaves the repository untouched.
- **`src/contactbook/errors.py`:** adds `ImportFileError(ContactError)`, which is also exported from the package. The README file list mentions the new module.

**Checking the tests can fail:** I broke seven behaviours on purpose: tag merge, keeping the old phone, the BOM in text input, in-file duplicates, row numbers, the row limit, and bad phone as a warning. The tests for each failed on their own assertions, and the code is restored. This turned up one weak spot in the bad-phone code, which I rewrote.

**Decisions I made that the interview didn't cover** (all recorded in the spec; tell me if any should change):
- If the first row with an email is itself an error, a later valid row with that email is imported. Only valid rows count as "first".
- Every failing field in a row is reported, and a bad phone gets a warning even on a row that's skipped, so the row can be fixed in one pass.
- If the file has both `name` and `first_name`/`last_name`, `name` is used and the other two get the unknown-column warning.
- Two columns with the same name (e.g. two `email` columns) reject the whole file. Cells beyond the header width are ignored with a warning.
- Leading blank lines before the header are allowed and still count toward row numbers.
- For a `;`-separated file, the "no email column" message adds a hint about the separator.

**Next steps**
1. **Review:** this change adds a parser, so the project rule calls for `/harness:check`. That skill can only be started by you, so please run `/harness:check docs/specs/csv-import.md`. I'll reproduce what it finds and fix what's real.
2. **Commit and PR:** after the review, I'll commit on `csv-import`. Since there's no remote, I can't open a PR; the branch will be ready for you to push. I'd also add a `.gitignore` for the `__pycache__/` folders the tests created, because the repo has none.
3. **Tracker:** no issue tracker is configured, so I couldn't search open issues before editing, and the spec lives in the repo instead.
