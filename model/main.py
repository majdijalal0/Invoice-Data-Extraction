"""Invoice extractor CLI.

  python main.py invoice.jpg                    -> JSON on stdout (single image, as before)
  python main.py invoice.pdf --out result.xlsx  -> Excel, one row per PDF page
  python main.py folder/ --out result.xlsx      -> every image / PDF in the folder

Dates are written as DD/MM/YYYY and totals as plain 2-decimal numbers (canonical form).
Rows with a missing field are highlighted and listed in the "review" column.
"""
import argparse
import json
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
PDF_EXT = {".pdf"}
FIELDS = ["company", "date", "address", "total"]


def collect_inputs(path: Path) -> list[Path]:
    """Retrieves the paths of images or pdfs in a folder"""
    if path.is_dir():
        return sorted(p for p in path.iterdir() if p.suffix.lower() in IMAGE_EXT | PDF_EXT)
    return [path]


def pages_for(path: Path, tmp: Path, dpi: int, first_only: bool):
    """Yield (page_number, image_path). PDFs are rendered to PNG, images are used as they are."""
    if path.suffix.lower() in PDF_EXT:
        import fitz 
        with fitz.open(path) as doc:
            for i, page in enumerate(doc):
                if first_only and i > 0: 
                    break
                out = tmp / f"{path.stem}_p{i + 1}.png"
                page.get_pixmap(dpi=dpi).save(str(out))
                yield i + 1, out
    else:
        yield 1, path


def write_excel(rows: list[dict], out_path: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "invoices"
    header = ["file", "page", "company", "date", "address", "total", "review"]
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.freeze_panes = "A2"
    warn = PatternFill("solid", start_color="FFF2CC")

    for r in rows:
        date_val = r["date"]
        if date_val:
            try:
                date_val = datetime.strptime(date_val, "%d/%m/%Y").date()
            except ValueError:
                pass  # keep the raw text when it is not a complete date
        total_val = r["total"]
        if total_val:
            try:
                total_val = float(total_val)
            except ValueError:
                pass
        ws.append([r["file"], r["page"], r["company"], date_val, r["address"], total_val, r["review"]])
        row_idx = ws.max_row
        ws.cell(row=row_idx, column=4).number_format = "DD/MM/YYYY"
        ws.cell(row=row_idx, column=6).number_format = "0.00"
        if r["review"]:
            for col in range(1, len(header) + 1):
                ws.cell(row=row_idx, column=col).fill = warn

    widths = {"file": 28, "page": 6, "company": 36, "date": 12, "address": 60, "total": 10, "review": 30}
    for i, name in enumerate(header, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths[name]
    wb.save(out_path)


def main():
    #Defining the arguments to use in the terminal
    ap = argparse.ArgumentParser(description="Extract company, date, address and total from invoices.")
    ap.add_argument("input", help="image, PDF, or a folder of them")
    ap.add_argument("--out", help="write an Excel file (.xlsx) instead of printing JSON")
    ap.add_argument("--dpi", type=int, default=200, help="PDF render resolution (default 200)")
    ap.add_argument("--first-page", action="store_true", help="only process the first page of each PDF")
    args = ap.parse_args()

    src = Path(args.input) #Creating the path from the entered input
    if not src.exists():
        sys.exit(f"Not found: {src}")
    files = collect_inputs(src)
    if not files:
        sys.exit(f"No images or PDFs found in {src}")

    from src.pipeline import InvoiceExtractor  # imported late so --help stays fast
    extractor = InvoiceExtractor()

    rows, times = [], [] #Storing the extracted fields for each file and the time of extraction
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        for f in files:
            try:
                for page, img in pages_for(f, tmp, args.dpi, args.first_page): #Loop on the page number (in case of multipages) + the path of the image
                    t0 = time.perf_counter()
                    error = ""
                    try:
                        result = extractor(str(img), canonical=True) #Extracting
                    except Exception as e:  # keep going on a bad file
                        result = {k: None for k in FIELDS}
                        error = f"error: {type(e).__name__}: {e}"
                    dt = time.perf_counter() - t0
                    times.append(dt)
                    missing = [k for k in FIELDS if not result.get(k)] #Storing the names of the missing fields
                    review = error or ("missing: " + ", ".join(missing) if missing else "")
                    rows.append({"file": f.name, "page": page, **{k: result.get(k) for k in FIELDS},
                                 "review": review})
                    print(f"{f.name} p{page}: {dt:.1f}s {review or 'ok'}", file=sys.stderr, flush=True)
            except Exception as e:  # unreadable PDF / image
                rows.append({"file": f.name, "page": 0, **{k: None for k in FIELDS},
                             "review": f"error: {type(e).__name__}: {e}"})
                print(f"{f.name}: error: {e}", file=sys.stderr, flush=True)

    if times:
        print(f"{len(times)} page(s), {sum(times) / len(times):.1f}s per page on average",
              file=sys.stderr)

    if args.out:
        out_path = Path(args.out)
        write_excel(rows, out_path)
        print(f"Saved {len(rows)} row(s) to {out_path}", file=sys.stderr)
    elif len(rows) == 1:
        print(json.dumps({k: rows[0][k] for k in FIELDS}, indent=2, ensure_ascii=False))
    else:
        print(json.dumps(rows, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()