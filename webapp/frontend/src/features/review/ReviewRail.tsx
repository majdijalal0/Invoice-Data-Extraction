import { interpolate, type Dictionary } from "../../i18n";
import { FIELD_NAMES, type FieldName } from "../../types/api";
import type { LedgerRow } from "../../types/domain";
import { CheckIcon } from "../../components/CheckIcon";
import { isRowEdited, missingFields, rowStatus } from "../ledger/ledgerState";
import { statusLabel, statusStyles } from "../ledger/status";
import { FIELD_COLORS, usableBoxes } from "./boxes";

interface FieldEditorProps {
  row: LedgerRow;
  field: FieldName;
  t: Dictionary;
  active: boolean;
  onActiveField: (field: FieldName | null) => void;
  onFieldChange: (rowKey: string, field: FieldName, value: string) => void;
  onFieldBlur: (rowKey: string, field: FieldName) => void;
  onFieldReset: (rowKey: string, field: FieldName) => void;
}

function FieldEditor({
  row,
  field,
  t,
  active,
  onActiveField,
  onFieldChange,
  onFieldBlur,
  onFieldReset,
}: FieldEditorProps) {
  const inputId = `review-field-${row.key}-${field}`;
  const originalId = `${inputId}-original`;
  const regionId = `${inputId}-regions`;
  const original = row.original[field] ?? "";
  const value = row.edited[field];
  const dirty = value !== original;
  const empty = value.trim() === "";
  const regionCount = usableBoxes(row.boxes[field]).length;
  const regionLabel =
    regionCount > 0
      ? interpolate(
          regionCount === 1 ? t.review.boxCountOne : t.review.boxCount,
          { count: regionCount },
        )
      : t.review.noSource;
  const placeholder =
    field === "date"
      ? t.review.datePlaceholder
      : field === "total"
        ? t.review.totalPlaceholder
        : undefined;

  return (
    <div
      data-review-field={field}
      data-active={active ? "true" : "false"}
      onPointerEnter={() => onActiveField(field)}
      onPointerLeave={() => onActiveField(null)}
      className={`px-3 py-2 transition-colors duration-[var(--transition-fast)] ${
        active ? "bg-paper-sunken/60" : ""
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
        <label
          htmlFor={inputId}
          className="inline-flex items-center gap-1.5 text-[10.5px] font-medium uppercase tracking-[0.12em] text-ink"
        >
          <span
            aria-hidden="true"
            className="h-2 w-2 border"
            style={{ borderColor: FIELD_COLORS[field] }}
          />
          {t.fields[field]}
        </label>

        <span className="flex items-center gap-2">
          {empty && (
            <span className="text-[9.5px] font-medium uppercase tracking-[0.1em] text-ink">
              {t.review.missingField}
            </span>
          )}
          <span
            id={regionId}
            className="text-[10px] leading-4 text-ink-muted"
          >
            {regionLabel}
          </span>
        </span>
      </div>

      <input
        id={inputId}
        type="text"
        value={value}
        onChange={(event) =>
          onFieldChange(row.key, field, event.target.value)
        }
        onFocus={() => onActiveField(field)}
        onBlur={() => {
          onFieldBlur(row.key, field);
          onActiveField(null);
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            event.preventDefault();
            onFieldBlur(row.key, field);
          }
        }}
        placeholder={placeholder}
        aria-describedby={`${originalId} ${regionId}`}
        autoComplete="off"
        spellCheck={false}
        inputMode={field === "total" ? "decimal" : undefined}
        className={`mt-0.5 w-full border px-2 py-1 font-mono text-[13px] leading-5 text-ink placeholder:text-ink-muted/55 focus:border-rule-strong focus:bg-paper-raised ${
          empty
            ? "border-warning-rule/70 bg-warning-surface/40"
            : "border-rule bg-paper-raised"
        }`}
      />

      <div className="mt-0.5 flex items-baseline justify-between gap-2">
        <p
          id={originalId}
          title={original || undefined}
          className="min-w-0 truncate text-[10px] leading-4 text-ink-muted"
        >
          <span className="uppercase tracking-[0.1em]">
            {t.review.extracted}
          </span>{" "}
          <span className={original ? "font-mono" : "italic"}>
            {original || t.review.emptyOriginal}
          </span>
        </p>

        {dirty && (
          <button
            type="button"
            onClick={() => onFieldReset(row.key, field)}
            aria-label={interpolate(t.review.resetFieldLabel, {
              field: t.fields[field],
            })}
            className="shrink-0 rounded-sm text-[10px] leading-4 text-ink-muted underline decoration-rule underline-offset-2 hover:text-accent"
          >
            {t.review.reset}
          </button>
        )}
      </div>
    </div>
  );
}

interface ReviewRailProps {
  row: LedgerRow;
  t: Dictionary;
  activeField: FieldName | null;
  onActiveField: (field: FieldName | null) => void;
  onFieldChange: (rowKey: string, field: FieldName, value: string) => void;
  onFieldBlur: (rowKey: string, field: FieldName) => void;
  onFieldReset: (rowKey: string, field: FieldName) => void;
  onResetRow: (rowKey: string) => void;
  onValidated: (validated: boolean) => void;
  previousRow: LedgerRow | null;
  nextRow: LedgerRow | null;
  position: string;
  onSelectRow: (rowKey: string) => void;
}

export function ReviewRail({
  row,
  t,
  activeField,
  onActiveField,
  onFieldChange,
  onFieldBlur,
  onFieldReset,
  onResetRow,
  onValidated,
  previousRow,
  nextRow,
  position,
  onSelectRow,
}: ReviewRailProps) {
  const status = rowStatus(row);
  const style = statusStyles[status];
  const missing = missingFields(row);
  const dirty = isRowEdited(row);

  return (
    <aside
      aria-label={t.a11y.reviewFields}
      className="flex min-h-0 flex-col border border-rule bg-paper-raised lg:h-full"
    >
      <div className="shrink-0 border-b border-rule px-3 py-2">
        <p className="text-[9.5px] uppercase tracking-[0.16em] text-ink-muted">
          {t.review.automaticStatus}
        </p>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1">
          <span
            className={`inline-flex items-center gap-1.5 text-[11.5px] font-medium ${style.text}`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 rounded-full ${style.dot}`}
            />
            {statusLabel(status, t)}
          </span>
        </div>

        {missing.length > 0 && (
          <p className="mt-1 text-[10.5px] leading-4 text-ink-muted">
            {interpolate(t.ledger.missing, {
              fields: missing.map((field) => t.fields[field]).join(", "),
            })}
          </p>
        )}
      </div>

      <div
        role="group"
        aria-label={t.a11y.reviewNavigation}
        className="flex shrink-0 items-center justify-between gap-2 border-b border-rule px-2 py-1.5"
      >
        <button
          type="button"
          onClick={() => previousRow && onSelectRow(previousRow.key)}
          disabled={!previousRow}
          aria-label={t.review.previousLabel}
          className="min-h-7 border border-transparent px-1.5 text-[10.5px] text-ink hover:border-rule hover:bg-paper disabled:cursor-not-allowed disabled:text-ink-muted disabled:opacity-35"
        >
          <span aria-hidden="true">←</span> {t.review.previous}
        </button>

        <span
          aria-live="polite"
          className="font-mono text-[10.5px] tabular-nums text-ink-muted"
        >
          {position}
        </span>

        <button
          type="button"
          onClick={() => nextRow && onSelectRow(nextRow.key)}
          disabled={!nextRow}
          aria-label={t.review.nextLabel}
          className="min-h-7 border border-transparent px-1.5 text-[10.5px] text-ink hover:border-rule hover:bg-paper disabled:cursor-not-allowed disabled:text-ink-muted disabled:opacity-35"
        >
          {t.review.next} <span aria-hidden="true">→</span>
        </button>
      </div>

      <div className="min-h-0 flex-1 lg:overflow-y-auto">
        <div className="divide-y divide-rule">
          {FIELD_NAMES.map((field) => (
            <FieldEditor
              key={field}
              row={row}
              field={field}
              t={t}
              active={activeField === field}
              onActiveField={onActiveField}
              onFieldChange={onFieldChange}
              onFieldBlur={onFieldBlur}
              onFieldReset={onFieldReset}
            />
          ))}
        </div>

        {row.error && (
          <div className="border-t border-rule bg-warning-surface/60 px-3 py-2">
            <p className="text-[11px] font-medium leading-4 text-danger">
              {t.ledger.pageError}
            </p>
            <details className="mt-1 text-[10.5px] leading-4">
              <summary className="cursor-pointer text-ink-muted">
                {t.ledger.technicalDetail}
              </summary>
              <p className="mt-1 break-words font-mono text-[10px] leading-4 text-ink-muted">
                {row.error}
              </p>
            </details>
          </div>
        )}
      </div>

      <div className="shrink-0 border-t border-rule bg-paper px-3 py-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-[9.5px] uppercase tracking-[0.16em] text-ink-muted">
            {t.review.validation}
          </p>
          {row.validated && (
            <span className="inline-flex items-center gap-1 text-[10px] font-medium uppercase tracking-[0.1em] text-success">
              <CheckIcon />
              {t.review.validated}
            </span>
          )}
        </div>

        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => onValidated(!row.validated)}
            disabled={Boolean(row.error)}
            className={`min-h-8 px-2.5 text-[10.5px] font-medium uppercase tracking-[0.1em] transition-colors duration-[var(--transition-fast)] disabled:cursor-not-allowed disabled:opacity-35 ${
              row.validated
                ? "border border-rule bg-paper-raised text-ink-muted hover:border-accent hover:text-accent"
                : "border border-ink bg-ink text-ink-inverse hover:border-accent hover:bg-accent"
            }`}
          >
            {row.validated ? t.review.clearValidation : t.review.validate}
          </button>

          {dirty && (
            <button
              type="button"
              onClick={() => onResetRow(row.key)}
              aria-label={interpolate(t.ledger.resetLabel, {
                name: row.filename,
                page: row.page,
              })}
              className="min-h-8 border border-transparent px-1.5 text-[10.5px] text-ink-muted underline decoration-rule underline-offset-2 hover:text-accent"
            >
              {t.ledger.reset}
            </button>
          )}
        </div>

        <p className="mt-1 text-[10px] leading-4 text-ink-muted">
          {t.review.validationHint}
        </p>
        <p className="mt-1 flex flex-wrap items-center gap-1 font-mono text-[9.5px] text-ink-muted">
          <kbd className="border border-rule bg-paper-raised px-1 leading-4">
            ←
          </kbd>
          <kbd className="border border-rule bg-paper-raised px-1 leading-4">
            →
          </kbd>
          <span>{t.review.keyboardNav}</span>
          <span aria-hidden="true">·</span>
          <kbd className="border border-rule bg-paper-raised px-1 leading-4">
            {t.review.enterKey}
          </kbd>
          <span>{t.review.keyboardValidate}</span>
        </p>

        <p className="sr-only" aria-live="polite">
          {row.validated ? t.review.validatedAnnounce : ""}
        </p>
      </div>
    </aside>
  );
}
