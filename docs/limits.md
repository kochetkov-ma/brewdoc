# Limits

All sizes, counts and times at which BrewDoc stops, so that no bad file can block your computer.

The values themselves are still allowed. MiB means 1,048,576 bytes, KiB 1,024.

## Every file

- A document above a limit is refused, and the reason names the limit. Nothing is cut in silence.
- Exceptions are named in the output: a web page may end as [`partial`](web.md#did-i-get-everything), and the [inspection report](receipt.md#inspection-report) lists what it could not read.
- PDF, Markdown and text files may have any size. What a PDF unpacks is [limited](#pdf).
- These limits do not cap memory: a file below them can need several hundred MiB.

## PDF

| Limit | Value |
|---|---:|
| Unpacked data held at a time, without pictures | 64 MiB |
| Form fields printed on one page | 3,000 |
| Characters of form values on one page | 50,000 |
| Table lines on one page | 10,000 |
| Touching pieces of table lines on one page | 3,000 |
| Places in one table that its lines leave open | 20,000 |
| Separate pieces of text on one page | 3,000 |

- One page above the first limit refuses the file: `PDF unpacked bytes limit exceeded on page 7: 67108864`. Split the document and leave that page out.
- Data packed as differences between rows (a predictor) needs twice the room, so its limit is about 32 MiB, and about 5 MB in one row.
- A page with much text reaches the limit of form fields earlier, in our test a very dense one at 500. The receipt says so.
- A page above the last limit is read across, not by column. The receipt says `too many pieces of text to look for columns`.
- Above the other limits of the table the page keeps its text, and the receipt names what is missing. It also names form values that are damaged or stored as a stream.

## Office and OpenDocument files

For `.docx`, `.pptx`, `.odt` and `.odp`, and the parts of a workbook with names, formulas and macros.

| Limit | Value |
|---|---:|
| Parts in the package | 4,096 |
| Size of one part, unpacked | 32 MiB |
| All parts read, unpacked | 256 MiB |
| XML elements in one part | 2,097,152 |
| XML elements in all parts | 4,194,304 |
| Characters in one part | 33,554,432 |
| Characters in all parts | 67,108,864 |
| Levels of nested elements | 16,384 |

Tables in `.odt` and `.odp`:

| Limit | Value |
|---|---:|
| Columns in one table | 256 |
| Cells in one table | 65,536 |
| Cells in all tables | 262,144 |
| Characters after repeats are written out | 33,554,432 |

## Workbooks

| Limit | Value |
|---|---:|
| Filled cells in all chosen sheets | 2,000,000 |
| Rows times columns of a sparse sheet before it becomes a list | 100,000 |
| Macro project | 16 MiB |

## HTML

| Limit | Value |
|---|---:|
| File size | 32 MiB |
| Elements | 200,000 |
| Levels of nested elements | 256 |
| One attribute | 1 MiB |
| Visible text | 32 MiB |
| Table cells, all tables together | 100,000 |
| Markdown written | 64 MiB |

## EPUB

| Limit | Value |
|---|---:|
| File size | 256 MiB |
| Files in the book | 4,096 |
| Chapters | 4,096 |
| One chapter, unpacked | 8 MiB |
| All text read, unpacked | 32 MiB |
| XML elements in one chapter | 65,536 |
| XML elements in the book | 1,048,576 |
| Levels of nested elements | 64 |
| Columns in one table | 256 |
| Cells in one table | 65,536 |
| Cells in all tables | 262,144 |
| Markdown written | 8 MiB |

## Mail

| Limit | Value |
|---|---:|
| Parts of a message | 1,024 |
| Levels of nested parts | 64 |
| Characters of one header that describes a part, such as `Content-Type`. The rest is left out and named. A message whose parts cannot be found without it is refused | 4,096 |
| Characters of one address list that the inspection report checks. The Markdown shows longer lists too | 65,536 |

## Web addresses

| Limit | Value |
|---|---:|
| One web page, script or data answer | 8 MiB |
| One document | 32 MiB |
| All answers, also broken ones; for POST as much again | 32 MiB |
| Headers and chunk sizes of one answer | 256 KiB |
| Headers of one request of a script | 16 KiB |
| Requests, with CORS questions | 300 |
| Beside these, [POSTs](web-script-reference.md#post-requests) with CORS questions | 75 |
| Data of one such POST | 1 MiB |
| Wait for a POST, at most 1/6 of the total wait, for all 1/3 | 5 s |
| Redirects | 10 |
| Cookies held at once. One more drops the oldest | 100 |
| Bytes of one cookie. A larger one is lost | 4,096 |
| Style sheets with `--fetch-css`, together | 64 KiB |
| Time to connect | 10 s |
| Total wait, changed with `--timeout` | 30 s |

[Unused files loaded ahead](web-javascript.md#files-loaded-ahead) do not count.

A POST above a limit fails alone, like request 301. After 32 MiB a GET refuses the page. After the time, [the page stays as it is](web-javascript.md#what-happens-when-something-fails).

## Scripts

| Limit | Value |
|---|---:|
| Time for scripts, without POSTs | 12 s, or half of `--timeout` |
| Processor time of one step of page code, or of reading its result | 2 s |
| Processor time of the engine process | 45 s |
| Page after its scripts, and any text that they hand over at once | 8 MiB |
| Memory for scripts | 384 MiB |
| Memory of the engine process | 768 MiB |
| Stack for several thousand nested calls. A deeper one gets a `RangeError`, as in browsers | 8 MiB |
| Promise jobs and messages | 50,000 |
| Timers that ran | 600 |
| Timers waiting at the same time | 400 |
| Stored keys | 200 |
| Stored text | 1 MiB |

Each message is its own step. An endless chain ends at 50,000, or before with the time for scripts.

A huge built-in operation, like sorting a giant list, outlasts the limit of its step. The total wait ends it with the page as loaded, or the 45 s with a refusal.

If a container with less memory kills the engine, BrewDoc refuses the page.

Only the last 1,000 cookie writes between two requests count, at most 1 MiB.

## Inspection report

| Limit | Value |
|---|---:|
| Source file, and each saved part | 32 MiB |
| All parts, unpacked | 256 MiB |
| Entries | 1,000,000 |
| Embedded documents | 128 |
| Levels of embedded documents | 16 |
| Size of the report | 64 MiB |

A too large picture or other part of a PDF is named as a gap. Links and the text of the other pages stay in the report.

Up: [BrewDoc](../README.md) · Next: [Formats](formats/README.md) · [Websites](web.md)
