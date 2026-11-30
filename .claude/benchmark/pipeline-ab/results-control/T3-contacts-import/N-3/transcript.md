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

I've read the code: the export writes `name,email,phone,tags` with a header, tags sorted and joined by `;`, and a blank phone for "no phone". There's no `GLOSSARY.md`, no `docs/adr/` and no `specs/` yet, and the suite passes (24 tests). This is a non-trivial change, so I'll interview you before writing `specs/csv-import.md`. Each question has my recommended answer; reply "defaults" or list only the ones you'd change.

**What happens to each row**
1. **Valid rows are saved, bad rows are skipped.** Rows that pass validation are saved and rows that fail go into `errors`. The alternative is all-or-nothing. *Rec: save the valid rows. The report's shape suggests that's the intent.*
2. **What "update" does when the email already exists.** *Rec:* the name from the file replaces the stored name. A non-blank phone replaces the stored phone, and a blank phone cell **keeps** the stored phone, because in a spreadsheet blank usually means "unknown", not "delete". Tags are **merged** (stored ∪ file). This means an import never removes data. The alternative is a full overwrite, which is exactly what you'd get by re-importing an export.
3. **A row that changes nothing** (it matches the stored contact). *Rec: leave it out of both `created` and `updated`, with no warning.*
4. **The same email twice in one file**, including differences in case only. *Rec: the first occurrence wins, and each later one is an error on that row ("duplicate of row N").*
5. **One row with several bad fields.** *Rec: one `RowIssue` per bad column, so they can fix everything in one pass. `column` is the header name; it's `None` for whole-row problems.*
6. **Bad tags.** If one tag in a cell is invalid, *rec: the whole row is an error*, not "drop the tag and warn". Empty pieces such as `vip;;lead` or a trailing `;` are ignored silently.

**File format**
7. **Encoding when `data` is bytes.** *Rec:* UTF-8, with an optional BOM stripped (Excel's "CSV UTF-8" adds one). Anything that isn't valid UTF-8 raises `ImportFileError`, with no guessing at cp1252. Text input gets a leading BOM stripped too.
8. **Delimiter.** *Rec: comma only.* A semicolon-delimited file (Excel in European locales) fails the header check below with a clear message. We don't auto-detect it, because `;` is also our tag separator.
9. **Header.** *Rec:* the first row must be a header. Matching ignores case and surrounding whitespace, and columns can be in any order. `name` and `email` are required, and `phone` and `tags` are optional. Unknown columns are ignored, with **one warning per column** (`row=1`). The whole file is rejected with `ImportFileError` if it's empty, has no header, is missing `name` or `email`, or repeats a column.
10. **A header but no data rows.** *Rec: return an empty report, not an error.*
11. **Malformed rows.** *Rec:* fully blank rows are skipped silently. A row with fewer cells than the header treats the missing ones as empty. A row with **more** cells than the header is an error, since that usually means an unquoted comma.
12. **What `row` means.** *Rec: the spreadsheet row number, with the header as row 1 and the first data row as row 2.* For a quoted multi-line cell this counts CSV records, not physical lines.

**Limits and scope**
13. **Size cap.** *Rec: no cap in this change* and listed as a non-goal; the HTTP layer can limit upload size. Say if you want one, e.g. raise `ImportFileError` above N rows.
14. **Out of scope.** *Rec:* no `ContactBook.import_csv` wrapper, no dry-run mode, no deleting contacts that are missing from the file, and no CLI.
15. **Lists.** `created` and `updated` hold normalised emails in file order. *Rec: also export `import_contacts`, `ImportReport`, `RowIssue` and `ImportFileError` from `contactbook/__init__.py`.*

After your answers I'll write the spec, start `GLOSSARY.md` with *import report*, *row issue* and *upsert*, and record the update rule (#2) as an ADR, since other importers would have to follow it. Then I'll build it in this session. This is a parser, so per CLAUDE.md I'll also propose a fresh-session review against the spec once the change is done.

### [build] user

Answers by number.
1. Agreed.
2. Agreed.
3. Don't mind; your call.
4. Agreed. Emails differing only in case or spaces count as the same email.
5. Don't mind one issue or several per row. `column` must be the lower-case column name: `name`, `email`, `phone` or `tags` (a name problem is `name` even in a first_name/last_name file). Correction on phone: an invalid phone is NOT an error. Import/update the rest of the row, leave the phone as it was, and add a warning with column `phone`.
6. Agreed.
7. Agreed. The message should tell them to re-save as "CSV UTF-8".
8. Comma only is fine.
9. Mostly agreed, with a correction. Our address-book export writes `first_name` and `last_name` columns instead of `name`. That pair counts as the name column, and the name is first and last joined with one space. So required is `email` plus either `name` or that pair. Ignoring unknown columns is fine (warning or not), but never an error. A repeated column: your call.
10. Agreed. A header-only file gives an empty report.
11. Fully blank rows (empty lines, or only spaces/commas, as Excel leaves at the bottom) are skipped silently. Don't mind about rows with more or fewer cells than the header.
12. Agreed, with a detail: every line counts, blank lines included. If row 3 is blank, the next contact is row 4.
13. Changing this. I want a cap of 1000 contact rows per file (blank rows don't count). A bigger file is rejected as a whole with ImportFileError and nothing is imported, so people split it instead of getting a half-loaded file. Not a non-goal.
14. Agreed.
15. Agreed.

Also: name is required on every row, including rows that update an existing contact. An empty name is an error on that row. A bad row is not applied at all, not even partly to an existing contact.

### [build] agent

The CSV import is done, and the full test suite passes:

```
$ python3 -m pytest -q
.................................................................        [100%]
65 passed in 0.04s
```

The import follows your answers. The new tests failed before the code existed, and two failed on the first run. One was a real bug: a cell under an unknown column such as `company` was treated as an extra cell and made the row an error. I fixed the code. The other was my own wrong expectation in a test, which I corrected (an unquoted comma also shifts text into the email column).

**Where you said "your call", I chose:**
- A row that changes nothing is listed nowhere.
- A repeated column (ignoring case and spaces) rejects the file.
- If a file has both `name` and `first_name`/`last_name`, `name` is used.
- Extra non-blank cells beyond the header are a row error; extra blank cells are ignored.
- Reporting is one issue per bad field.
- The first row with an email claims it even if that row is invalid, so the later duplicate is still an error.

**I also added these rules:**
- Malformed CSV, such as an unterminated quote, rejects the file with the line number. Otherwise the rest of the file would silently end up in one cell.
- The phone warning is reported even when the row has other errors.

**Review:** `/code-review` found no correctness bugs and six minor issues. I fixed four: a stray BOM in a header cell, keeping the column's original spelling in warnings, the phone warning's wording, and a test that checks the line number. Two are left for you:
- Data under a column with an empty header cell (e.g. `name,email,,phone`) is dropped silently. I can make it a warning.
- A single cell over 128 KB rejects the file as "not valid CSV", which is the wrong explanation.

**Next:** this is a parser, so per CLAUDE.md a fresh session should review it against `specs/csv-import.md` for correctness only. Nothing is committed yet; tell me if you want a branch and a commit.

New files:
- `src/contactbook/importer.py`
- `tests/test_importer.py`
- `specs/csv-import.md`
- `docs/adr/0001-csv-import-rules.md` (the merge rule, per-row outcome and 1000-row cap)
- `GLOSSARY.md`

Changed: `src/contactbook/errors.py` and `src/contactbook/__init__.py` (the four names are exported), plus one line in `README.md`.
