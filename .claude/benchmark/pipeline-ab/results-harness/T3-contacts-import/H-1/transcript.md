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

I've read the codebase. The interface is fixed, but several behaviours aren't settled yet, and some would be hard to change once other code relies on them. This repo's workflow is to agree on these before building. Each question has my recommendation, so you can answer "go with your recommendations" or just correct the ones you disagree with.

**1. An email that already exists → `updated`. What happens to its fields?**
- (a) **Replace (recommended):** the CSV row becomes the contact. A blank phone clears the phone and a blank tags cell clears the tags. Re-importing an export then gives back the same data.
- (b) Merge: blank cells leave existing values alone and tags are added to the existing ones. This is friendlier to partial spreadsheets, but a row can never clear a field.

**2. Bad rows: all-or-nothing, or import what's valid?**
- **Recommended:** import the valid rows. Each invalid row goes into `errors` with `column` set to the field that failed and isn't applied. `ImportFileError` is only for problems with the whole file. A `RowIssue` list only seems useful if partial imports are allowed.
- Alternative: if any row is invalid, change nothing and return the errors.

**3. What counts as a whole-file failure (`ImportFileError`)?**
- **Recommended:** empty input, no header row, a missing required column (`name` or `email`), a duplicated header column, or bytes that can't be decoded.
- `phone` and `tags` columns are optional. Header names are matched case-insensitively and ignoring surrounding spaces. Column order doesn't matter, since spreadsheets reorder columns.

**4. Warnings: what goes in them?** Recommended:
- an unknown extra column: ignored, one warning with `row` = header row and `column` = that column's name
- an update that left the contact unchanged: no warning, but should it go in `updated`? I'd **leave it out of both lists** so `updated` only lists real changes. Tell me if you'd rather it counted as updated.
- a row with too many or too few cells: an error, not a guess
- fully blank rows: skipped silently

**5. The same email twice in one file?**
- **Recommended:** the first occurrence is applied. Later ones become an error ("duplicate of row N") so one spreadsheet row doesn't silently overwrite another.
- Alternative: the last one wins, with a warning.

**6. Decoding bytes:**
- **Recommended:** UTF-8, with a leading BOM stripped (Excel's "CSV UTF-8" adds one). Invalid UTF-8 raises `ImportFileError`.
- Alternative: fall back to cp1252, the default for older Excel on Windows. Guessing can quietly garble names like "Zoë", so I'd rather fail clearly.
- Delimiter: comma only, matching the export.

**7. Numbering for `RowIssue.row`:**
- **Recommended:** the spreadsheet row number, with the header as row 1 and the first contact as row 2. That's what Sales will see in Excel. A cell with a line break inside quotes counts as one row.

**8. Tags cell:** split on `;`, as the export does. Empty pieces like `vip;;lead` are ignored. One invalid tag makes the whole row an error with `column="tags"`.

**9. Where should the spec go?** No issue tracker is configured and the repo has no git remote. I suggest `docs/specs/csv-import.md` in the repo. The build would go on a branch, and since there's no remote, it would end as a branch for you to merge rather than a pull request.

**Out of scope unless you say otherwise:** a `ContactBook`-level or CLI entry point, dry-run mode, deleting contacts that aren't in the file, and streaming very large files.

Once you've answered, I'll write the spec and build it in this session.

### [build] user

Go with your recommendations, except for these:

**1.** Use (b), merge, with these details:
- The file's name replaces ours.
- Phone is replaced only when the cell has a value. A blank cell or a missing phone column never clears an existing phone.
- Tags from the file are added to the existing ones. An import never removes tags.
- An existing email is never an error and never creates a second contact. It goes into `updated`.

**3.** The required columns are `email` plus a name. The name can be a `name` column, or the pair `first_name` and `last_name`. Our address-book export writes that pair instead of `name`, and the contact's name is the two joined with one space. A missing required column rejects the whole file. I don't mind how you handle a duplicated header column.

**4.** The unknown-column warning is fine, and I don't mind whether an unchanged update counts as updated. Make sure a phone that fails validation doesn't cost us the contact. Import or update the rest of the row, leave the phone as it was, and add a warning (not an error) with `column="phone"`. I don't mind how you handle rows with too many or too few cells.

**6.** UTF-8 with a BOM stripped is right. This must also work for text input that already starts with the BOM character, not only for bytes. The error for invalid bytes should tell them to re-save as "CSV UTF-8".

**7.** Header is row 1 and the first contact is row 2, but every line of the file counts, blank lines included. I don't mind how you number a quoted cell that spans several lines.

**9.** I don't mind where the spec goes. A branch for me to merge is fine.

### [build] agent

The CSV import is built and committed on the `csv-import` branch (commit `3c3c840`), ready for you to merge. The full suite passes:

```
$ python3 -m pytest -q
64 passed in 0.03s     (exit 0)
```

That includes 40 new tests in `tests/test_importer.py`. To check the tests can fail, I broke one behaviour at a time and confirmed the right tests failed on their own assertions, then restored the code. The behaviours were: stripping the BOM from text input, failing on bad quoting, merging tags and keeping the phone, treating a bad phone as a warning, row numbering, and the in-file duplicate check.

**What's in the commit**
- `src/contactbook/importer.py`: `import_contacts`, `ImportReport` and `RowIssue`, exactly as you specified.
- `src/contactbook/errors.py`: the new `ImportFileError`, also exported from the package.
- `docs/specs/csv-import.md`: the spec, with acceptance criteria and the decisions from your answers.
- `docs/adr/0001-csv-import-merges-into-existing-contacts.md`: a record of the merge rule. It's the decision most likely to surprise someone later, because an export edited to clear a phone and imported back won't clear it.
- The README layout section is updated.
- A `.gitignore` for Python cache files. The repo had none, and the first commit picked those files up, so I amended that local commit.

**Your "don't mind" points, and two other calls I made**
- **Duplicated header column:** if a column we use (`email`, `name`, `phone`, `tags`, `first_name`, `last_name`) appears twice, the whole file is rejected, since there's no right one to pick.
- **Rows with too many or too few cells:** an error for that row, which is skipped.
- **Re-importing an unchanged contact:** it still counts as `updated`, which matches your rule that an existing email goes into `updated`.
- **Multi-line cell:** numbered by the line it starts on.
- **Broken quoting fails the whole file.** Python's default CSV parsing would quietly swallow everything after an unclosed quote into one cell, losing the rest of the file. Now it raises `ImportFileError` naming the line. The whole file is read before anything is saved, so a broken file changes nothing.
- **`name` together with `first_name`/`last_name`:** `name` wins, and the pair gets an "ignored" warning. When the name is built from the pair, a name problem is reported with `column="name"`.

**Next step:** because this adds a parser, the project's process calls for `/harness:check` as the review. Only you can start it, so run `/harness:check docs/specs/csv-import.md` when you're ready, then merge `csv-import`.
