# Spreadsheets

BrewDoc prints every filled cell of a workbook as one Markdown table per sheet, with real row numbers and column letters.

It reads `.xlsx`, `.xlsm`, `.xlsb`, `.xls` and `.ods`.

## What you get

The output for [calamine-inventory-table.xlsx](../../tests/fixtures/xlsx/calamine-inventory-table.xlsx), written with `--body-only`:

```markdown
# Sheet1

Source range: A1:C5

| Row | A | B | C |
| --- | --- | --- | --- |
| 1 | Item | Type | Quantity |
| 2 | 1 | Apple | 50 |
| 3 | 2 | Banana | 200 |
| 4 | 3 | Orange | 60 |
| 5 | 4 | Pear | 100 |
```

| In the workbook | In the Markdown |
|---|---|
| Whole number | `50`, never `50.0` or `5E+1` |
| Date, date with time | `2024-03-15`, `2024-03-15T13:45:00` |
| Duration of 36 hours | `36:00:00` |
| Percent, currency, unit | `12.34%`, `$1234.5`, `30 days`, without rounding |
| Leading zeros by format | `00501` |
| Error, missing result | `#DIV/0!`, `[missing cached result]` |
| Merged cells | The value once, and a line `Merged: A1:D1, A2:A3.` above the table |
| Hidden sheets, rows, columns | Printed, and named: `Hidden sheet.`, `Hidden rows: 3.` |
| Sheet without cells | `Empty sheet.` or `Chart sheet, no cells.` |
| Empty cells with a format | One line below the table: `Explicit blanks: H3:AJ3.` |
| More than 3 empty rows or columns in a row | Left out, with a note |
| Many ranges in one line | The first 20, then `and 5 more ranges` |
| Very sparse sheet | A list with the columns `Row`, `Column` and `Value` |

Choose sheets with `--sheet NAME`. Repeat it for several, in the order you want. Names are exact, upper and lower case count. The [source summary](../receipt.md#layout-of-the-markdown-file) at the end names the sheets that you left out.

## Formulas and macros

The Markdown shows the last calculated value of a formula. The formula itself is a separate file:

```sh
brewdoc book.xlsx --out book.md --artifact formula/sheet/000001=formulas.json
brewdoc book.xlsm --out book.md --artifact vba/project/000001=vbaProject.bin
```

The first works for `.xlsx` and `.xlsm`, the second for `.xlsm` and `.xlsb`. The [receipt](../receipt.md#artifacts) lists the keys that a file has. For `.xls` and `.ods`, and for readable macro code, use the [inspection report](../receipt.md#inspection-report). BrewDoc never calculates a formula and never runs a macro.

## What is lost

- Formulas, unless you ask for them as above.
- Colors, fonts, borders, comments, link addresses and data validation.
- Charts and pictures.
- Workbooks stored as objects inside an `.xls` file. The report lists them.

## Limits

- 2,000,000 filled cells over all chosen sheets. Above that the workbook is refused by name, never cut. Choose fewer sheets with `--sheet`.
- XLSX reaches the [package limits](../limits.md#office-and-opendocument-files) earlier, at about 1,000,000 cells in one sheet, and ODS at about 370,000. In an `.ods` file the sheets that you leave out count too.
- A workbook with a password is refused.
- If cells could be missing, the workbook is refused: `sheet 'Q1' cannot be rendered completely`, with the reason.

## Known problems

- When BrewDoc cannot check the cells of a sheet, the sheet says `All stored values are shown, but …`. Errors, units and merged cells can then be unmarked.
- A percentage shows all stored digits, such as `9.34886107464732%` where Excel shows `9.35%`.
- Fractions and scaled formats such as `0.0,"K"` print the plain number.
- Currency formats that depend on the language of Excel print the number without the sign.
- Digits that are raised inside a cell lose their position: `10⁶` prints as `106`.
- Large workbooks need much memory: TODO:workbook-memory at the cell limit.

Up: [All formats](README.md) · Next: [OpenDocument text](opendocument.md) · [Receipt](../receipt.md)
