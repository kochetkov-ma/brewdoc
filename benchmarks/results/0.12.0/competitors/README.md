# BrewDoc 0.12.0 and other tools

The numbers behind [Results](../../../../docs/benchmarks.md), except the live pages, which
are now those of [0.13.0](../../0.13.0/competitors/README.md). [How we measured](../../../competitors/METHODOLOGY.md)

| Part | Tables | All values |
|---|---|---|
| PDF pages, whole documents, readable files | [rows.md](documents/rows.md) | [results.json](documents/results.json) |
| Saved web pages | [rows.md](saved/rows.md) | [results.json](saved/results.json) |
| Live web pages | [rows.md](live/rows.md) | [results.json](live/results.json) |
| 30 unknown PDF files | [rows.md](sealed/rows.md) | [results.json](sealed/results.json) |
| Small language model ([method](../../../models/METHODOLOGY.md)) | - | [summary.json](../models/summary.json) |

- Measured on 2026-12-22 with commit `039778e`, the release candidate. One fault was fixed after it: BrewDoc failed on
  the unknown PDF file `report-2`. The wheel hash in the files is that of `039778e`.
- **`sealed` calls that failure "refused with a reason"**, because BrewDoc ended with a message. We count it as failed.
- `brewdoc_minus` in `results.json` is BrewDoc minus the other tool: mean, then the lower and upper end of the 95% interval.
- In `summary.json` family `A` is choosing a command, `B` continuing after a refusal and `D` answering from a document.
  `known_without_document` names the 17 questions that are left out of `shared_documents` and `against_baseline`.
- The files hold scores, counts, costs, versions and commands, but no text of a page or document. For live pages they name
  the facts that a tool missed, as in [live-pages.json](../../../competitors/live-pages.json).
- In `rows.md` only the links were changed after the run, and one note was added to `sealed`.
