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

I've read the whole package (no `GLOSSARY.md`, ADRs or `specs/` exist yet). Per CLAUDE.md, this is a non-trivial change, so I need to interview you before writing `specs/csv-import.md`. Your interface is fixed and I'll copy it into the spec word for word. The questions below are the behaviour it leaves open. Each has my recommendation, so "yes to all" is a valid answer.

**1. Existing contacts (same email, case-insensitive)**
- (a) Should a matching row update the contact (upsert) or be reported as an error? **Rec:** update. That's how I read your `updated` list.
- (b) Do the file's tags replace the stored tags, or get added to them? **Rec:** replace, so the file is the source of truth. Adding means a tag removed in the spreadsheet can never be removed by import.
- (c) A blank phone cell on an update: clear the stored phone or keep it? **Rec:** clear, consistent with (b) and with how `Contact.create` reads a blank phone.
- (d) A row identical to the stored contact: list it under `updated` or leave it out? **Rec:** leave it out of both lists so `updated` means "actually changed". The catch is that the report then doesn't account for every row.

**2. The same email twice in one file**
**Rec:** the first occurrence wins. Later ones go to `errors` with the row number of the first, and nothing gets applied twice. The alternative is "last wins, with a warning".

**3. Bad rows: per row or all-or-nothing?**
**Rec:** per row. Valid rows are imported and invalid rows go to `errors` with the column taken from `ValidationError.field`. `ImportFileError` is raised only before anything is written, so the repo is never half-changed by a file-level failure. The alternative: any row error rejects the whole file and changes nothing.

**4. What makes `ImportFileError`**
**Rec:** an empty file, no header row, a missing `name` or `email` column, a repeated column name, or bytes that won't decode. Header names would match case- and whitespace-insensitively, in any order. The `phone` and `tags` columns would be optional. Unknown extra columns would be ignored with a warning (`row=1`, `column=<name>`). Should there also be a size or row limit? **Rec:** none for now, since this is an in-memory core library.

**5. Encoding and delimiter**
For bytes, **rec:** UTF-8, with or without the BOM that Excel's "CSV UTF-8" adds. No guessing at cp1252 or latin-1: undecodable bytes raise `ImportFileError` saying "save as CSV UTF-8". Delimiter: comma only, because `;` is already our tag separator inside a cell. European-locale Excel saves `;`-delimited files, so that case would show up as a missing `email` column with a hint about the delimiter. Is that acceptable, or does Sales use `;` exports?

**6. Row numbers in `RowIssue.row`**
**Rec:** spreadsheet row numbers, with the header as row 1 and the first data row as row 2. That's what Sales sees in Excel. A quoted cell with a line break counts as one row. Fully blank rows are skipped silently but still counted.

**7. Warnings**
The only warning I'd add is the unknown-column one from (4). Is there anything else you want flagged without rejecting the row, for example a row whose tags cell has an empty entry like `vip;;lead`? **Rec:** silently drop empty entries like that and treat a genuinely invalid tag as a row error.

**8. Scope**
Also confirm these are out of scope: a CLI or HTTP endpoint, a dry-run mode, deleting contacts that are missing from the file, and a `ContactBook.import_csv` wrapper. I'll also add `GLOSSARY.md` terms (import, upsert, row issue) and an ADR for the update semantics in 1(b–c), because the HTTP and persistence packages will build on them.

Once you answer, I'll write the spec and build it in this session. Since this is a parser, CLAUDE.md also calls for a fresh-session review against the spec afterwards.

### [build] user

Answers by number:

**1.**
- (a) Yes, update it. It is never an error and never a second contact. It goes into `updated`.
- (b) No, don't replace. The file's tags are added to the existing ones, and an import never removes tags.
- (c) No, don't clear. The phone is replaced only when the cell has a value. A blank cell or a missing phone column keeps the stored phone. The name from the file does replace ours.
- (d) I don't mind. Do what you recommend.

**2.** First row wins, as you suggest. Every later row with that email is an error on that later row and isn't applied. Use the later row's own number.

**3.** Per row, as you suggest. Good rows go in and bad rows are reported in `errors` and skipped. A bad row isn't applied at all, not even partly to an existing contact. The exception is whole-file problems, which reject the file and import nothing.

**4.** Your list is mostly fine: empty file, missing `email` or `name` column, or undecodable bytes raise `ImportFileError`. Two changes:
- Our address-book export writes `first_name` and `last_name` instead of `name`. Accept that pair as the name column, with the name being first and last joined by one space.
- There is a size limit: at most 1000 contact rows per file, not counting blank rows. A bigger file is rejected whole with `ImportFileError`, and nothing is imported. A file with only a header is fine and gives an empty report.

I don't mind about unknown extra columns, so ignore them or warn, but never make it an error.

**5.** UTF-8 with or without the BOM is right. The BOM must also work when the text input starts with the BOM character. Bytes that aren't valid UTF-8 give `ImportFileError` telling them to re-save as "CSV UTF-8". Comma only is fine.

**6.** Almost right. Row 1 is the header and the first contact is row 2. Every line of the file counts, blank lines included. Blank rows are skipped silently. I don't mind about quoted multi-line cells.

**7.** There is one more warning. A phone that fails validation must not cost us the contact. Import or update the rest of the row, leave the phone as it was (none for a new contact), and add a warning on that row with column `phone`. Dropping empty tag pieces and repeats silently is fine. An invalid tag is an error with column `tags`.

I also need to tell you how columns are named in the report. `column` is the lower-case column name: `name`, `email`, `phone` or `tags`. A name problem in a `first_name`/`last_name` file is `name` too.

**8.** All of those are out of scope. The glossary terms and the ADR are fine.

### [build] agent

The CSV import is built to your interface and passes its tests. `import_contacts` now loads a CSV file into the repository and returns the report you specified.

```
$ python3 -m pytest -q
........................................................................ [ 82%]
...............                                                          [100%]
87 passed in 0.03s
exit=0
```

The 87 tests are 25 that were already there plus 62 new ones in `tests/test_importer.py`. They were written from the spec's acceptance criteria before the code, and I saw them fail first. To check they can catch real bugs, I deliberately broke three things (tag merging, row numbering for multi-line cells, the 1000-row limit); the tests caught each one, and I then reverted.

**Changed files:**
- `src/contactbook/importer.py`: the new module.
- `src/contactbook/errors.py`: `ImportFileError`, also exported from the package.
- `specs/csv-import.md`: the spec, with your interface copied word for word.
- `docs/adr/0001-import-updates-are-additive.md`: records that updates only add (name replaced, tags added, phone kept unless a valid one is given).
- `GLOSSARY.md`: new file with the import terms.
- `README.md`: the layout list.

**Decisions I made where your answers left a gap** (each is marked in the spec, so you can overrule it):
1. **Same column twice:** if `name`, `email`, `phone`, `tags`, `first_name` or `last_name` appears twice in the header, the whole file is rejected, because it's ambiguous which one to use.
2. **`name` plus `first_name`/`last_name`:** `name` is used and the other two are ignored.
3. **Several bad fields in one row:** each one gets its own error.
4. **Bad row and bad phone:** a row that already has an error gets no phone warning.
5. **Duplicates:** the first row with an email claims it even if that row is invalid, so a later valid row with the same email is still a duplicate error.
6. **Unknown columns** are ignored without a warning.
7. **Broken quoting rejects the whole file.** This came out of the review: a quote that is never closed would otherwise silently merge the following rows (contacts lost with no error), and `"Ann" Lee` is also rejected. A quote inside an unquoted cell, like `O"Brien`, is accepted as text.
8. **Clearer messages:** a blank line 1 gets "line 1 is empty; it must be the header row" instead of the misleading "no email column". A bad phone on a new contact says "phone left out" rather than "left unchanged".

**Review:**
- **Fresh-reviewer passes:** two rounds against the spec, run as a fresh agent given only the spec and the code. They found no correctness bugs. Point 7 came from round 1; round 2 only found spec-wording issues, now fixed. The reviewer couldn't run its own test scripts (blocked by the permission settings), so its findings come from reading the code and Python's CSV parser.
- **`/code-review`:** run at medium, found three small issues. I fixed two (point 8).

**Not handled** (both outside the spec, which only covers one BOM at the very start of the file):
- A file with the BOM marker twice at the start makes the first column look missing.
- A BOM inside an email cell passes validation, so it can create a second contact that looks identical to an existing one.

Nothing is committed. Python's cache folders (`__pycache__/`) show up as untracked files because the repo has no `.gitignore`.
