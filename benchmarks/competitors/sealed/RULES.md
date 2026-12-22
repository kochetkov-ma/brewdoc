# Rules of the sealed PDF set

Rules 1 to 10 were fixed on 2026-12-22 at 06:15 UTC, before any candidate was chosen or downloaded.

## Selection

1. Kinds: reports, invoices, forms, papers, brochures, manuals, legal texts and statistics tables. At least three
   files each, except invoices, where freely licensed files are rare: at least two. At least two languages besides
   English, and at least one file that is written from right to left.
2. The licence is clear from the publisher's page or from law: public domain, Open Government Licence, CC BY,
   CC BY-SA, GNU FDL, Licence Ouverte, dl-de/by or an official text without copyright.
3. The host, with its subdomains, never delivered a PDF to this project before. The SHA-256 is unknown to it too.
4. At most two files per host. robots.txt permits the address. A plain request without login delivers the file.
5. 1 to 150 pages, at most 20 MB, not encrypted against text extraction.
6. Text layer: Poppler finds at least 30 words on at least half of the pages. Only counts are looked at.
7. All candidates are written down with their order before the first download. Per kind the first ones that meet
   rules 2 to 6 are taken. No file is left out because of its look or because of what a tool makes of it.

## Sealing

8. Nobody opens, renders or prints a file, and no tool under test reads one before the release run. Whoever writes
   BrewDoc's PDF code does not look at the files.
9. The measurement is written and tried on other PDFs, which the project knows already.
10. It runs once on the release candidate, with the same limits and commands as the other benchmarks. The first
    complete result counts, whatever it says. Later changes to BrewDoc make the set a known one.

## Added after the download

Rules 11 and 12 were added on 2026-12-22 at 06:41 UTC. The files were downloaded by then, but no tool under test
had read one. Both follow from counts alone.

11. Poppler's text is the reference only where it is readable language. A file in which fewer than 1% of Poppler's
    words are the most common words of its language, or an Arabic file with mostly other letters, counts only under
    "Files read". A file from right to left gets its own table, because Poppler itself writes parts of Arabic words
    in the wrong order. That was seen in a file that the project knew before.
12. Eight-word rows of every file were compared with the 2,091 PDFs that the project knew: nothing in common but
    chance matches.

## What happened

40 candidates were written down at 06:30 UTC and downloaded until 06:35 UTC. 30 were taken. Of the other ten, four
were not needed, three have more than 150 pages, two were refused by their server and one address delivered no PDF.
The two invoices are sample statements of US Medicare, because the server with free sample invoices refused them.
[list.tsv](list.tsv) has the address, licence, SHA-256 and pages of every file.
