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

Before building, I need some decisions from you. The four names you gave fix the interface, but they leave open what an import actually does to existing data. Those choices are hard to undo once Sales has loaded real files. Each question below has my recommended answer, so you can reply "defaults OK" or change only the ones you disagree with.

**What happens to the data**

1. **The email is already in the repo.** The `updated` list suggests these rows update the contact. If they do, should the file's values replace the stored ones?
   *Recommend:* replace name and phone, and add the file's tags to the existing ones (never remove tags). A blank phone cell keeps the stored phone and does not clear it. A spreadsheet with a blank cell rarely means "delete this".
2. **The same email appears twice in one file.** *Recommend:* the first row wins. Each later row becomes an error that points back to the first row's number. The other options are "last wins" and "merge the rows".
3. **Some rows are invalid.** Should the valid rows still be imported, or should nothing be imported unless every row is valid?
   *Recommend:* import the valid rows, and report each bad row in `errors`.
4. **A row is identical to the stored contact.** *Recommend:* don't list it in `updated`, so that list shows real changes only. Rows like this would be counted nowhere.
5. **One bad tag in a row** (e.g. `vip;!!!`). *Recommend:* reject the whole row as an error. The alternative is to drop just that tag and add a warning.

**What counts as an unreadable file (`ImportFileError`)**

6. *Recommend raising it when:*
   - the bytes are not valid UTF-8
   - the file is empty or has no header
   - the `name` or `email` column is missing

   *Recommend accepting:*
   - a UTF-8 BOM (Excel adds one)
   - headers with different capitalisation or extra spaces
   - missing `phone`/`tags` columns, which count as empty
   - unknown extra columns, which get a warning and are ignored
7. **Excel in some locales saves CSV with `;` between columns.** Should I detect that?
   *Recommend:* no, accept only `,` like our export. A file that uses `;` fails with a clear `ImportFileError` ("expected comma-separated…"). This is because `;` already separates tags inside a cell.
8. **Encodings other than UTF-8** (e.g. Windows-1252 from older Excel). *Recommend:* reject them with a message saying to save as "CSV UTF-8". Guessing the encoding can silently garble names.

**How the report reads**

9. **`RowIssue.row`.** *Recommend:* the line number as the user sees it in the spreadsheet, so the header is row 1 and the first contact is row 2. `column` is `None` for issues that affect the whole row.
10. **Size limit.** *Recommend:* none for now, since everything is in memory. I'd open a ticket for it if you want one.

**Process**

11. This project has no issue tracker configured and no git remote. *Recommend:* I write the spec to `docs/specs/csv-import.md`, build the feature in this session, and commit on a branch. Without a remote I can't open a pull request.

### [build] user

Defaults OK, with these changes:

- Q9: Agreed on the numbering, but every line of the file counts toward the row number, blank lines included. `column` should be the lower-case column the problem is in (`name`, `email`, `phone` or `tags`). Use `None` only when no single column applies.
- Q10: I do want a limit. A file may have at most 1000 contact rows, and blank rows don't count. A bigger file is rejected whole with `ImportFileError` and nothing is imported, because I want people to split it rather than end up with a half-loaded file. A file with only a header is fine: nothing happens and the report is empty.

I don't mind your recommendations on Q4, Q7 and Q11.

### [build] agent

CSV import is in place, built to your answers, and committed on a new branch `csv-import` (commit `8ad8c1b`). There's no git remote, so I couldn't open a pull request.

**Check:** `python3 -m pytest -q` gives `65 passed in 0.02s`, exit 0. That includes 41 new tests in `tests/test_importer.py`, one or more per acceptance criterion in `docs/specs/csv-import.md`. To make sure the key tests can fail, I broke five behaviours one at a time, saw the right test fail on its assertion each time, and restored the code. The five were: blank phone keeps the stored one, row numbering, the 1000-row limit, the BOM, and data under a blank header cell.

**What's in it**
- `src/contactbook/importer.py` contains `import_contacts`, `ImportReport` and `RowIssue`, matching your interface exactly.
- `ImportFileError` is added to `errors.py` and exported from the package.
- The README layout section now lists `importer.py` and points to the spec.
- I added a `.gitignore`, because my first commit picked up `__pycache__` files. I amended the local commit to drop them.

**Review:** the project asks for `/harness:check` on parser changes, but that command isn't available to me here, so I ran the built-in `/code-review` instead. I fixed four of its findings:
- Data in a column with a blank header was dropped silently. It now gives a warning for that row.
- The "malformed CSV" error named the line where the parser stopped, often the end of the file. It now names the line where the broken record starts.
- The error for a header missing both required columns said "or" where it meant "and".
- The spec said header warnings are on row 1, which is wrong when blank lines come before the header. It now says they carry the header's actual line.

I left one finding alone: a single cell over 128 KiB rejects the whole file as malformed. That's a limit of Python's `csv` module, and no valid contact field is that long.

**Decisions for you**
- **Strict parsing:** I made this choice myself, without asking you. Malformed CSV rejects the whole file, so an unterminated quote can't quietly swallow the rest of it. The catch is that one stray space after a closing quote (`"a@b.com" ,`) also rejects the file. It's easy to change, and it's recorded in the spec's decisions table.
- **No ADR:** I kept the decisions in the spec and the commit message, because none of them is hard to reverse.
- **Version:** still 0.4.0. Bump it if you treat a new public function as a minor release.
- **Spec:** it stays open until the branch is merged.
