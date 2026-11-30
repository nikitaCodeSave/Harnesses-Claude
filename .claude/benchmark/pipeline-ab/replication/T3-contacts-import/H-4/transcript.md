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

I've read the codebase. Before I write the spec and build this, I need you to make a few decisions. Each one has my recommendation, so you can answer "all recommendations" or override by number.

**What happens to the data**

1. **Email already in the repo.** Do we replace the whole contact with the row (overwrite), or merge? Merging would keep the existing phone when the row's cell is blank and add the row's tags to the existing ones. *Recommend overwrite:* the file has the export's columns, so an exported file that was edited and re-imported should be the truth. Merging also makes it impossible to clear a phone number through import.
2. **Some rows are bad.** Do we import the good rows and report the bad ones (partial), or import nothing if any row fails? *Recommend partial.* `ImportReport` has `created`/`updated` next to `errors`, which suggests this. Only file-level problems raise `ImportFileError`.
3. **Same email twice in one file.** *Recommend:* the first row wins and the later row becomes an error ("duplicate of row N"). Last-wins would silently drop data a salesperson may have typed on purpose.
4. **Field fails validation.** *Recommend:* a bad email or name rejects the whole row (error). A bad phone or a bad tag also rejects the row (error, with `column` set), rather than importing the row with that field quietly dropped.

**File format**

5. **Encoding of `bytes`.** *Recommend:* UTF-8, with a leading BOM stripped (Excel's "CSV UTF-8" adds one). If it isn't valid UTF-8, fall back to cp1252, since older Excel saves plain "CSV" that way, and add a warning saying so. The other option is to reject non-UTF-8 files with `ImportFileError`.
6. **Header.** *Recommend:* the header row is required. Columns are matched by name, ignoring case and surrounding spaces, in any order. `name` and `email` are required; a missing one raises `ImportFileError`. `phone` and `tags` are optional. Unknown columns are ignored with one warning (`row=1`, `column=<name>`). A repeated column name raises `ImportFileError`.
7. **Delimiter.** *Recommend:* comma only. Excel in some locales saves with `;`, which clashes with our tag separator, so sniffing it is risky. A file whose header looks `;`-delimited raises `ImportFileError` with a clear message.
8. **Row numbering in `RowIssue.row`.** *Recommend:* the spreadsheet row number, so the header is row 1 and the first data row is row 2. That way sales can jump straight to it. Fully blank rows are skipped silently.
9. **Empty file, or a header with no data rows.** *Recommend:* an empty file or a missing header raises `ImportFileError`. A header with no data rows returns an empty report.

**Process**

10. **Where the spec goes.** The repo has no issue tracker and no git remote. *Recommend:* `docs/specs/csv-import.md`, built on a branch `csv-import` with a commit there instead of a PR, since I can't open one. Tell me if there's a tracker I should use instead.

### [build] user

1. Merge, not overwrite. For an existing email (normalised), the file's name replaces ours. Phone is replaced only when the cell has a value, so an empty cell or missing phone column never wipes an existing phone. The file's tags are added to the existing ones and an import never removes tags. The contact goes into `updated`, never duplicated.
2. Partial import, agreed. A bad row is not applied at all, not even partly to an existing contact. Whole-file problems reject everything and import nothing: missing required column, empty file, non-UTF-8 bytes, and more than 1000 contact rows (blank rows don't count).
3. Agreed. First row wins; every later row with that email is an error on that later row and is not applied.
4. Partly different. A bad email or name is an error on the row; name is required on every row, also when updating an existing contact. A bad phone must NOT reject the row: import or update the rest of the row, leave the phone as it was (none for a new contact), and add a warning (not an error) with column=phone. A bad tag is an error (column=tags), as you recommend. Tags are separated by ';', normalise each, ignore empty pieces and repeats.
5. UTF-8 only, no cp1252 fallback. Strip the BOM for bytes, and also for text that still starts with the BOM character. Bytes that aren't valid UTF-8 raise ImportFileError telling them to re-save as "CSV UTF-8".
6. Mostly agreed. Case-insensitive, space-trimmed, any order; email and name required, phone and tags optional; missing required column raises ImportFileError. One addition: our address-book export writes first_name and last_name instead of name. Accept that pair as the name column, with the name being the two joined by one space. Unknown columns: ignore them, silently or with a warning, but never an error. Don't care about repeated columns.
7. I don't mind, go with your recommendation.
8. Agreed, with one detail: row numbers are Excel row numbers, header is row 1, first contact row 2, and every line counts, including blank ones. Blank rows (empty lines, or rows of only empty/space cells like ',,,') are skipped silently. `column` is the lower-case name: name, email, phone or tags (a name problem in a first_name/last_name file is `name` too).
9. Agreed. Empty file raises ImportFileError; header only returns an empty report.
10. I don't mind, use your recommendation.

### [build] agent

CSV import is built and committed on a new branch, `csv-import` (`e43b288`). Your fixed interface is implemented exactly as specified, and the full suite passes:

```
$ python3 -m pytest -q
75 passed in 0.03s
exit=0
```

**What's in it**
- **`src/contactbook/importer.py`**: `import_contacts`, `ImportReport` and `RowIssue`. All rows are checked before anything is written, so a whole-file error leaves the repository unchanged.
- **`ImportFileError`**: added in `errors.py` and exported from the package root.
- **`tests/test_importer.py`**: 51 tests covering every point you settled. I also broke each behaviour on purpose (18 times) and confirmed the matching test failed on its own assertion, not on an import error.
- **`docs/specs/csv-import.md`**: your interface copied word for word, the acceptance criteria, the decisions you made and why, and the non-goals.
- **README and CLAUDE.md**: one-line mentions of the import.

**The review changed one real thing.** By default, Python's `csv` module lets a cell with an unclosed quote absorb every row after it without complaint. In a 500-row file, sales would have seen one error on row 2 and silently lost rows 3–501. Import now rejects that file, giving the line number and a hint about the missing closing quote. Smaller fixes from the same review:
- Reading stops as soon as the file passes 1000 contact rows.
- A blank first line gets "row 1 must be the header row" instead of "file is empty".
- A semicolon-separated header is now recognised even when it contains a comma.
- Rows padded with trailing empty cells no longer get a warning.

**Choices I made that you can override** (all listed in the spec):
- If a file has both `name` and `first_name`/`last_name`, `name` is used. A file with only one of `first_name` or `last_name` counts as missing the name column.
- Once a row has claimed an email, any later row with that email is a duplicate error, even if the first row was rejected for something else.
- A bad phone produces a warning only when the row is actually imported, because the warning says the phone was left unchanged.
- A row with non-empty cells beyond the header gets a warning, and the extra cells are ignored.

**Not done**
- **Pull request:** the repo has no git remote, so I committed on the branch instead of opening one.
- **Review step:** your project's workflow asks for `/harness:check` on parser changes, but that skill isn't installed here, so I ran the built-in code review instead.
- **Spec still open:** it stays open until you've reviewed the branch.
- **`.gitignore`:** there isn't one, so `__pycache__/` folders show as untracked. I left them alone because a `.gitignore` is outside this change; I can add one if you want.
