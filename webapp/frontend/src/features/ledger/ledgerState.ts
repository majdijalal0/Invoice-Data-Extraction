import { FIELD_NAMES, type FieldName } from "../../types/api";
import type { LedgerRow, RowStatus } from "../../types/domain";

/**
 * The backend `review` signal is `""`, `missing: company, total`, or an error
 * string. Only the missing form names fields.
 */
function backendMissingFields(row: LedgerRow): FieldName[] {
  const match = /^missing:\s*(.+)$/.exec(row.review.trim());
  if (!match) {
    return [];
  }

  const named = match[1].split(",").map((value) => value.trim());
  return FIELD_NAMES.filter((field) => named.includes(field));
}

/**
 * Current empty values are authoritative, because the reviewer can fill or
 * clear a field. Backend-flagged fields stay first so the original extraction
 * signal remains visible.
 */
export function missingFields(row: LedgerRow): FieldName[] {
  const empty = FIELD_NAMES.filter((field) => row.edited[field].trim() === "");
  const flagged = backendMissingFields(row).filter((field) =>
    empty.includes(field),
  );

  return [...flagged, ...empty.filter((field) => !flagged.includes(field))];
}

export function isRowEdited(row: LedgerRow): boolean {
  return FIELD_NAMES.some(
    (field) => row.edited[field] !== (row.original[field] ?? ""),
  );
}

export function rowStatus(row: LedgerRow): RowStatus {
  if (row.error) {
    return "error";
  }
  if (missingFields(row).length > 0) {
    return "missing";
  }
  return isRowEdited(row) ? "edited" : "complete";
}
