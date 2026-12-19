# Website benchmark

[0.10.0 candidate results](../results/0.10.0/websites.md) separate synthetic
checks, live comparisons and historical examples.

## Repeat the offline captures

From the checkout root, use a supported [JavaScript host](../../FORMATS.md#url-acquisition)
and the project's pinned Python version. Prepare the environment once. The
capture step needs no browser or network connection.

```sh
uv sync --locked --group dev --extra render-js
work=$(mktemp -d)
.venv/bin/python -I benchmarks/websites/scenarios.py > "$work/pages.json"
.venv/bin/python -I benchmarks/websites/capture.py "$work/pages.json" "$work/captures"
```

[scenarios.py](scenarios.py) emits 54 pages with fixed HTML, scripts, stylesheets
and API responses. [capture.py](capture.py) tries static, Auto, Always and Auto
with CSS twice each. Unmapped requests fail the run. Use a fresh directory
for every run. Read `comparison.json` for repeat differences and worker errors.
Each observation retains the receipt and raw streams. Successful conversions
also save `full.md` and the byte-bound `readable.md` prefix. A repeatable capture
can still omit facts.

## Score with independent references

[score.py](score.py) requires a separately prepared reference directory.
The browser collector, reference captures and live corpus are outside this
checkout. The commands above reproduce the capture matrix only.

```sh
.venv/bin/python -I benchmarks/websites/score.py "$work/pages.json" "$references" "$work/captures" "$work/scores.json"
```

Set `references` to a directory with one subdirectory per page ID.
Each `reference.json` must match the manifest's ID, site, family, cohort and
split. For a valid reference, store ordered stages named `static`, `startup`,
zero to three consecutive `scroll1` through `scroll3` stages and `final`.
Each stage binds its JSON file by SHA-256 and lists visible records with
identity, fields, role and source location. Verify associations against the
rendered page before interpreting scores. Inspection text earns no credit.

The study used Playwright 1.65.1 with Chromium 158.0.8127.18 for scoring.
Firefox 159.0 and WebKit 27.2 cross-checked frozen cases. One Firefox
challenge needed a separate replay after a cleanup timeout. Fresh contexts
used a 1024 × 768 viewport, en-US locale, UTC and up to three viewport
scrolls within a shared 30-second budget. Browser observations supplied no
input to live BrewDoc requests.
