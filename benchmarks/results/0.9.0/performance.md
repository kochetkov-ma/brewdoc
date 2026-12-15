# Conversion performance

We compared BrewDoc 0.8.0 and 0.9.0 on one macOS 27.2.1 ARM64 host
using CPython 3.12.14. Both versions ran locally, with network acquisition
and JavaScript disabled. The [run overview](README.md) lists the measured
source trees and links to the [quality review](quality.md).

**Total CLI time was nearly unchanged.** A complete pass averaged 30.779 s
in 0.8.0 and 30.519 s in 0.9.0. The core group took 3.8% less time and
the feature probes took 5.7% more. In the separate scale run, the largest
observed improvement was an 11.0% reduction in warm API time on one PDF.

## Public corpus

The [55 public files](../../corpus.json) cover all 15 supported extensions.
Each pass includes the expected refusal of one image-only PDF. The 13 extra
controls are outside these totals. The [capture helper](../../capture_results.py)
recorded the elapsed time of each fresh CLI process, including interpreter
startup, imports, inspection and writing the complete output. It excludes
hashing the result after the process exits.

We excluded an earlier timing run because its two source directories could
have different bytecode caches. For the timing comparison, we extracted both
source trees into fresh directories, verified the imported source paths and
used `-B` with no existing package bytecode. We kept the same interpreter,
installed dependencies and input order for all four passes. Each invocation
used a separate destination and a 300-second timeout.

```sh
/usr/bin/time -l -o time.txt python -B -m brewdoc.cli input --out document.md
```

Pass order was 0.8.0, 0.9.0, 0.9.0, 0.8.0, with each pass sorted by input
ID. The four pass totals were 31.084, 30.946, 30.091 and 30.475 seconds.
The table gives the mean of the two pass totals per version, first by
group and then by extension. Peak RSS is the largest single process's
resident memory in either pass of that version, in MiB.

| Selection | Inputs | 0.8.0 (s) | 0.9.0 (s) | Elapsed change | 0.8.0 peak RSS | 0.9.0 peak RSS |
|---|---:|---:|---:|---:|---:|---:|
| Core | 13 | 21.125 | 20.313 | −3.8% | 192.9 | 188.6 |
| Feature probes | 42 | 9.654 | 10.206 | +5.7% | 198.7 | 200.9 |
| **All** | **55** | **30.779** | **30.519** | **−0.8%** | **198.7** | **200.9** |
| PDF | 9 | 19.931 | 19.096 | −4.2% | 192.9 | 188.6 |
| DOCX | 6 | 1.420 | 1.698 | +19.6% | 85.0 | 85.5 |
| PPTX | 4 | 1.105 | 1.086 | −1.8% | 86.0 | 87.5 |
| EPUB | 2 | 0.705 | 0.740 | +4.9% | 138.1 | 138.8 |
| XLSX | 6 | 1.220 | 1.329 | +8.9% | 55.0 | 54.8 |
| XLSM | 3 | 0.610 | 0.577 | −5.3% | 49.9 | 51.3 |
| XLS | 5 | 1.172 | 1.179 | +0.6% | 55.3 | 57.1 |
| XLSB | 3 | 0.647 | 0.662 | +2.2% | 55.4 | 56.7 |
| ODS | 5 | 1.671 | 1.613 | −3.5% | 198.7 | 200.9 |
| HTML | 7 | 1.300 | 1.421 | +9.3% | 51.8 | 52.8 |
| MD | 1 | 0.189 | 0.312 | +65.2% | 49.3 | 50.4 |
| TXT | 1 | 0.178 | 0.181 | +1.8% | 49.3 | 50.0 |
| ODT | 1 | 0.270 | 0.214 | −20.5% | 52.6 | 52.7 |
| ODP | 1 | 0.179 | 0.227 | +26.7% | 49.0 | 49.9 |
| EML | 1 | 0.181 | 0.183 | +1.4% | 48.7 | 49.7 |

Two passes are sensitive to machine load, process startup and how soon
the capture helper observes process exit. For example, the single Markdown
input took 0.440 and 0.185 s in 0.9.0, consuming 0.17 and 0.15 s of CPU time.
Both DOCX passes took longer in 0.9.0. The separate large DOCX case below
showed a smaller difference. Each version reproduced its earlier Markdown
and normalized receipts across all 55 inputs.

## Scale cases

On the 1,000-row DOCX, file output took 4 ms longer in 0.9.0. On the arXiv
paper, file output took 348 ms less. The paper's Markdown and receipt also
changed. The other three inputs produced identical Markdown and normalized
receipts across versions.

| Input | Mode | 0.8.0 median (s) | 0.9.0 median (s) | Elapsed change |
|---|---|---:|---:|---:|
| arXiv 2302.13971v1 | CLI stdout | 4.835 | 4.518 | −6.6% |
| | CLI file | 4.869 | 4.521 | −7.1% |
| | Warm API | 4.783 | 4.256 | −11.0% |
| Sparse XLSX, 5,000 rows × 20 columns | CLI stdout | 0.753 | 0.704 | −6.5% |
| | CLI file | 0.726 | 0.690 | −5.1% |
| | Warm API | 0.497 | 0.488 | −1.9% |
| DOCX, 1,000 rows × 3 columns | CLI stdout | 0.309 | 0.315 | +2.1% |
| | CLI file | 0.312 | 0.316 | +1.3% |
| | Warm API | 0.104 | 0.104 | +0.03% |
| HTML, 9,000 rows × 10 columns | CLI stdout | 4.295 | 4.273 | −0.5% |
| | CLI file | 4.295 | 4.191 | −2.4% |

Negative changes mean less elapsed time. Percentages use unrounded medians.
The host's one-minute load average rose from 4.0 to 13.0 during the scale run.
Treat these timings as observations on these inputs. They do not establish a
general speedup or a change in content quality.

### Measurement procedure

- Reuse [the four input recipes](../../compare_latency.py) from `generate_inputs`.
  The PDF is a licensed fixture. The workbook has 10,000 numeric cells in
  columns A and T. The DOCX contains a heading and a table. The HTML has
  90,000 cells containing accented Latin and CJK text.
- Use a separate locked environment without an installed BrewDoc package.
  Supply each source tree through `PYTHONPATH`, disable bytecode writes and
  verify the loaded modules come from that tree. Verify input, source and
  runtime hashes before and after each block.
- Run four serial blocks in order 0.8.0, 0.9.0, 0.9.0, 0.8.0. In each block,
  measure seven fresh CLI calls per case to stdout, then seven with `--out`.
  Use the helper's `capture_cli` blocking wait and 120-second deadline.
- For the first three cases, start a separate worker per case per block. Run
  `brewdoc.run(path)` twice to warm it up and time the next nine calls with
  `time.perf_counter()`. The original recipe has no warm HTML case.
- Pool each version's two blocks for 14 CLI measurements per mode or 18 warm
  API measurements. All 332 timed conversions and 24 warmups succeeded.
  Within each version, exit codes, complete Markdown hashes and receipts
  agreed across transports after normalizing the verified output path.

The historical runner pins older source revisions and requires identical
outputs across versions. We reused its inputs and timing primitives with a
fixed four-block schedule. We left its source seals intact and made no
historical acceptance claim for this comparison.
