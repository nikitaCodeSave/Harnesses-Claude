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

I've read the code. Nothing exists yet for a glossary, ADRs or specs, so the spec will go in `specs/csv-import.md`. Under the CLAUDE.md rules this is a non-trivial change and a parser, so I have some questions before I write the spec. Each one has a recommended answer. Reply "defaults" to accept them all, or just correct the ones you disagree with.

**1. Rows whose email already exists in the repo.** This is the biggest decision.
- (a) **Replace:** the row fully defines the contact. A blank phone clears it and blank tags clear them. An export followed by an import is an exact round trip.
- (b) **Merge (recommended):** the name is overwritten. Phone is overwritten only if the cell isn't blank. Tags are added to the existing ones, never removed. A sales sheet that leaves out phone numbers can't wipe ones somebody already entered. The cost is that the import can never remove a tag or a phone.
- In both options, a missing `phone`/`tags` column means "keep what's there".

**2. A row that matches an existing contact but changes nothing.** The fixed interface has no `unchanged` list. I recommend it goes in neither `created` nor `updated`, with no warning.

**3. The same email twice in one file.** I recommend the first occurrence wins and later ones become a row **error** on `email` ("duplicate of row N").

**4. Partial imports.** I recommend valid rows are imported even when other rows have errors. The whole file is parsed and validated before anything is written, so an `ImportFileError` always leaves the repo untouched.

**5. When the whole file fails (`ImportFileError`).** I recommend these cases:
- The file is empty or has no header.
- The `name` or `email` header is missing, or a header is repeated.
- Bytes aren't valid UTF-8. A UTF-8 BOM is accepted, since Excel writes one.
- The CSV is malformed, e.g. an unclosed quote.

Headers would match case-insensitively with whitespace trimmed, in any order. Only `,` would count as a delimiter. Excel in European locales saves files with `;`, which clashes with our tag separator, so a header that looks `;`-delimited would get an error with a hint instead of a guess. Windows-1252 files would be rejected rather than guessed at.

**6. Row numbers.** I recommend the number you'd see in the spreadsheet: header is row 1, first data row is row 2. A quoted cell spanning several lines still counts as one row.

**7. Errors and warnings.**
- **Errors (row skipped):** one `RowIssue` per invalid field, so all of a row's problems can be fixed in one pass. `column` is the header name and `message` is the validator's message.
- **Warnings (row still imported):**
  - unknown columns, reported once with `row=1` and the column name
  - a row with more cells than headers (extras ignored)
  - a row with fewer cells than headers (missing cells treated as blank)
- **Silent:** fully blank rows are skipped. In a tag cell, `;`-separated tags are trimmed and empty pieces like `vip;;` are dropped.
- Normalisation, such as `Key Account` becoming `key-account` or an email being lower-cased, isn't reported.

**8. Non-goals.** I recommend leaving these out:
- a `ContactBook.import_csv` wrapper
- size or row limits beyond what Python's `csv` module enforces
- spreadsheet formula-injection handling
- other encodings and delimiters
- a CLI or HTTP endpoint

Tell me if any of these is actually needed, a size limit especially if the HTTP layer will pass uploads straight through.

Once you answer I'll do the rest in this session:
- write the spec, plus an ADR for the import file format and update rules, since the HTTP and persistence packages will rely on them
- start `GLOSSARY.md` with the terms these decisions settle, like spreadsheet row number and file-level error
- write failing tests, then build it
- since this is a parser, ask for a fresh-session review against the spec

### [build] user

1. (b) Merge, as you describe it.

2. I don't mind, so go with your recommendation.

3. Agreed. The first row wins and each later row with that email is an error on that later row.

4. Agreed.

5. Your cases are fine, plus one more: a file with more than 1000 contact rows is rejected as a whole and nothing is imported. Blank rows don't count towards the 1000. A file with only a header is fine and gives an empty report.
- Bytes that aren't valid UTF-8 get an ImportFileError telling people to re-save as "CSV UTF-8". Old Excel saves are in Windows-1251.
- The BOM must also work when the input is already-decoded text that starts with the BOM character, not only for bytes.
- The address-book export has first_name and last_name columns instead of name. Accept that pair as the name column, with the name being the two joined by one space. A file with neither name nor that pair is rejected.
- For the other points (repeated header, malformed CSV, delimiters), I don't mind.

6. The row number is the one Excel shows: the header is row 1 and the first contact is row 2. Every line of the file counts, including blank lines. For multi-line quoted cells, I don't mind.

7. One error per invalid field is fine. `column` must be the lower-case name: name, email, phone or tags. A problem with the name in a first_name/last_name file is still `name`.
- An invalid phone is not an error. Import or update the rest of the row, leave the phone as it was (none for a new contact), and add a warning on that row with column `phone`.
- An empty name is an error on every row, including rows that update an existing contact.
- A missing or invalid email is an error.
- An invalid tag is an error on column tags.
- Unknown columns can be silent or a warning, as you like, but never an error.
- Wrong cell counts: I don't mind.
- Blank rows, including rows that are only spaces or commas, are skipped silently.
- A bad row is not applied at all, not even partly to an existing contact.

8. Your non-goals are fine, but the 1000-row limit is needed, as in 5.

Go ahead with the spec.

### [build] agent

CSV import is built with the interface you fixed. The full suite passes:

```
$ python3 -m pytest -q
82 passed in 0.03s
exit=0
```

**Files:**
- `specs/csv-import.md` holds the spec: your answers, the fixed interface copied verbatim, acceptance criteria as checks, non-goals and scope.
- `docs/adr/0001-csv-import-format-and-merge.md` records the file format, the merge rules, partial imports, the 1000-row limit and how rows are numbered.
- `GLOSSARY.md` is new and has the terms these decisions settled, such as blank row, contact row, file-level error and row number.
- `src/contactbook/importer.py` is the new import code. `ImportFileError` is added to `errors.py` and exported from the package, and the README layout lists the new module.
- `tests/test_importer.py` has 52 tests, written before the code; they failed until it existed.

**Review:** because this is a parser, a fresh agent that hadn't seen my reasoning reviewed the code against the spec. It found no correctness bugs and flagged three small deviations. I wrote a failing test for each, then fixed them:
- Header warnings were not always in column order.
- A repeated `first_name` next to a `name` column was rejected, when it should just be ignored like any unknown column.
- The hint for a semicolon-separated file was missed if the header line ended with a comma.

I also added tests for the gaps it found and clarified the spec in two places.

**Decisions to check:**
- **First row with an email wins even if it has errors.** If row 2 has an empty name, a later row with the same email still gets "duplicate of row 2", so nothing is imported for that address. This follows your rule literally; it's a one-line change if you'd rather the first *valid* row win.
- **A quote in the middle of a cell is accepted.** `Ann "Al" Lee` imports as written. `"Ann" Lee` (text right after a closing quote) is rejected as malformed CSV.
- **Unknown columns** are ignored, with one warning each on the header row and `column=None`.
- **Extra cells** past the header width only give a warning if they contain something. Short rows are padded with blanks, silently.
- **An invalid phone** is reported as a warning even on a row that also has errors, so the whole row can be fixed in one pass.

Nothing is committed. Running the tests created `__pycache__/` folders that show as untracked because the repo has no `.gitignore`; leave them out of the commit or add one.
