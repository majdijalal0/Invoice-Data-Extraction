import type { MouseEvent as ReactMouseEvent } from "react";

import { CheckIcon } from "../../components/CheckIcon";
import { interpolate, type Dictionary } from "../../i18n";
import { FIELD_NAMES, type FieldName } from "../../types/api";
import type { LedgerRow, QueuedFile } from "../../types/domain";
import { ExportAction } from "../export/ExportAction";
import { isRowEdited, missingFields, rowStatus } from "./ledgerState";
import { LedgerSummary } from "./LedgerSummary";
import { statusLabel, statusStyles } from "./status";

interface LedgerTableProps {
  files: QueuedFile[];
  rows: LedgerRow[];
  t: Dictionary;
  onFieldChange: (rowKey: string, field: FieldName, value: string) => void;
  onFieldBlur: (rowKey: string, field: FieldName) => void;
  onResetRow: (rowKey: string) => void;
  onOpenRow: (rowKey: string) => void;
}

interface FieldCellProps {
  row: LedgerRow;
  field: FieldName;
  t: Dictionary;
  onFieldChange: (rowKey: string, field: FieldName, value: string) => void;
  onFieldBlur: (rowKey: string, field: FieldName) => void;
}

function FieldCell({
  row,
  field,
  t,
  onFieldChange,
  onFieldBlur,
}: FieldCellProps) {
  const numeric = field === "total";

  return (
    <td className="px-1.5 py-1 align-middle">
      <input
        type="text"
        value={row.edited[field]}
        onChange={(event) => onFieldChange(row.key, field, event.target.value)}
        onBlur={() => onFieldBlur(row.key, field)}
        aria-label={interpolate(t.ledger.fieldLabel, {
          field: t.fields[field],
          name: row.filename,
          page: row.page,
        })}
        placeholder={t.ledger.missingValue}
        title={row.edited[field] || undefined}
        inputMode={numeric ? "decimal" : undefined}
        className={`w-full min-w-0 border border-transparent bg-transparent px-1.5 py-1 font-mono text-[12.5px] leading-5 text-ink placeholder:text-ink-muted/60 hover:border-rule focus:border-rule-strong focus:bg-paper ${
          numeric ? "text-right tabular-nums" : ""
        }`}
      />
    </td>
  );
}

interface LedgerRowViewProps {
  row: LedgerRow;
  t: Dictionary;
  onFieldChange: (rowKey: string, field: FieldName, value: string) => void;
  onFieldBlur: (rowKey: string, field: FieldName) => void;
  onResetRow: (rowKey: string) => void;
  onOpenRow: (rowKey: string) => void;
}

function LedgerRowView({
  row,
  t,
  onFieldChange,
  onFieldBlur,
  onResetRow,
  onOpenRow,
}: LedgerRowViewProps) {
  const missing = missingFields(row);
  const status = rowStatus(row);
  const dirty = isRowEdited(row);
  const style = statusStyles[status];

  const rowTone =
    status === "error"
      ? "bg-danger/5"
      : missing.length > 0
        ? "bg-warning-surface/70"
        : "";

  const openFromRow = (event: ReactMouseEvent<HTMLTableRowElement>) => {
    const target = event.target;
    if (
      target instanceof Element &&
      target.closest("input, button, a, select, textarea, summary, label")
    ) {
      return;
    }
    onOpenRow(row.key);
  };

  return (
    <tr
      data-row-key={row.key}
      data-validated={row.validated ? "true" : "false"}
      onClick={openFromRow}
      className={`cursor-pointer transition-colors duration-[var(--transition-fast)] hover:bg-paper-sunken/50 ${rowTone}`}
    >
      <td className="px-2 py-1.5 align-middle">
        {row.image ? (
          <img
            src={row.image}
            alt={interpolate(t.ledger.thumbnailAlt, {
              page: row.page,
              name: row.filename,
            })}
            loading="lazy"
            className="h-12 w-9 border border-rule bg-paper object-cover object-top"
          />
        ) : (
          <div className="flex h-12 w-9 items-center justify-center border border-rule bg-paper text-ink-muted">
            <span aria-hidden="true">—</span>
            <span className="sr-only">{t.ledger.noImage}</span>
          </div>
        )}
      </td>

      <td className="px-2 py-1.5 align-middle">
        <button
          type="button"
          onClick={() => onOpenRow(row.key)}
          title={row.filename}
          aria-label={interpolate(t.review.openLabel, {
            name: row.filename,
            page: row.page,
          })}
          className="block max-w-[180px] truncate text-left text-[12.5px] leading-5 decoration-rule underline-offset-2 hover:text-accent hover:underline"
        >
          {row.filename}
        </button>
      </td>

      <td className="px-2 py-1.5 text-right align-middle font-mono text-[12px] tabular-nums text-ink-muted">
        {row.page}
      </td>

      {FIELD_NAMES.map((field) => (
        <FieldCell
          key={field}
          row={row}
          field={field}
          t={t}
          onFieldChange={onFieldChange}
          onFieldBlur={onFieldBlur}
        />
      ))}

      <td className="px-2 py-1.5 align-middle">
        <div className="flex flex-col items-start gap-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span
              className={`inline-flex items-center gap-1.5 text-[11px] font-medium ${style.text}`}
            >
              <span
                aria-hidden="true"
                className={`h-1.5 w-1.5 rounded-full ${style.dot}`}
              />
              {statusLabel(status, t)}
            </span>

            {row.validated && (
              <span className="inline-flex items-center gap-1 text-[10px] font-medium uppercase tracking-[0.08em] text-success">
                <CheckIcon />
                {t.review.validated}
              </span>
            )}
          </div>

          {missing.length > 0 && (
            <span className="text-[11px] leading-4 text-ink-muted">
              {interpolate(t.ledger.missing, {
                fields: missing.map((field) => t.fields[field]).join(", "),
              })}
            </span>
          )}

          {row.error && (
            <details className="text-[11px] leading-4">
              <summary className="cursor-pointer text-danger">
                {t.ledger.pageError}
              </summary>
              <p className="mt-1 max-w-[220px] break-words font-mono text-[10px] leading-4 text-ink-muted">
                <span className="sr-only">{t.ledger.technicalDetail}: </span>
                {row.error}
              </p>
            </details>
          )}

          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <button
              type="button"
              onClick={() => onOpenRow(row.key)}
              aria-label={interpolate(t.review.openLabel, {
                name: row.filename,
                page: row.page,
              })}
              data-review-trigger
              className="rounded-sm text-[11px] leading-4 text-ink-muted underline decoration-rule underline-offset-2 hover:text-accent"
            >
              {t.review.open} <span aria-hidden="true">→</span>
            </button>

            {dirty && (
              <button
                type="button"
                onClick={() => onResetRow(row.key)}
                aria-label={interpolate(t.ledger.resetLabel, {
                  name: row.filename,
                  page: row.page,
                })}
                className="rounded-sm text-[11px] leading-4 text-ink-muted underline decoration-rule underline-offset-2 hover:text-accent"
              >
                {t.ledger.reset}
              </button>
            )}
          </div>
        </div>
      </td>
    </tr>
  );
}

export function LedgerTable({
  files,
  rows,
  t,
  onFieldChange,
  onFieldBlur,
  onResetRow,
  onOpenRow,
}: LedgerTableProps) {
  return (
    <section aria-labelledby="ledger-title" className="mt-6">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2 border-b border-rule-strong pb-2">
        <div>
          <p className="text-[11px] uppercase tracking-[0.18em] text-ink-muted">
            {t.ledger.eyebrow}
          </p>
          <h2
            id="ledger-title"
            className="mt-0.5 font-display text-2xl leading-tight tracking-tight"
          >
            {t.ledger.title}
          </h2>
        </div>
        <div className="flex flex-wrap items-end gap-x-5 gap-y-2">
          <LedgerSummary files={files} rows={rows} t={t} />
          {rows.length > 0 && <ExportAction rows={rows} t={t} />}
        </div>
      </div>

      {rows.length === 0 ? (
        <div className="border-x border-b border-rule bg-paper-raised px-6 py-9 text-center">
          <p className="font-display text-lg">{t.ledger.empty}</p>
          <p className="mt-1 text-[12px] text-ink-muted">{t.ledger.emptyHint}</p>
        </div>
      ) : (
        <div className="overflow-x-auto border-x border-b border-rule bg-paper-raised">
          <table className="w-full min-w-[1040px] border-collapse text-left">
            <caption className="sr-only">{t.a11y.ledgerTable}</caption>
            <thead>
              <tr className="border-b border-rule bg-paper-sunken/70 text-[10px] uppercase tracking-[0.14em] text-ink-muted">
                <th scope="col" className="w-14 px-2 py-2 font-medium">
                  {t.ledger.columns.thumbnail}
                </th>
                <th scope="col" className="w-[190px] px-2 py-2 font-medium">
                  {t.ledger.columns.file}
                </th>
                <th
                  scope="col"
                  className="w-12 px-2 py-2 text-right font-medium"
                >
                  {t.ledger.columns.page}
                </th>
                <th scope="col" className="w-[160px] px-2 py-2 font-medium">
                  {t.ledger.columns.company}
                </th>
                <th scope="col" className="w-[112px] px-2 py-2 font-medium">
                  {t.ledger.columns.date}
                </th>
                <th scope="col" className="w-[220px] px-2 py-2 font-medium">
                  {t.ledger.columns.address}
                </th>
                <th
                  scope="col"
                  className="w-[112px] px-2 py-2 text-right font-medium"
                >
                  {t.ledger.columns.total}
                </th>
                <th scope="col" className="w-[190px] px-2 py-2 font-medium">
                  {t.ledger.columns.review}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rule">
              {rows.map((row) => (
                <LedgerRowView
                  key={row.key}
                  row={row}
                  t={t}
                  onFieldChange={onFieldChange}
                  onFieldBlur={onFieldBlur}
                  onResetRow={onResetRow}
                  onOpenRow={onOpenRow}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
