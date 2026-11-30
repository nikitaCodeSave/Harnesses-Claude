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

I've read the codebase: `export.py` (columns `name,email,phone,tags`, tags `;`-joined), `Contact.create`, the repository's `add`/`update`/`find`, and the validators. There's no issue tracker set up (no git remote, and CLAUDE.md has no `## Agent skills` block), and no `CODING_STANDARDS.md`.

The project's process is to settle the spec through questions before building. Your interface fixes the shapes but leaves the behaviour open. Here are the open decisions, each with my recommendation. Reply "all recommended" or correct only the ones you disagree with.

**Updating existing contacts**
1. **Email already in the repo:** the row replaces the stored contact entirely: name, phone and tags all come from the row, so a blank phone cell clears the phone and the row's tags replace the old ones. This makes import the exact inverse of export: export, edit in a spreadsheet, re-import. *The alternative is merging (tags unioned, blank cells keep old values), which is friendlier for partial sheets but means a phone or tag can never be removed by import.*
2. **Row identical to the stored contact:** goes in neither `created` nor `updated`, so `updated` means "actually changed". *Alternative: list it in `updated` anyway.*

**Bad rows**
3. **Partial import:** valid rows are applied and invalid rows are reported in `errors`. One bad row doesn't block the other 999. *Alternative: all-or-nothing, where any row error means nothing is written.*
4. **Invalid value in a row** (bad email, bad phone, a bad tag, empty name): the whole row is skipped, with one `RowIssue` per bad field and `column` set to that field. I'd skip the row rather than drop the bad tag and import the rest silently.
5. **Same email twice in one file:** the first occurrence is applied. Later ones become an error ("duplicate of row N") and are skipped. *Alternative: last one wins, with a warning.*

**File-level vs row-level** (`ImportFileError` vs a `RowIssue`)
6. **Header:** required, matched case-insensitively and trimmed, in any column order. `name` and `email` are required, and if either is missing it's an `ImportFileError`. `phone`/`tags` are optional. Unknown extra columns are ignored, with one warning (`row=1`, `column=<that header>`). A repeated header name raises `ImportFileError`.
7. **Encoding (bytes input):** UTF-8, with a leading BOM stripped (Excel's "CSV UTF-8" adds one). Bytes that aren't valid UTF-8 raise `ImportFileError`. I won't guess cp1252/latin-1, because a wrong guess silently corrupts names. A BOM in `str` input is stripped too.
8. **Delimiter:** comma only, like export. Semicolon-delimited files (European-locale Excel) would fail the header check with a clear message rather than be auto-detected, since `;` is also our tag separator.
9. **Empty input or whitespace-only input:** `ImportFileError`. A header with no data rows returns an empty report.
10. **Ragged rows:** a row with more cells than the header is an error. A row with fewer cells treats the missing ones as blank. Completely blank lines are skipped silently.

**Reporting**
11. **Row numbering:** spreadsheet row numbers, so the header is row 1 and the first data row is row 2. A quoted cell containing a newline still counts as one row, so the number matches what Sales sees in Excel. `column` uses the canonical field name (`email`), or `None` for issues not tied to a column.
12. **Warnings** (applied but worth flagging): ignored extra columns. I'd keep it to that. Normalisations like lowercasing an email or reformatting a phone are not warnings, because they'd be noise on every row.

**Scope and process**
13. **Non-goals:** no `ContactBook.import_...` method, no CLI/HTTP wiring, no size limit or streaming (the whole file is in memory, which is fine for spreadsheet-sized data), and no dry-run mode. `ImportFileError` will also be exported from `contactbook/__init__.py`.
14. **Where the spec goes:** with no tracker configured, I'd write it to `docs/specs/csv-import.md` and commit it with the change. Or tell me where you keep specs.
15. **Delivery:** the process says a spec'd change arrives as a pull request, but the repo has no remote. I'd work on a branch `csv-import` and leave it for you to push or merge.

The one that's hardest to reverse is **#1 (replace vs merge)**, because callers will come to rely on it. I recommend replace, so that export and import round-trip.

### [build] user

Most are fine, but I'm correcting four of them.

- **#1: merge, not replace.** For an existing email, the file's name replaces ours. The phone is replaced only when the cell has a value, so a blank cell or a missing phone column never wipes a phone we already have. The file's tags are added to the existing ones, and an import never removes tags. A bad row isn't applied at all, not even partly. Email is the identity (trimmed and lower-cased), and an existing contact always goes in `updated`, never as a second contact.
- **#4: a bad phone is not a row error.** Import or update the rest of the row, leave the phone as it was (none for a new contact), and add a warning with column `phone`. A bad email, a bad tag or an empty name stays an error that skips the row. The name is required on every row, including rows that update an existing contact. Tags are split on `;`, each one normalised, and empty pieces and repeats are ignored.
- **#6 and #11: first_name/last_name.** Our address-book export writes `first_name` and `last_name` instead of `name`. Accept that pair as the name column, with the name being the two joined by one space. A name problem in such a file still gets column `name`. Column names in the report are lower-case: `name`, `email`, `phone` or `tags`.
- **#13: there is a size limit.** At most 1000 contact rows per file, not counting blank rows. A bigger file is rejected as a whole with `ImportFileError` and nothing is imported, because I'd rather people split it than load half a file.

Two things for #10 and #11. Rows where every cell is empty or only spaces (the `,,,` lines Excel leaves) are skipped silently, like empty lines. Every line of the file counts towards the row number, blank lines included, with the header as row 1.

For #7, the invalid-UTF-8 message should tell people to re-save as "CSV UTF-8".

I'm fine with #2, #3, #5, #8, #9 and #12 (ignored extra columns as warnings, nothing else), and with #14 and #15. #5 matches what I want: the first row wins and later rows with that email are errors.

### [build] agent

Noted all four corrections. A few points still conflict or are open before I can write the spec:

**A. Contradiction between #1 and #2.** You wrote "an existing contact always goes in `updated`", but #2 (which you accepted) puts an unchanged existing contact in neither list. Which one? **I recommend "always `updated`".** Under merge, "unchanged" is common and subtle: re-importing a sheet adds no new tags and leaves blank phones alone. Sales would likely read an email missing from both lists as "lost".

**B. Which value goes in `column` for an ignored extra column?** You now say `column` is one of `name`/`email`/`phone`/`tags`, so an ignored column like `Company` can't go there. **I recommend `column=None`, `row=1`, and a message that names the header** ("ignored unknown column 'Company'").

**C. Does a duplicate count when the first row was rejected?** Example: row 2 has `ann@x.com` with a bad tag and is skipped, and row 7 has `ann@x.com` and is valid. Is row 7 a duplicate? **I recommend that row 7 is applied**, because a duplicate means "an earlier row with this email was applied". Otherwise one typo blocks every later fix in the same file. The alternative is that the first row with that email blocks the rest, applied or not.

**D. What if a header has both `name` and `first_name`/`last_name`?** **I recommend `ImportFileError` ("ambiguous name columns")** over silently preferring one. Also: `first_name` without `last_name`, or the reverse, counts as no name column, which is an `ImportFileError`. And either half may be blank on a row: `,Lee,` gives "Lee", and only both blank is an empty-name error.

Also, two things I'll do unless you object:
- If a skipped row also has a bad phone, its phone warning is still reported alongside the errors.
- The 1000-row limit counts every non-blank data row, including rows that end up as errors. Exactly 1000 is allowed.

### [build] user

I'm fine with all four recommendations:

- **A:** go with "always `updated`". My earlier #1 wording and my acceptance of #2 did conflict, and I don't mind which one you pick.
- **B, C, D:** I don't mind, so go with your recommendations.

Both of your extra points are fine too. The 1000-row limit counts every non-blank data row, and exactly 1000 is allowed.

### [build] agent

CSV import is built on branch `csv-import` in two commits. It hasn't been merged or pushed, because the repo has no remote; that's yours to do.

**Check:** `python3 -m pytest -q` → `80 passed in 0.03s`, exit 0. That's the 24 existing tests plus 56 new ones in `tests/test_importer.py`.

**What's in it**
- `src/contactbook/importer.py`: `import_contacts`, `ImportReport` and `RowIssue`, exactly as you specified them.
- `ImportFileError` in `errors.py`, also exported from `contactbook`.
- The spec is in `docs/specs/csv-import.md`, with every decision from our interview, and `importer.py` is now listed in the README.

**Tests can fail:** I broke 13 behaviours one at a time to check the tests catch them: tag merging, keeping the phone, duplicates, the row limit, BOM stripping, bad phone as a warning, and others. The first-name/last-name join wasn't caught at first. I tightened that test, and now it fails on its own assertion.

**Three things I decided that we hadn't discussed.** Each is in the spec and has a test:
1. **Broken quoting rejects the whole file.** Python's `csv` module accepts an unterminated quote by default. Everything after it then lands in one cell, so later rows would vanish without being reported. The importer now raises `ImportFileError` naming the row. Text after a closing quote is rejected the same way.
2. **Columns with a blank header are ignored.** They don't count as a repeated header, and they only get a warning if some row has data in them. Excel's trailing empty columns therefore stay quiet.
3. **Spreadsheet rows, not text lines.** The first review caught a bug in my row numbers: a cell containing line breaks pushed all later row numbers up, and my test had locked that in. Rows are now numbered as Excel shows them, and blank lines still count. The second review found nothing to fix.

**One behaviour to know about:** a row with more cells than the header is rejected before its phone is checked, so it never gets a phone warning. The reviewer raised this as unclear in the spec; with extra cells it's not clear which one is the phone.

**Loose ends**
- The repo has no `.gitignore`, so `__pycache__/` shows as untracked. It got into one commit by accident and I amended it out. Want me to add one as a separate small commit on `main`?
- The spec stays open until you merge; `/harness:wrap` would then propose closing it.
