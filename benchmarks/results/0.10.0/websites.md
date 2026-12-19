# Website recovery in the 0.10.0 candidate

**Auto recovered more records, but many live pages still lacked essential content.**
Use `brewdoc --url URL --render-js auto` with the optional JavaScript engine.
Bare `--url` keeps scripts disabled. The experimental adaptive default did not
clear the adoption criteria. Host contention prevented a reliable overhead
comparison, and the stopped LLM evaluation yielded no comprehension verdict.

The comparison used [0.9.2 source](https://github.com/kochetkov-ma/brewdoc/commit/64b3526b0b7b0ddbcf20846c3648d42a5589a1c7)
and development builds based on that revision, with CPython 3.12.14 on macOS
27.3 arm64. Measurements preceded the final partial-capture receipt wording
and version change. These figures describe the measured source builds.

## Live pages

The sample covered 120 pages from 108 sites across single-page apps, progressive
web apps, delayed or lazy content, API data, hydration and static controls.
We scored ordered records in readable Markdown against browser observations.
A price under the wrong header earns no credit. A complete page retains every
required record. A refusal against a valid reference earns zero.

| Sample | Baseline Auto | Candidate Auto | Complete pages |
|---|---:|---:|---:|
| Development, provisional | 4,948/8,102 | 5,327/8,102 | 8 to 9 of 68 |
| Independent, exact matches | 456/1,561 | 484/1,561 | 1 of 28 in both |

Of 90 development pages, 10 were excluded before measurement and 12 changed
between browser visits. The 68 comparable pages spanned 62 sites. Most record
boundaries still rely on automatic annotation. On the 53 dynamic pages,
site-averaged recall rose 7.63 percentage points and completeness rose 2.08
points. Neither reached the 10-point target. Both versions kept 52 of 110
records added after scrolling.

Of 30 independent pages, one visit stopped and one reference changed.
Static baseline extraction recovered 434/1,561 exact records. The only exact
complete page was static. The adaptive experiment and explicit candidate Auto
produced identical chapter bodies on all 28 pages.

Separately, a manual review found enough information for the main task on
**13 of 28** candidate pages. The other 15 had material gaps, including missing
tables and application content. A useful answer can survive changes to code
or paragraph boundaries that prevent an exact match. The evidence does not
establish that a longer wait would recover the missing content.

## Frozen scenarios

The [offline matrix](../../websites/README.md) contains 49 content pages and
five additional negative controls. Checks also cover refusals, hidden text,
structure, duplicates and unwanted script execution.

| Mode | Ordered records | Complete pages | Checks passed |
|---|---:|---:|---:|
| Baseline static | 12/55 | 9/49 | 14/54 |
| Baseline Auto | 29/55 | 24/49 | 28/54 |
| Baseline Always | 35/55 | 30/49 | 33/54 |
| Baseline Auto with CSS | 29/55 | 24/49 | 29/54 |
| Candidate static | 18/55 | 14/49 | 19/54 |
| Candidate Auto or Always | 49/55 | 43/49 | 47/54 |
| Candidate Auto with CSS | 49/55 | 43/49 | 48/54 |

All 756 repeat pairs matched across 1,512 captures, including the adaptive
experiment. Candidate Auto kept all 18 static records and ran no scripts on
the 11 designated static controls. It recovered all seven routing cases.
Three intersection callbacks, a finite interval, a delayed API update and
MessageChannel still lost one record each. External CSS removed a mobile
duplicate without increasing record recall.

## Separate checks

On the [six historical dynamic pages](../0.9.0/websites.md), Auto recovered
40/122 fields on the baseline and 65/122 on the candidate. Complete pages
rose from two to three. One variable site accounted for 24 of the 25 extra
fields. An earlier baseline run had already recovered them. All modes
retained the static control's 60 fields.

The [55-document comparison](../../METHODOLOGY.md) covered 220 captures across
two passes per build. Both builds had 36 successes, 19 warnings and no failures.
Each pass yielded 54 files and one expected scan refusal. Seven HTML omission
notices changed. Only the form example gained chapter content, the visible
“Send your message” label. Inspection supplements retained their content.
