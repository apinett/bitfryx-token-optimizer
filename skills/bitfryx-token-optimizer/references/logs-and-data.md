# Logs, spreadsheets, PDFs and screenshots

## Logs and console output

`python log_trim.py app.log` keeps:
- full Python tracebacks and lines with error/exception/fail/timeout/warning (plus 3 lines of
  context, `--context N`);
- the last 120 lines (`--tail N`);
- with `--grep TEXT`, every line that mentions an order, a customer, a document id;
- and collapses repeated lines that differ only in time or numbers ("Waiting for response…
  (×240)").

In a test, a 2,500-line log (~43,000 est. tokens) became 18 lines (~270) without losing the
traceback or the warnings. If the error is not in the trimmed view, ask for the time window when
it happened or raise `--tail`, instead of reading the whole log.

For a lone traceback, the last frame and the error line are usually enough; if it says
"During handling of the above exception…", the whole chain is needed.

## Spreadsheets (Google Sheets, Excel, CSV)

1. **Structure first**: sheet/tab names (file metadata) and the header row of the relevant tab.
2. **Exact range**: request only the needed columns and rows (e.g. `A1:J200` of the current
   month's tab), not the whole workbook.
3. **To understand the data**: row count + 5 sample rows + the rows that match the filter (id,
   date, status). Count and filter with code, not by reading rows in the chat.

Quick look at a local CSV with nothing to install:

```python
import csv, itertools, sys
with open(sys.argv[1], newline="", encoding="utf-8-sig") as f:
    r = csv.reader(f); head = next(r); rows = list(r)
print(head); print(len(rows), "rows")
for row in itertools.islice(rows, 5): print(row)
```

## PDFs (invoices, delivery notes, scanned documents)

- Extract text only from the relevant page(s); such documents rarely need more than 1–2.
- To design or fix a parser: 1–2 representative documents per type (plus the failing one), not
  twenty. Show the extracted text around the field, not the whole document.
- If the PDF is scanned (no text layer), only then look at it as an image.

## Screenshots and images

An image costs roughly width × height / 750 tokens (e.g. 1000×1000 px ≈ 1,300). Crop to the
area that matters (the form, the error message) and downscale to ≤ 1000 px wide before
sending; to read text, copying the text often beats a screenshot.
