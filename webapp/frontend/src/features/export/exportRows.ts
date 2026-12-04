import { normalizeDate, normalizeTotal } from "../../lib/format";
import { FIELD_NAMES } from "../../types/api";
import type { FieldName, XlsxExportRow } from "../../types/api";
import type { LedgerRow } from "../../types/domain";

function blankToNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === "" ? null : trimmed;
}

function isValidDate(value: string): boolean {
  const match = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(value);
  if (!match) {
    return false;
  }

  const day = Number(match[1]);
  const month = Number(match[2]);
  const year = Number(match[3]);
  const parsed = new Date(year, month - 1, day);

  return (
    parsed.getFullYear() === year &&
    parsed.getMonth() === month - 1 &&
    parsed.getDate() === day
  );
}

function isValidTotal(value: string): boolean {
  return /^-?\d+\.\d{2}$/.test(value) && Number.isFinite(Number(value));
}

/**
 * Map the current edited rows to the API's export payload.
 *
 * The workbook review column follows the API/CLI convention (`missing: ...`)
 * rather than localized UI copy; it is a data signal, not interface text.
 * Currency stays null because the extraction contract does not return one.
 */
export function buildExportRows(rows: LedgerRow[]): XlsxExportRow[] {
  return rows.map((row) => {
    const date = normalizeDate(row.edited.date).trim();
    const total = normalizeTotal(row.edited.total).trim();

    const values: Record<FieldName, string> = {
      company: row.edited.company.trim(),
      date,
      address: row.edited.address.trim(),
      total,
    };
    const missing = FIELD_NAMES.filter((field) => values[field] === "");

    const issues: string[] = [];
    if (row.error) {
      issues.push(row.error);
    }
    if (missing.length > 0) {
      issues.push(`missing: ${missing.join(", ")}`);
    }
    if (date !== "" && !isValidDate(date)) {
      issues.push("invalid date");
    }
    if (total !== "" && !isValidTotal(total)) {
      issues.push("invalid total");
    }

    return {
      file: row.filename,
      page: row.page,
      company: blankToNull(values.company),
      date: blankToNull(date),
      address: blankToNull(values.address),
      total: blankToNull(total),
      currency: null,
      review: issues.length > 0 ? issues.join("; ") : null,
    };
  });
}
