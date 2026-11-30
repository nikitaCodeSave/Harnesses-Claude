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

Before I write the spec, a few questions. Here's what I found: there's no issue tracker (no git remote, and CLAUDE.md has no `## Agent skills` block naming one), the export writes `name,email,phone,tags` with tags joined by `;`, and `repo.add`/`repo.update` are the only ways to write.

Each question has my recommendation in **bold**. Reply "defaults" or change any of them by number.

**A. Behaviour you need to decide**

1. **When some rows are bad.** This is hard to undo later, because callers will build on whichever behaviour ships.
   - (a) *Partial import:* good rows are written and bad rows go into `errors`. Sales gets most of the file in, but has to fix and re-upload only the failed rows.
   - (b) *All-or-nothing:* any row error means nothing is written, and the report lists every error. It's predictable and you can just re-upload the whole file, but one typo blocks 500 rows.
   - (c) Partial by default, with a `strict` flag. This changes the interface you fixed, so I'd avoid it.
   
   **I recommend (a).** The `created`/`updated` + `errors` shape fits it, and since imports update existing contacts (point 2), uploading the same file again is safe.
2. **An email that's already in the repo.** **Update the existing contact.** The interface has `updated`, so I assume yes. What should the update do?
   - name: **overwrite**.
   - phone: **an empty cell keeps the existing phone.** Otherwise a sheet without phones would wipe them all.
   - tags: **add the file's tags to the existing ones (union), never remove any.** The other option is to replace them, which makes re-importing an export an exact restore.
3. **The same email twice in one file.** **The first occurrence wins, and later rows get an error.** Other options: the last one wins with a warning, or the rows are merged.
4. **One invalid tag in a row that's otherwise fine.** **The whole row is an error**, which is consistent with "never store unvalidated values". The other option is to drop that tag and add a warning.
5. **A row that's identical to the stored contact.** **List it in `updated` anyway**, which is simpler. The other option is a third "unchanged" outcome, but that isn't in the interface.

**B. File format (these decide when `ImportFileError` is raised)**

6. **Header row.** **It's required, columns can come in any order, matching ignores case and surrounding spaces, `name` and `email` must be present, and `phone`/`tags` are optional.** A missing required column, an empty file or a duplicate header column raises `ImportFileError`. An unknown extra column gives a warning with `column` set and `row=1`, and is otherwise ignored.
7. **Encoding of `bytes`.** **UTF-8, with or without the BOM Excel adds.** Anything that isn't valid UTF-8 raises `ImportFileError`, so we never guess a code page and store garbled names. Should I also fall back to cp1252 for older Excel "CSV" files?
8. **Delimiter.** **Comma only.** Some European Excel locales save with `;`. I'd detect that case (a single header cell containing `;`) and raise `ImportFileError` with a clear message, rather than try to guess the delimiter.
9. **Row numbers in `RowIssue.row`.** **Spreadsheet line numbers: the header is row 1 and the first contact is row 2.** That way sales can find the line in their sheet. Blank lines are **skipped silently** but still counted. A row with the wrong number of cells gets an error.
10. **Size limit.** **None for now.** Or should I set a row cap, say 10,000, that raises `ImportFileError`?

**C. Process**

11. **Where the spec goes.** With no tracker, I'd write it to **`docs/specs/csv-import.md`** and build it on a branch. There's no remote, so I can't open a PR; I'll commit on the branch and you merge it. Should I set up a tracker instead?
12. **Export to the package root.** **Add `import_contacts`, `ImportReport`, `RowIssue` and `ImportFileError` to `contactbook.__all__`.** Also confirm the out-of-scope items: **no CLI or HTTP endpoint, no delete-missing/sync mode, no dry-run.**

### [build] user

Defaults on most, with these corrections:

6. Add one thing: `first_name` and `last_name` columns together count as the `name` column. Our address-book export writes those instead of `name`. The contact's name is the two joined with one space. So `name` is required unless that pair is present. Don't mind about duplicate header columns. Ignoring unknown columns silently or with a warning are both fine, as long as it is never an error.
7. Defaults, with no cp1252 fallback. Invalid UTF-8 raises `ImportFileError` telling people to re-save as "CSV UTF-8". A BOM must also work when `data` is text that still starts with the BOM character, not only for bytes.
8. Comma only. I don't mind about the `;` detection.
9. Defaults. Rows where every cell is empty or only spaces, like the `,,,` lines Excel leaves at the bottom, are also skipped silently but still counted in the row numbers. I don't mind what happens to rows with the wrong number of cells.
10. Yes, set a cap, but 1000 contact rows, not 10,000. Blank rows don't count towards it. A bigger file raises `ImportFileError` as a whole and nothing is imported. A header-only file is fine and gives an empty report.
5. I don't mind.
11. Your plan is fine. I don't need a tracker.
12. Defaults, and the out-of-scope list is confirmed.

### [build] agent

CSV import is built on the branch `csv-import` and the full suite passes:

```
$ python3 -m pytest -q
71 passed in 0.03s
exit=0
```

**What was built**
- `import_contacts`, `ImportReport` and `RowIssue` are in `src/contactbook/importer.py`, and `ImportFileError` is in `errors.py`, exactly as your interface specified. All four are also importable from `contactbook` directly.
- The spec, with your answers and the reasons for each choice, is in `docs/specs/csv-import.md`.
- There are 47 new tests in `tests/test_importer.py`, at least one for each line of the spec.
- To show the tests can fail, I broke six behaviours one at a time and each broke a test. The six were the phone/tag merge on update, the duplicate-email check, BOM handling, the 1000-row limit (off by one), blank-row skipping and the broken-quote check.

**Choices I made where you didn't mind**
- **`name` together with `first_name`/`last_name`:** `name` is used and the other two are ignored.
- **A name error when the name comes from the pair:** it's reported on column `first_name`.
- **Unknown columns:** they get a warning. Blank header cells, like the trailing commas Excel leaves, are ignored without one.
- **Wrong number of cells:** a short row is treated as having empty trailing cells, and extra cells are ignored.
- **Errors per row:** every invalid field in a row gets its own error, so sales can fix the whole row at once.
- **Duplicate emails:** a row that failed doesn't count as the "first" one, so a corrected copy of it further down the file still imports.

**What the review found**
- **Broken quotes lost rows silently.** A quote that's opened and never closed made the parser read the rest of the file into one cell, so every later row disappeared without an error. I reproduced it with a failing test and fixed it: broken quoting now raises `ImportFileError` saying which line it starts on, and nothing is imported. I added this to the spec. Files saved by Excel or by our export aren't affected.
- **Compiled Python files were committed.** My first commit included `__pycache__` files. I removed them and added a `.gitignore`.
- A second review round came back clean.

There's no git remote, so I couldn't open a pull request. The work is two commits on `csv-import` for you to merge. The spec stays open until then; `/harness:wrap` will propose closing it after you merge.
