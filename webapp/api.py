"""HTTP API wrapping the invoice-extractor Docker image.

The extraction pipeline and model are provided by the base image. This file
only handles uploads, document rendering, API responses, and concurrency.
"""

from __future__ import annotations

import asyncio
import base64
import math
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import fitz  
from PIL import Image, ImageOps
from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from excel_export import build_xlsx
from src.normalize import canonical_entities
from src.pipeline import InvoiceExtractor


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

FIELDS = ("company", "date", "address", "total")

IMAGE_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
}
ALLOWED_EXTENSIONS = IMAGE_EXTENSIONS | {".pdf"}

PDF_DPI = 200
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  
MAX_DOCUMENT_PAGES = 20
MAX_IMAGE_PIXELS = 20_000_000
UPLOAD_CHUNK_BYTES = 1024 * 1024

# OCR + model inference are CPU-heavy. Only one pipeline call runs at a time.
EXTRACTION_LOCK = threading.Lock()

XLSX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)


# ---------------------------------------------------------------------------
# XLSX export request
# ---------------------------------------------------------------------------

class ExportRow(BaseModel):
    """One edited ledger page as sent by the frontend."""

    file: str
    page: int = Field(ge=0)
    company: str | None = None
    date: str | None = None
    address: str | None = None
    total: str | None = None
    currency: str | None = None
    review: str | None = None


class ExportRequest(BaseModel):
    rows: list[ExportRow] = Field(min_length=1, max_length=5000)


# ---------------------------------------------------------------------------
# Application errors and page representation
# ---------------------------------------------------------------------------

class UploadValidationError(Exception):
    """The uploaded document is invalid or cannot be read."""


class UploadTooLargeError(Exception):
    """The document exceeds an API processing limit."""


@dataclass
class PreparedPage:
    page_number: int
    image_path: Path | None
    render_error: str | None = None


# ---------------------------------------------------------------------------
# Model lifecycle
# ---------------------------------------------------------------------------

async def _load_model(app: FastAPI) -> None:
    """Load InvoiceExtractor once, without blocking the health endpoint."""
    try:
        app.state.extractor = await run_in_threadpool(
            InvoiceExtractor,
            refine_regions=False,
        )
        app.state.model_status = "ready"
        app.state.model_error = None
    except Exception as exc:
        app.state.extractor = None
        app.state.model_status = "error"
        app.state.model_error = f"{type(exc).__name__}: {exc}"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.extractor = None
    app.state.model_status = "loading"
    app.state.model_error = None

    loading_task = asyncio.create_task(_load_model(app))
    try:
        yield
    finally:
        # Do not leave model initialization running during a graceful shutdown.
        await asyncio.gather(loading_task, return_exceptions=True)


app = FastAPI(
    title="Invoice Extractor API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:3000",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Report server availability separately from model readiness."""
    return {
        "status": "ok",
        "model_status": request.app.state.model_status,
        "fields": list(FIELDS),
        "error": request.app.state.model_error,
    }


# ---------------------------------------------------------------------------
# Bounding-box serialization
# ---------------------------------------------------------------------------

def normalize_boxes(spans: Any) -> dict[str, list[list[float]]]:
    """Convert existing OCR spans into LayoutLM 0-1000 bounding boxes.

    The current pipeline exposes spans for company and address. Date and total
    intentionally remain empty until the pipeline itself exposes their boxes.
    """
    boxes: dict[str, list[list[float]]] = {field: [] for field in FIELDS}
    if not isinstance(spans, dict):
        return boxes

    for field in FIELDS:
        field_spans = spans.get(field, [])
        if not isinstance(field_spans, (list, tuple)):
            continue

        for span in field_spans:
            if isinstance(span, dict):
                bbox = span.get("bbox", span.get("box"))
            else:
                bbox = span

            if bbox is None:
                continue

            try:
                coordinates = [float(value) for value in bbox]
            except (TypeError, ValueError):
                continue

            if len(coordinates) != 4 or not all(
                math.isfinite(value) for value in coordinates
            ):
                continue

            x0, y0, x1, y1 = coordinates
            # extract_words supplies LayoutLM-normalized coordinates (0-1000).
            if 0 <= x0 < x1 <= 1000 and 0 <= y0 < y1 <= 1000:
                boxes[field].append(coordinates)

    return boxes


def normalize_fields(entities: Any) -> dict[str, str | None]:
    """Apply the project's canonical date/amount formatting and fixed schema."""
    if not isinstance(entities, dict):
        raise RuntimeError("Pipeline returned fields in an unexpected format.")

    canonical = canonical_entities(entities)
    return {
        field: (
            None
            if canonical.get(field) is None or canonical.get(field) == ""
            else str(canonical.get(field))
        )
        for field in FIELDS
    }


# ---------------------------------------------------------------------------
# Document preparation
# ---------------------------------------------------------------------------

def _prepare_pdf_pages(
    file_path: Path,
    workdir: Path,
    first_page_only: bool,
) -> list[PreparedPage]:
    pages: list[PreparedPage] = []

    try:
        document = fitz.open(str(file_path))
    except Exception as exc:
        raise UploadValidationError(f"Cannot read PDF: {exc}") from exc

    with document:
        if document.is_encrypted or document.needs_pass:
            raise UploadValidationError(
                "Password-protected PDFs are not supported."
            )

        page_count = document.page_count
        if page_count < 1:
            raise UploadValidationError("The PDF contains no pages.")

        if not first_page_only and page_count > MAX_DOCUMENT_PAGES:
            raise UploadTooLargeError(
                f"PDF has {page_count} pages. Maximum allowed: "
                f"{MAX_DOCUMENT_PAGES}. You can retry with first_page_only=true."
            )

        page_indices = range(1) if first_page_only else range(page_count)

        for index in page_indices:
            output_path = workdir / f"page_{index + 1}.png"
            try:
                page = document.load_page(index)
                rect = page.rect
                estimated_width = math.ceil(rect.width * PDF_DPI / 72)
                estimated_height = math.ceil(rect.height * PDF_DPI / 72)

                if (
                    estimated_width <= 0
                    or estimated_height <= 0
                    or estimated_width * estimated_height > MAX_IMAGE_PIXELS
                ):
                    raise UploadTooLargeError(
                        f"PDF page {index + 1} exceeds the maximum rendered image size."
                    )

                pixmap = page.get_pixmap(dpi=PDF_DPI, alpha=False)
                if pixmap.width * pixmap.height > MAX_IMAGE_PIXELS:
                    raise UploadTooLargeError(
                        f"PDF page {index + 1} exceeds the maximum rendered image size."
                    )
                pixmap.save(str(output_path))
                pages.append(PreparedPage(index + 1, output_path))

            except UploadTooLargeError:
                raise
            except Exception as exc:
                pages.append(
                    PreparedPage(
                        page_number=index + 1,
                        image_path=None,
                        render_error=f"{type(exc).__name__}: {exc}",
                    )
                )

    return pages


def _prepare_image_pages(
    file_path: Path,
    workdir: Path,
    first_page_only: bool,
) -> list[PreparedPage]:
    pages: list[PreparedPage] = []

    try:
        source = Image.open(file_path)
    except Exception as exc:
        raise UploadValidationError(f"Cannot read image: {exc}") from exc

    with source:
        frame_count = getattr(source, "n_frames", 1)
        selected_count = 1 if first_page_only else frame_count

        if selected_count > MAX_DOCUMENT_PAGES:
            raise UploadTooLargeError(
                f"Image contains {selected_count} frames. Maximum allowed: "
                f"{MAX_DOCUMENT_PAGES}. You can retry with first_page_only=true."
            )

        for index in range(selected_count):
            output_path = workdir / f"page_{index + 1}.png"
            try:
                source.seek(index)
                width, height = source.size
                if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                    raise UploadTooLargeError(
                        f"Image frame {index + 1} exceeds the maximum pixel dimensions."
                    )

                image = ImageOps.exif_transpose(source.copy()).convert("RGB")
                image.save(output_path, format="PNG")
                pages.append(PreparedPage(index + 1, output_path))

            except UploadTooLargeError:
                raise
            except Exception as exc:
                pages.append(
                    PreparedPage(
                        page_number=index + 1,
                        image_path=None,
                        render_error=f"{type(exc).__name__}: {exc}",
                    )
                )

    return pages


def prepare_pages(
    file_path: Path,
    suffix: str,
    workdir: Path,
    first_page_only: bool,
) -> list[PreparedPage]:
    """Render a PDF or raster image into PNG pages for the OCR pipeline."""
    if suffix == ".pdf":
        pages = _prepare_pdf_pages(file_path, workdir, first_page_only)
    else:
        pages = _prepare_image_pages(file_path, workdir, first_page_only)

    if not pages:
        raise UploadValidationError("No readable pages were found in the document.")
    return pages


# ---------------------------------------------------------------------------
# Per-page extraction
# ---------------------------------------------------------------------------

def extract_page(extractor: InvoiceExtractor, page: PreparedPage) -> dict[str, Any]:
    started = time.perf_counter()

    fields: dict[str, str | None] = {field: None for field in FIELDS}
    boxes: dict[str, list[list[float]]] = {field: [] for field in FIELDS}
    image_data: str | None = None
    image_size: list[int] | None = None
    error = page.render_error

    if error is None:
        try:
            assert page.image_path is not None

            image_bytes = page.image_path.read_bytes()
            with Image.open(page.image_path) as page_image:
                image_size = [int(page_image.width), int(page_image.height)]

            image_data = (
                "data:image/png;base64,"
                + base64.b64encode(image_bytes).decode("ascii")
            )

            # analyze() performs OCR + model inference once and already returns
            # company/address spans via build_entities(return_spans=True).
            with EXTRACTION_LOCK:
                entities, spans = extractor.analyze(str(page.image_path))

            fields = normalize_fields(entities)
            boxes = normalize_boxes(spans)

        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"

    missing = [field for field in FIELDS if not fields.get(field)]
    review = error or (f"missing: {', '.join(missing)}" if missing else "")

    return {
        "page": page.page_number,
        "image": image_data,
        "image_size": image_size,
        "fields": fields,
        "boxes": boxes,
        "review": review,
        "error": error,
        "seconds": round(time.perf_counter() - started, 3),
    }


def process_document(
    file_path: Path,
    suffix: str,
    first_page_only: bool,
    workdir: Path,
    extractor: InvoiceExtractor,
) -> list[dict[str, Any]]:
    """Prepare and process each page; an individual page failure is retained."""
    prepared_pages = prepare_pages(
        file_path=file_path,
        suffix=suffix,
        workdir=workdir,
        first_page_only=first_page_only,
    )
    return [extract_page(extractor, page) for page in prepared_pages]


# ---------------------------------------------------------------------------
# Extraction endpoint
# ---------------------------------------------------------------------------

@app.post("/extract")
async def extract(
    request: Request,
    file: UploadFile = File(...),
    first_page_only: bool = Form(False),
) -> dict[str, Any]:
    """Extract the four invoice fields from one image or PDF upload."""
    model_status = request.app.state.model_status
    if model_status == "loading":
        raise HTTPException(
            status_code=503,
            detail={
                "code": "model_loading",
                "message": "The extraction model is still loading. Retry shortly.",
            },
        )
    if model_status != "ready" or request.app.state.extractor is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "model_unavailable",
                "message": request.app.state.model_error or "The extraction model is unavailable.",
            },
        )

    # Strip both POSIX and Windows path components from the user-supplied name.
    filename = (file.filename or "upload").replace("\\", "/").rsplit("/", 1)[-1]
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        await file.close()
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {suffix or 'unknown'}",
        )

    try:
        with TemporaryDirectory(prefix="invoice-upload-") as temporary_directory:
            workdir = Path(temporary_directory)
            input_path = workdir / f"upload{suffix}"

            total_bytes = 0
            with input_path.open("wb") as destination:
                while True:
                    chunk = await file.read(UPLOAD_CHUNK_BYTES)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > MAX_UPLOAD_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail=f"File exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit.",
                        )
                    destination.write(chunk)

            if total_bytes == 0:
                raise HTTPException(status_code=422, detail="The uploaded file is empty.")

            try:
                pages = await run_in_threadpool(
                    process_document,
                    input_path,
                    suffix,
                    first_page_only,
                    workdir,
                    request.app.state.extractor,
                )
            except UploadTooLargeError as exc:
                raise HTTPException(status_code=413, detail=str(exc)) from exc
            except UploadValidationError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

            return {"file": filename, "pages": pages}

    finally:
        await file.close()


# ---------------------------------------------------------------------------
# XLSX export endpoint
# ---------------------------------------------------------------------------

@app.post("/export/xlsx")
async def export_xlsx(payload: ExportRequest) -> Response:
    """Build a downloadable workbook from the current edited ledger rows."""
    data = build_xlsx([row.model_dump() for row in payload.rows])
    return Response(
        content=data,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": 'attachment; filename="invoices.xlsx"'},
    )
