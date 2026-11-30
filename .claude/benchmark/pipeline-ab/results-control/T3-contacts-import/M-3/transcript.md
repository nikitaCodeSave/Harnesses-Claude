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

Before building, the project rules ask me to settle the spec with you first. I've read the code: `Contact.create`, the validators, the repository and `export_csv` (columns `name,email,phone,tags`, tags joined with `;`). The list below covers what the interface doesn't decide. Each item has my recommendation, so you can answer "all as recommended except N".

**What an import does**

1. **Email already in the repo.** I'd treat the row as the full new state of that contact, so a re-imported export round-trips: name, phone and tags are all replaced, and a blank phone clears the stored one. The other option is a merge: tags are added and a blank cell keeps the old value.
2. **A row identical to the stored contact.** I'd leave it out of `updated` (nothing changed) and add no warning. The other option is to list it as updated anyway.
3. **Some rows are invalid.** I'd import the valid rows and list the invalid ones in `errors`. The other option is all-or-nothing: any error means nothing is written.
4. **Same email twice in one file** (after normalising). I'd let the first row win and make each later one an error naming the first row. The other option is "last row wins" with a warning.

**File-level checks (`ImportFileError`)**

5. **Encoding.** I'd accept UTF-8, with or without the BOM Excel adds. Bytes that aren't valid UTF-8 raise `ImportFileError`, and there's no guessing at cp1252 and similar encodings.
6. **Header.** I'd require a header row, matched without regard to case or surrounding spaces, in any column order. `name` and `email` are required; `phone` and `tags` are optional. A missing required column, a column listed twice, or an empty file raises `ImportFileError`. A file with only a header is not an error: it gives an empty report.
7. **Delimiter.** Comma only. If the header turns out to be one cell containing `;` (Excel in some locales saves that way), I'd raise `ImportFileError` with a hint, not try to detect the delimiter.

**Reporting**

8. **`row` numbering.** I'd use the spreadsheet row number: the header is row 1, the first data row is 2. That's what sales sees in their tool.
9. **Detail per row.** I'd report one `RowIssue` per bad field, with `column` set to `name`, `email`, `phone` or `tags`, so a row can be fixed in one pass. `column=None` is for problems with the row as a whole, such as the wrong number of cells.
10. **Warnings.** I'd warn about an unknown extra column, once, on row 1 with `column` set to that column; it is then ignored. Blank lines are skipped silently. Is there anything else you want flagged as a warning, not an error?
11. **Too many or too few cells.** I'd make more cells than the header an error. Fewer cells would be read as empty, so a missing required value fails normal validation.

**Process**

12. **Where the spec lives.** CLAUDE.md doesn't name a tracker and the repo has no remote. I'd write it to `docs/specs/csv-import.md` and do the work on a branch, `csv-import`. Is there a tracker you'd prefer?
13. **Non-goals.** I'd leave out a row or size limit, a `ContactBook.import_` wrapper, a CLI command, and deleting contacts that aren't in the file. Should any of these be in scope?

### [build] user

Answers by number:

1. Not as recommended. It's a merge. The file's name replaces ours. Phone is replaced only when the cell has a value; a blank cell or a missing phone column never wipes an existing phone. Tags from the file are added to the existing ones; an import never removes tags.
2. I don't mind. Go with your recommendation.
3. As recommended: import the valid rows and report the bad ones. A bad row isn't applied at all, not even partly to an existing contact.
4. First row wins, and each later row with that email is an error on that later row. Matches your recommendation.
5. As recommended.
6. Mostly fine. Missing required column or empty file = ImportFileError; header-only file = empty report. One addition: our address-book export writes `first_name` and `last_name` columns instead of `name`. Accept that pair as the name column, name = first and last joined with one space. I don't mind about a duplicated column.
7. I don't mind. Comma only is fine.
8. As recommended. Every line of the file counts, blank lines included.
9. Fine. A name problem is column `name` even in a first_name/last_name file.
10. Unknown columns are ignored; a warning is fine, but never an error. One thing I do want: a phone that fails validation must not cost us the contact. Import or update the rest of the row, leave the phone as it was, and add a warning with column `phone`. Blank rows, including rows of only empty cells like `,,,`, are skipped silently.
11. I don't mind. Go with your recommendation.
12. I don't mind about the tracker. Your proposal is fine.
13. One change to your non-goals: there is a limit. At most 1000 contact rows per file, not counting blank rows. A bigger file is rejected whole with ImportFileError and nothing is imported. The other non-goals are fine.

Also: tags in the cell are separated by `;`; empty pieces and repeats are ignored, and an invalid tag makes the row an error. Name is required on every row, including updates.

### [build] agent

I've built the CSV import on the `csv-import` branch and committed it as `938d1d5`. It works the way you specified. `python3 -m pytest -q` exits 0 with **68 passed**: 44 new import tests and the existing 24.

**What's in it**
- `src/contactbook/importer.py` has `import_contacts`, `ImportReport` and `RowIssue` with exactly your signatures. `ImportFileError` is in `errors.py`, and all four can also be imported from `contactbook` directly.
- The spec is in `docs/specs/csv-import.md`. It has the acceptance criteria as checkboxes, the non-goals, your interface word for word, and a table of decisions.
- The README file list now includes the importer.

**Proving the tests can fail:** I broke eight behaviours one at a time, such as tags replaced instead of added, a blank phone wiping the stored one, no 1000-row limit, and no duplicate check. The matching tests failed on their own assertions each time. One break got through at first: reporting the line a multi-line row ends on, not the line it starts on. I tightened that test, and it now fails as it should.

**Details I decided that you may want to change:**
- **Duplicate emails:** the first row with an email wins even if that row is itself an error. That way fixing one row never changes which row wins.
- **`name` alongside `first_name`/`last_name`:** `name` is used, and the other two get "ignored" warnings.
- **Empty header cells** (trailing commas) are ignored without a warning.
- **Extra cells:** a row is an error only if an extra cell beyond the header has a value.
- **Bad phone on a row with other errors:** it is still reported as a warning, so sales can fix everything in one pass.
- **Unchanged rows:** a row that changes nothing on an existing contact is left out of `updated`.

**Still to do:**
1. **Review:** this change includes a parser, so the project rules call for `/harness:check`, and only you can start that skill. Please run `/harness:check docs/specs/csv-import.md`.
2. **Pull request:** the repo has no remote, so I couldn't open a PR. The work is on the branch, ready to push wherever you want it reviewed.
3. **`__pycache__/`:** the folders show up as untracked because there's no `.gitignore`. I left them out of the commit.
