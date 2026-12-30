> Added by hand: BrewDoc 0.12.0 ended on `report-2` with an internal error. The tables below count it as refused with a reason, but it is a failure. It was fixed before the release and not measured again.

### How close does each tool come to Poppler's text on PDFs nobody looked at?

Nobody at BrewDoc looked at these files before this run. They have no reference answers, so every tool is compared with the text that Poppler 26.10.0 reads. Where Poppler mixes columns, a tool that reads correctly scores lower. This table does not show who reads best. 28 of the 30 files count in the averages. 2 count only as read, because Poppler finds no readable text in them: report-3 (MedECC) and law-3 (US Courts).

| Tool | Word order | Missing words | Added words | Files read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | 0.863 | 0.058 | 0.080 | 29 of 30 |
| BrewDoc 0.11.0 | 0.866 | 0.052 | 0.071 | 30 of 30 |
| MarkItDown 0.1.10 | 0.829 | 0.067 | 0.058 | 30 of 30 |
| Xberg 1.5.5 | 0.903 | 0.018 | 0.009 | 30 of 30 |
| anydoc 0.2.5 | 0.755 | 0.161 | 0.143 | 25 of 30 |
| Docling 2.159.1 | 0.860 | 0.011 | 0.011 | 30 of 30 |
| LiteParse 2.26.0 | 0.892 | 0.034 | 0.007 | 30 of 30 |
| PyMuPDF4LLM 2.3 | 0.785 | 0.125 | 0.106 | 30 of 30 |

[Raw results](results.json) · [Commands and versions](../documents/rows.md#versions-and-commands) · Test set: [30 public PDFs](../../../../competitors/sealed/list.tsv), chosen by us by [fixed rules](../../../../competitors/sealed/RULES.md)

### And only the numbers?

Where Poppler mixes columns, a tool that reads correctly scores lower. This table does not show who reads best.

| Tool | Missing numbers | Added numbers |
|---|---:|---:|
| BrewDoc 0.12.0 | 0.087 | 0.121 |
| BrewDoc 0.11.0 | 0.055 | 0.082 |
| MarkItDown 0.1.10 | 0.044 | 0.069 |
| Xberg 1.5.5 | 0.076 | 0.039 |
| anydoc 0.2.5 | 0.181 | 0.117 |
| Docling 2.159.1 | 0.014 | 0.026 |
| LiteParse 2.26.0 | 0.124 | 0.007 |
| PyMuPDF4LLM 2.3 | 0.135 | 0.118 |

[Raw results](results.json) · [Commands and versions](../documents/rows.md#versions-and-commands) · Test set: [30 public PDFs](../../../../competitors/sealed/list.tsv), chosen by us by [fixed rules](../../../../competitors/sealed/RULES.md)

### And with each tool's own default?

BrewDoc's default also writes facts about the file, which count as added. Where Poppler mixes columns, a tool that reads correctly scores lower. This table does not show who reads best.

| Tool | Word order | Missing words | Added words | Files read |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0, default | 0.814 | 0.057 | 0.173 | 29 of 30 |
| BrewDoc 0.11.0, default | 0.816 | 0.051 | 0.163 | 30 of 30 |
| MarkItDown 0.1.10 | 0.829 | 0.067 | 0.058 | 30 of 30 |
| Xberg 1.5.5, default | 0.903 | 0.018 | 0.009 | 30 of 30 |
| Xberg 1.5.5, with layout model | 0.871 | 0.062 | 0.047 | 28 of 30 |
| anydoc 0.2.5 | 0.755 | 0.161 | 0.143 | 25 of 30 |
| Docling 2.159.1, default | 0.303 | 0.662 | 0.611 | 11 of 30 |
| LiteParse 2.26.0, default | 0.860 | 0.030 | 0.064 | 30 of 30 |
| PyMuPDF4LLM 2.3, default | 0.921 | 0.010 | 0.011 | 30 of 30 |

[Raw results](results.json) · [Commands and versions](../documents/rows.md#versions-and-commands) · Test set: [30 public PDFs](../../../../competitors/sealed/list.tsv), chosen by us by [fixed rules](../../../../competitors/sealed/RULES.md)

### And only the numbers, by default?

BrewDoc's default also writes facts about the file, which count as added. Where Poppler mixes columns, a tool that reads correctly scores lower. This table does not show who reads best.

| Tool | Missing numbers | Added numbers |
|---|---:|---:|
| BrewDoc 0.12.0, default | 0.079 | 0.328 |
| BrewDoc 0.11.0, default | 0.051 | 0.293 |
| MarkItDown 0.1.10 | 0.044 | 0.069 |
| Xberg 1.5.5, default | 0.076 | 0.039 |
| Xberg 1.5.5, with layout model | 0.130 | 0.074 |
| anydoc 0.2.5 | 0.181 | 0.117 |
| Docling 2.159.1, default | 0.714 | 0.642 |
| LiteParse 2.26.0, default | 0.104 | 0.076 |
| PyMuPDF4LLM 2.3, default | 0.028 | 0.039 |

[Raw results](results.json) · [Commands and versions](../documents/rows.md#versions-and-commands) · Test set: [30 public PDFs](../../../../competitors/sealed/list.tsv), chosen by us by [fixed rules](../../../../competitors/sealed/RULES.md)

### And the Arabic file alone?

The averages above include this file. Poppler itself writes parts of Arabic words in the wrong order, so correct text does not reach 1. Where Poppler mixes columns, a tool that reads correctly scores lower. This table does not show who reads best.

| Tool | Word order | Missing words | Added words |
|---|---:|---:|---:|
| BrewDoc 0.12.0 | 0.834 | 0.133 | 0.143 |
| BrewDoc 0.11.0 | 0.085 | 0.893 | 0.896 |
| MarkItDown 0.1.10 | 0.105 | 0.889 | 0.890 |
| Xberg 1.5.5 | 0.814 | 0.083 | 0.088 |
| anydoc 0.2.5 | 0.069 | 0.892 | 0.896 |
| Docling 2.159.1 | 0.826 | 0.132 | 0.136 |
| LiteParse 2.26.0 | 0.827 | 0.137 | 0.148 |
| PyMuPDF4LLM 2.3 | 0.860 | 0.050 | 0.060 |

[Raw results](results.json) · [Commands and versions](../documents/rows.md#versions-and-commands) · Test set: [30 public PDFs](../../../../competitors/sealed/list.tsv), chosen by us by [fixed rules](../../../../competitors/sealed/RULES.md)

### And only its numbers?

Where Poppler mixes columns, a tool that reads correctly scores lower. This table does not show who reads best.

| Tool | Missing numbers | Added numbers |
|---|---:|---:|
| BrewDoc 0.12.0 | 0.029 | 0.081 |
| BrewDoc 0.11.0 | 0.006 | 0.054 |
| MarkItDown 0.1.10 | 0.006 | 0.039 |
| Xberg 1.5.5 | 0.126 | 0.025 |
| anydoc 0.2.5 | 0.183 | 0.034 |
| Docling 2.159.1 | 0.029 | 0.096 |
| LiteParse 2.26.0 | 0.109 | 0.071 |
| PyMuPDF4LLM 2.3 | 0.029 | 0.141 |

[Raw results](results.json) · [Commands and versions](../documents/rows.md#versions-and-commands) · Test set: [30 public PDFs](../../../../competitors/sealed/list.tsv), chosen by us by [fixed rules](../../../../competitors/sealed/RULES.md)

### What does each tool do with these files?

Failed means crashed, stopped at 60 s or at the memory limit, or an empty file reported as success: Xberg 1.5.5, with layout model 2 × limit: time; Docling 2.159.1, default 19 × limit: memory.

| Tool | Converted | Refused with a reason | Not supported | Failed |
|---|---:|---:|---:|---:|
| BrewDoc 0.12.0 | 29 | 1 | 0 | 0 |
| BrewDoc 0.11.0 | 30 | 0 | 0 | 0 |
| BrewDoc 0.12.0, default | 29 | 1 | 0 | 0 |
| BrewDoc 0.11.0, default | 30 | 0 | 0 | 0 |
| MarkItDown 0.1.10 | 30 | 0 | 0 | 0 |
| Xberg 1.5.5 | 30 | 0 | 0 | 0 |
| Xberg 1.5.5, default | 30 | 0 | 0 | 0 |
| Xberg 1.5.5, with layout model | 28 | 0 | 0 | 2 |
| anydoc 0.2.5 | 25 | 5 | 0 | 0 |
| Docling 2.159.1 | 30 | 0 | 0 | 0 |
| Docling 2.159.1, default | 11 | 0 | 0 | 19 |
| LiteParse 2.26.0 | 30 | 0 | 0 | 0 |
| LiteParse 2.26.0, default | 30 | 0 | 0 | 0 |
| PyMuPDF4LLM 2.3 | 30 | 0 | 0 | 0 |
| PyMuPDF4LLM 2.3, default | 30 | 0 | 0 | 0 |

[Raw results](results.json) · [Commands and versions](../documents/rows.md#versions-and-commands) · Test set: [30 public PDFs](../../../../competitors/sealed/list.tsv), chosen by us by [fixed rules](../../../../competitors/sealed/RULES.md)
