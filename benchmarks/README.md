# Document conversion corpus

[corpus.json](corpus.json) indexes 56 existing files (5,777,132 bytes) in
[tests/fixtures](../tests/fixtures). Run examples from a repository checkout.
Fixtures and benchmark tools are not installed by the brewdoc wheel.

Browse the [file catalog](CATALOG.md) for each document's title, topics, structural features and
pages, sheets, chapters or slides. All 56 inputs are public Internet files; none were generated for
this corpus. The [annotation and provenance contract](annotations/README.md) explains source
evidence, download verification and remaining unknowns.

For a complete run, follow the [baseline methodology](METHODOLOGY.md): freeze
the context, capture all 56 inputs twice, compare observations and review source
content. Immutable raw results live in `.codex/reports/<UTC>_baseline-results/`.
Selected completed full runs have reviewed portable bundles in
`benchmarks/results/<run-id>/` in the repository. Browse the
[results registry](results/README.md) for reviewed comparisons, historical bundles
and actual outputs included in those bundles.

The [competitor benchmark](competitors/METHODOLOGY.md) measures BrewDoc and twelve other tools on public
test sets and live pages. It is separate from a corpus run.

The `core` group contains 9 government/research PDFs, 2 Census workbooks,
1 Apache HTML reference and the Herland EPUB novel.
The `feature_probe` group contains 20 upstream Calamine parser examples, 10
DOCX/PPTX container examples, 3 Tika EML/ODT/ODP examples, 1 Docling ODP example,
6 MDN HTML learning examples, 1 EPUBCheck example and 2 original Markdown/text files.
Keep the 13 core and 43 feature-probe results separate. Every input already appears in the
test suite; this is a reusable comparison set, not a held-out quality set.

HTML adds three table pages, two article examples, a technical reference and a form.
Each source annotation covers one recovered body, including navigation and footer
content. See [HTML source scope](annotations/README.md#html-body-records) for
tables, declared controls, literal code and static exclusions. Source coverage
does not establish format acceptance. A targeted seven-HTML capture has its own
selection and cannot count as a complete 56-input run. Historical runs retain
their frozen manifests and recorded coverage.

## EPUB acceptance

The two existing EPUB 3 sources add 17 declared spine units. Minimal EPUBCheck
source review covers all members and reading text. Herland review covers all 16
spine items and navigation, complete titlepage, imprint, colophon and uncopyright,
and paragraph samples in chapters 1, 6 and 12, including chapter 6 verse.
It does not establish exhaustive novel or visual layout fidelity. EPUB 2
evidence is synthetic; no additional EPUB corpus is included.

Each source receives two targeted captures for output acceptance. The scoped
EPUB iteration compares the previous 47-input selection once before and once
after shared changes. This compatibility comparison is separate from a complete
two-pass 56-input benchmark. Historical result bundles retain their denominators.

The accepted capture pair for each EPUB agrees byte for byte and retains the
same complete receipt after only output-path normalization. All 17 units, declared
metadata, source headings, reviewed text, Unicode, alt-text images and links
survive the stated review scope. Herland has 1,428 text regions: 1,410 source
paragraphs, 16 headings and 2 images. Four earlier captures exposed a lost
`hgroup` heading and remain quality-failure evidence; there were eight capture
attempts in total, of which four were accepted.

BrewDoc 0.12.0 changed both accepted outputs. Minimal EPUBCheck now has 1,998 bytes,
SHA-256 `afb39eebeb1bac41a30c32cb1725281da4a8a86acbbf307fadf98f70cb715217`,
1 unit, 2 text regions and 0 tables (was 1,949 bytes). Herland now has 316,868
bytes, SHA-256 `f1c93121c05cafd8cb7d392824d8f35095a3b72fa65a34dee1586e3738a533cb`,
16 units, 1,428 text regions and 0 tables (was 317,606 bytes). Both lose the
omission for SVG and MathML, because formulas and drawing text are read now, and
name the form controls and the styling inside code and formulas that stay out.
Herland loses 16 anchors that no link uses and gains nine `***` lines, one for each
`<hr/>` of the source. Nothing else changed: all 1,410 source paragraphs and 16
headings appear in spine order.

Optional `accepted_output` objects in fixture receipts identify reviewed UTF-8
Markdown by hash and byte length and retain the full receipt with only `out`
normalized to null. The object is internal evidence, not a public receipt field
or an authored Markdown golden. Detailed observed Markdown and review notes
remain in local capture trees.

## Find an input

Each document has a stable `id`, title, topics, language, repository-relative
`path`, `provenance_kind`, original `source_url`, observed `download_url`,
`source_verification`, license links, local `sha256` and `size_bytes`, format,
variant, group, origin kind, searchable features and `annotation_path`.
The root `schema_version` is 2; `gaps` lists missing coverage. IDs do not change
when a file moves. Public origin and feature-probe selection are separate fields.

For example, list the ODS probes with Python:

```sh
python3 - <<'PY'
import json
from pathlib import Path

corpus = json.loads(Path("benchmarks/corpus.json").read_text())
for document in corpus["documents"]:
    if document["format"] == "ods":
        print(document["id"], document["path"], ", ".join(document["features"]))
PY
```

Features describe source content and observed package structures, not successful
conversion. The scan has five image-only pages; brewdoc refuses it because it
has no text layer. An empty workbook or slide and an unreadable document are
different cases. Preserve the actual outcome when comparing tools.

[Fixture provenance](../tests/fixtures/SOURCES.md) owns source URLs, licenses and
input hashes. Shape descriptions distinguish observed package features from
claims implied by fixture names. The index uses inspected features. Hashes
identify the stored bytes; changing upstream URLs do not authorize automatic
replacement.

## Capture one command

[Capture helper](capture_results.py) runs one explicit command and retains its
outputs. Prepare brewdoc using the project's development setup, then choose a
new result directory:

```sh
tool_version=$(.venv/bin/python -c 'import brewdoc; print(brewdoc.__version__)')
.venv/bin/python benchmarks/capture_results.py \
  --input tests/fixtures/xlsx/calamine-date.xlsx \
  --output-dir /tmp/brewdoc-date-run-001 \
  --tool brewdoc --tool-version "$tool_version" --timeout 60 \
  -- .venv/bin/python -m brewdoc.cli '{input}' --out '{output_dir}/document.md'
```

The result directory must not exist. Choose another name for each run.
`{input}` becomes the absolute input path; `{output_dir}` becomes the new
result directory's `artifacts/` subdirectory. Quote both placeholders in shell
commands. For another tool, supply its already installed executable, exact
version label and arguments after `--`. The helper does not discover or install
tools, invoke a shell, or choose comparison runs.

Each result contains `result.json`, raw `stdout.bin` and `stderr.bin`, and
`artifacts/`. JSON records the declared tool/version, input hash and size,
original and expanded command arguments, working directory, start time, elapsed
subprocess time, timeout, status, return code and output paths/hashes. Tool
versions are supplied by the caller; record the version actually used. Command
arguments preserve options. Only files under `artifacts/` are inventoried;
outputs written elsewhere are not discovered. Symlinks and special files are
identified without hashing their targets.

Status can be `success`, `nonzero_exit`, `signal`, `timeout`, `spawn_error`
or `interrupted`. The helper exits 0 for a successful command, 1 for a captured
command failure, and 2 for usage or capture I/O errors. `capture_errors` records
incomplete stream hashing or artifact inventory while retaining the command's
status and readable evidence. Unreadable stream records can be null; an unwritable
result directory can prevent `result.json` from being saved.
No timeout applies unless supplied. On POSIX, timeout stops the command's process
group; elsewhere it stops the direct child. Run foreground commands that finish
before their output is inspected. The working directory and environment are
inherited; stdin is disabled.

Keep raw captures local. Partial, smoke and debug runs stay local; only explicitly
selected completed full runs enter the [shared registry](results/README.md).
Its bundles preserve Markdown bytes and document receipt/path transformations.
Captured Markdown is an observation, not an authored expected output. Timing,
exit status and matching hashes do not establish semantic quality. Compare the
actual output against source pages, cells, main-story blocks, slides or HTML
bodies and retain review notes beside the run.
The fixture receipt snapshots and synthetic unit assertions remain separate.

## Attribution

The original fixture bytes are reused without modification by this corpus.
Keep the source and license links with redistributed inputs. Calamine examples
retain the [MIT notice](LICENSES/calamine-MIT.txt), copyright 2016 Johann Tuffe.
Government documents retain their individual public-domain bases in the index.

The six MDN HTML learning examples use CC0-1.0; their pinned license links are
in the index. The Apache HTTP Server reference retains its
[Apache-2.0 license](LICENSES/apache-httpd-LICENSE.txt) and
[upstream NOTICE](LICENSES/apache-httpd-NOTICE.txt), copyright 2026 The Apache
Software Foundation. The original HTML keeps its attribution footer.

The three research papers are licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/):

- Hugo Touvron and coauthors, [LLaMA: Open and Efficient Foundation Language Models](https://arxiv.org/abs/2302.13971v1), arXiv 2302.13971v1.
- Rafael Rafailov, Archit Sharma, Eric Mitchell, Stefano Ermon, Christopher D. Manning and Chelsea Finn, [Direct Preference Optimization: Your Language Model is Secretly a Reward Model](https://arxiv.org/abs/2305.18290v3), arXiv 2305.18290v3.
- Dirk Groeneveld and coauthors, [OLMo: Accelerating the Science of Language Models](https://arxiv.org/abs/2402.00838v4), arXiv 2402.00838v4.

Full author lists and version records are available at the linked source pages
and in the unchanged PDFs. Conversions produce separate derived artifacts;
retain attribution and describe those changes when sharing them.
