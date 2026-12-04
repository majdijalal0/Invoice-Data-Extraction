/**
 * Types mirror the actual FastAPI contract in `api.py`.
 *
 * `GET /health` returns `HealthResponse`.
 * `POST /extract` returns `ExtractResponse`.
 * `PageResult` mirrors `extract_page()` exactly; do not add fields here that
 * the API does not return.
 */

export const FIELD_NAMES = ["company", "date", "address", "total"] as const;

export type FieldName = (typeof FIELD_NAMES)[number];

export type ExtractedFields = Record<FieldName, string | null>;

/** LayoutLM-normalized 0–1000 coordinates: [x0, y0, x1, y1]. */
export type BoundingBox = [number, number, number, number];

export type FieldBoxes = Record<FieldName, BoundingBox[]>;

export type PageImageSize = [number, number];

export interface PageResult {
  page: number;
  /** PNG data URL of the exact page image sent through OCR, or null on render failure. */
  image: string | null;
  /** Intrinsic pixel dimensions of `image`, or null when no image is available. */
  image_size: PageImageSize | null;
  fields: ExtractedFields;
  boxes: FieldBoxes;
  /** Backend review signal: an error string, "missing: ..." or "". */
  review: string;
  error: string | null;
  seconds: number;
}

export interface ExtractResponse {
  file: string;
  pages: PageResult[];
}

export type ModelStatus = "loading" | "ready" | "error";

export interface HealthResponse {
  status: "ok";
  model_status: ModelStatus;
  fields: FieldName[];
  error: string | null;
}

/** FastAPI error bodies use either a string detail or `{code, message}`. */
export interface ApiErrorDetail {
  code: string;
  message: string;
}

export interface ApiErrorBody {
  detail: string | ApiErrorDetail;
}

/**
 * One edited ledger page sent to `POST /export/xlsx`.
 *
 * `currency` stays null until the extraction contract supplies a real value;
 * the workbook keeps the column but must not invent a currency.
 */
export interface XlsxExportRow {
  file: string;
  page: number;
  company: string | null;
  date: string | null;
  address: string | null;
  total: string | null;
  currency: string | null;
  review: string | null;
}

export interface XlsxExportRequest {
  rows: XlsxExportRow[];
}
