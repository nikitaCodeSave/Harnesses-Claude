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

Before I write this I need a few decisions from you. The interface is fixed, but several behaviours would change what Sales sees and are hard to change once other code relies on them. I've read the code (`Contact.create`, the repository, `export.py`). Each question below has my recommendation, so you can reply "all as recommended except N".

**Importing and updating**
1. **An email that's already in the repo.** I'd overwrite the name. A non-blank phone overwrites; a blank phone keeps the existing one. Tags are merged (union), so importing a sheet never deletes data. The alternative is "the row replaces the whole contact", which matches the export exactly but means a blank phone cell clears a stored number.
2. **A row that would change nothing.** I'd leave it out of `updated` and not report it. The alternative is listing every matched email in `updated`.
3. **Bad rows.** I'd import the valid rows, skip the invalid ones and list each in `errors`. The alternative is all-or-nothing: any error and nothing is imported. That's safer, but one typo blocks a 500-row file.
4. **The same email twice in one file** (after normalising). I'd keep the first row and make each later one an error naming the row it duplicates. The alternative is that the last row wins, with a warning.
5. **One bad field in a row** (e.g. an invalid tag). I'd treat it as an error for the whole row, so we never store half a row. The alternative is dropping the bad tag, importing the rest and adding a warning.

**File format**
6. **Header.** I'd require one, matched without regard to case or surrounding spaces, in any column order. `name` and `email` are required; `phone` and `tags` are optional. Unknown columns are ignored with one warning (`row=1`, `column=<name>`). A missing required column or a repeated column name raises `ImportFileError`.
7. **Encoding for `bytes`.** I'd accept UTF-8 with or without the BOM Excel adds, and raise `ImportFileError` for anything else. The alternative is falling back to cp1252, which is what Excel on Windows saves as plain "CSV". That avoids rejecting files, but it can silently garble names that are in some other encoding.
8. **Delimiter.** I'd accept only commas, like the export. Excel in many European locales saves with `;`, and `;` is also our tag separator, so auto-detecting it would be guesswork. A file whose header is a single cell containing `;` would get an `ImportFileError` that tells the user to save with commas.
9. **Row numbers in `RowIssue.row`.** I'd use spreadsheet row numbers: the header is row 1 and the first contact is row 2. A cell with a line break inside quotes still counts as one row.
10. **Edge cases.** Blank lines are skipped silently. A header with no rows returns an empty report. An empty file raises `ImportFileError`. A row with more cells than the header is an error; one with fewer cells treats the missing ones as blank.

**Process**
11. **Where the spec goes.** The repo has no issue tracker and no git remote, so I can't open a PR. I'd put the spec in `docs/specs/csv-import.md` and commit it with the code on a branch named `feature/csv-import`. Or tell me where you keep specs.

Not in scope unless you say otherwise: a dry-run mode, a row or size limit, a CLI or HTTP endpoint, and changes to `export.py`.

### [build] user

Going by your numbers:

1. Agreed.
2. I don't mind. Use your recommendation.
3. Agreed. A bad row is not applied at all, not even partly to an existing contact.
4. Agreed.
5. Agreed for tags: an invalid tag makes the row an error. An invalid phone is different: import or update the rest of the row, leave the phone as it was (none for a new contact), and add a warning on that row with column `phone`.
6. Mostly agreed, with one correction. Sales' address-book export writes `first_name` and `last_name` columns instead of `name`. Accept that pair as the name column, with the name being the two joined by one space. Problems with it are reported under column `name`. I don't mind how you handle repeated column names or unknown columns, as long as unknown columns are never an error.
7. Agreed. Text input that still starts with the BOM character must also work. The error for non-UTF-8 bytes should tell people to re-save as "CSV UTF-8".
8. I don't mind. Use your recommendation.
9. Agreed, with one clarification. Every line of the file counts toward the row number, blank lines included. A blank line is skipped but still uses up its row number.
10. Agreed on blank lines, the header-only file and the empty file. Rows where every cell is empty or only spaces, like the `,,,` lines Excel leaves at the bottom, are also skipped silently. I don't mind about rows with too many or too few cells.

Scope: there is a size limit. A file has at most 1000 contact rows, not counting blank rows. A bigger file is rejected whole with `ImportFileError` and nothing is imported. A header-only file is fine and gives an empty report.

Also, name is required on every row, including rows that update an existing contact. An empty name is an error on that row, with column `name`.

11. I don't mind. Use your recommendation.

### [build] agent

The CSV import is built and committed on a new branch, `feature/csv-import` (commit `39bfb22`). It follows the interface you gave and every decision from your answers. The spec is in `docs/specs/csv-import.md`; it lists each rule as a check and has a table of decisions, with what was rejected and why.

**Done check:** `python3 -m pytest -q` exits 0 with 71 passed (44 + 3 new import tests, the rest existing).

**Tests can fail:** I deliberately broke 13 behaviours one at a time, for example making blank lines not count, replacing tags instead of merging them, letting a later duplicate win, or applying a row partly. Each break made the matching test fail on its own check, not on an import error, and the code was restored each time. One break got through at first: the test for joining `first_name` and `last_name` couldn't tell a missing space apart. I fixed that test and it now catches it.

**What the code review changed:**
- **A stray quote could lose rows silently.** Python's lenient CSV parser lets one unterminated quote swallow every row after it into a single cell. Those rows were neither imported nor reported. I switched to strict parsing, so malformed quoting now rejects the whole file and the error names the row. A side effect: text after a closing quote, like `"Ann" Lee`, is also rejected, though lenient parsing would have read it as `Ann Lee`. I've added this to the spec.
- **Row limit:** reading stops as soon as the file goes over 1000 rows, instead of parsing the whole file first. The header is checked before the row count, so a large `;`-separated file gets the "save it with commas" message.
- **Messages:** an invalid phone on a new contact now says "imported without a phone" rather than "phone not changed". An error for too many cells now names the column of the stray value.

**Details I decided myself** (all in the spec):
- If a file has both `name` and `first_name`/`last_name`, `name` wins and the other two get a warning.
- The pair only counts as the name column when both columns are present.
- Blank header cells are ignored silently.
- An email only counts as a duplicate if an earlier *valid* row in the file used it.
- I also added `ImportFileError` to the package's top-level exports.

**What's left:**
- **No pull request:** the repo has no remote, so the work is on the branch. The project's process asks for a PR on spec'd work; once there's a remote, that's `git push -u origin feature/csv-import` and opening a PR.
- **Review type:** the project's rules call for `/harness:check` on parser changes, but that skill isn't available in this session, so I used the built-in `/code-review` instead.
- **`__pycache__` folders:** running the tests creates them and the repo has no `.gitignore`. I left them uncommitted rather than adding a `.gitignore` you didn't ask for.
