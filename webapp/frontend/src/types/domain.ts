import type {
  ExtractedFields,
  FieldBoxes,
  FieldName,
  PageImageSize,
} from "./api";

export type QueueStatus = "queued" | "processing" | "done" | "error";

export type FileRejectionCode = "unsupported_type" | "too_large" | "empty";

export type ExtractionFailureCode =
  | "network"
  | "model_loading"
  | "model_unavailable"
  | "unsupported_type"
  | "too_large"
  | "invalid_document"
  | "unknown";

export type BlockedReason = "network" | "model_loading" | "model_unavailable";

export interface QueuedFile {
  /** Stable internal id; filenames are not unique and must never be used as keys. */
  id: string;
  file: File;
  name: string;
  size: number;
  status: QueueStatus;
  elapsedMs: number | null;
  failureCode: ExtractionFailureCode | null;
  failureDetail: string | null;
}

export interface RejectedFile {
  id: string;
  name: string;
  code: FileRejectionCode;
}

/** Edited values are always strings so controlled inputs stay simple. */
export type EditedFields = Record<FieldName, string>;

export interface LedgerRow {
  /** Unique row key: one extracted page per row. */
  key: string;
  fileId: string;
  filename: string;
  page: number;
  image: string | null;
  imageSize: PageImageSize | null;
  /** LayoutLM-normalized 0–1000 boxes exactly as returned by the API. */
  boxes: FieldBoxes;
  original: ExtractedFields;
  edited: EditedFields;
  review: string;
  error: string | null;
  seconds: number;
  /** Explicit reviewer decision, separate from the automatic review signal. */
  validated: boolean;
}

export type RowStatus = "error" | "missing" | "edited" | "complete";

export function editedFieldsFrom(fields: ExtractedFields): EditedFields {
  return {
    company: fields.company ?? "",
    date: fields.date ?? "",
    address: fields.address ?? "",
    total: fields.total ?? "",
  };
}
