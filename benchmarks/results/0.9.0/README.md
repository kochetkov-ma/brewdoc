# BrewDoc 0.9.0 vs 0.8.0

**The clearest improvement was the EIA energy table.** All 330 numeric values
survived in both versions. In 0.9.0 the two header tiers cover the right columns,
wrapped labels stay on their records and the extra column is gone. Five other PDFs
changed, including the research papers. Their remaining limitations matter when
using extracted scores or matching prompts to responses.

[Review by document](quality.md) · [Converter comparison](comparison.md) · [Performance](performance.md) · [Website checks](websites.md)

## What changed

Each judgment covers one document and the source locations listed in the review.
Both versions converted the same 54 files per pass. The scan had no text layer
and accounts for one warning in each version.

| Selection | Inputs | 0.8.0 success | 0.8.0 warning | 0.9.0 success | 0.9.0 warning | Failures in either version |
|---|---:|---:|---:|---:|---:|---:|
| Core documents | 13 | 4 | 9 | 5 | 8 | 0 |
| Feature probes | 42 | 25 | 17 | 25 | 17 | 0 |
| **Total** | **55** | **29** | **26** | **30** | **25** | **0** |

- In 0.9.0, 24 emitted files carried a quality warning. Examples include an
  ambiguous footnote beside a missing score, lost table spans and two scientific
  exponents flattened into ordinary digits. These are review judgments, separate
  from the CLI's exit code and omission notices.
- All 46 non-PDF outputs matched byte for byte across versions, as did the FBI
  and Senate PDFs. The six changed PDFs differed in both the complete Markdown
  and the readable projection. Four receipts changed after path normalization,
  for the three arXiv papers and the Federal Register.
- Within each version, both passes matched on all 55 exit codes and normalized
  receipts, and on all 54 emitted Markdown files and readable projections.
  The scan returned exit 1 each time and produced no Markdown to compare.

## Scope and reproducibility

The [catalog](../../CATALOG.md) covers 55 public files across 15 extensions
(5,742,306 bytes). All are test fixtures. The 13 core documents and 42 probes
measure familiar inputs and cannot estimate accuracy on unseen files.
The [manifest](../../corpus.json) and its input hashes matched both selections.
Thirteen additional controls and live website checks are outside these totals.

The comparison used [0.8.0 source](https://github.com/kochetkov-ma/brewdoc/tree/v0.8.0/src/brewdoc)
and [0.9.0 source](https://github.com/kochetkov-ma/brewdoc/tree/v0.9.0/src/brewdoc).
The measured Git tree IDs for `src/brewdoc` were
`41cf892c80f922d267750990beb9b2c5af0a802e` and
`6d86b7278a7123e27cef1e021648e5a0fb460d8c`, respectively.
Both ran under CPython 3.12.14 on macOS 27.2.1 ARM64 with the same installed
dependencies. Each run selected its source via `PYTHONPATH` and verified the
imported module path and version. The shared environment's installed BrewDoc
metadata reported 0.9.0 throughout.

The [capture helper](../../capture_results.py) ran the command below serially
in document ID order with a 300-second timeout. The four passes ran in order
0.8.0, 0.9.0, 0.9.0, 0.8.0. All 220 captures completed without capture errors.

```sh
python -B -m brewdoc.cli '{input}' --out '{output_dir}/document.md'
```

The [comparison method](../../METHODOLOGY.md#compare-observations) compares
SHA-256 hashes of exact Markdown bytes and decoded receipts with only the verified
`out` destination normalized. The readable hash excludes the inspection supplement.
Timing from these passes can reflect different bytecode caches. See the separate
[performance measurements](performance.md) for timing controls.

This curated summary links each judgment to its source annotation. The original
outputs, receipts and capture logs remain local. The [historical registry](../README.md)
identifies portable bundles separately.
