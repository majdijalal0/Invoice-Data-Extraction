import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import { interpolate, type Dictionary } from "../../i18n";
import { formatDuration } from "../../lib/format";
import type { FieldName } from "../../types/api";
import type { LedgerRow } from "../../types/domain";
import { InvoiceCanvas } from "./InvoiceCanvas";
import { ReviewRail } from "./ReviewRail";

interface ReviewWorkbenchProps {
  row: LedgerRow;
  rows: LedgerRow[];
  locale: string;
  t: Dictionary;
  onBack: () => void;
  onSelectRow: (rowKey: string) => void;
  onFieldChange: (rowKey: string, field: FieldName, value: string) => void;
  onFieldBlur: (rowKey: string, field: FieldName) => void;
  onFieldReset: (rowKey: string, field: FieldName) => void;
  onResetRow: (rowKey: string) => void;
  onValidated: (validated: boolean) => void;
}

function isTextEntry(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    Boolean(
      target.closest(
        "input, textarea, select, [contenteditable='true']",
      ),
    )
  );
}

function isInteractive(target: EventTarget | null): boolean {
  return (
    target instanceof Element &&
    Boolean(
      target.closest(
        "button, a, summary, input, textarea, select, [contenteditable='true']",
      ),
    )
  );
}

export function ReviewWorkbench({
  row,
  rows,
  locale,
  t,
  onBack,
  onSelectRow,
  onFieldChange,
  onFieldBlur,
  onFieldReset,
  onResetRow,
  onValidated,
}: ReviewWorkbenchProps) {
  const [activeField, setActiveField] = useState<FieldName | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const index = rows.findIndex((candidate) => candidate.key === row.key);
  const previousRow = index > 0 ? rows[index - 1] : null;
  const nextRow =
    index >= 0 && index < rows.length - 1 ? rows[index + 1] : null;

  useEffect(() => {
    setActiveField(null);
  }, [row.key]);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLElement>) => {
    if (
      event.defaultPrevented ||
      event.repeat ||
      event.altKey ||
      event.ctrlKey ||
      event.metaKey ||
      isTextEntry(event.target)
    ) {
      return;
    }

    if (event.key === "ArrowLeft" && previousRow) {
      event.preventDefault();
      onSelectRow(previousRow.key);
      return;
    }

    if (event.key === "ArrowRight" && nextRow) {
      event.preventDefault();
      onSelectRow(nextRow.key);
      return;
    }

    if (
      event.key === "Enter" &&
      !isInteractive(event.target) &&
      !row.error &&
      !row.validated
    ) {
      event.preventDefault();
      onValidated(true);
    }
  };

  return (
    <section
      aria-label={t.a11y.reviewWorkspace}
      data-review-workbench
      onKeyDown={handleKeyDown}
    >
      <header className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2 border-b border-rule-strong pb-2">
        <div className="flex min-w-0 items-center gap-3">
          <button
            type="button"
            onClick={onBack}
            className="min-h-7 shrink-0 border border-transparent px-1.5 text-[11px] text-ink-muted hover:border-rule hover:bg-paper-raised hover:text-ink"
          >
            <span aria-hidden="true">←</span> {t.review.back}
          </button>

          <div className="min-w-0 border-l border-rule pl-3">
            <p className="text-[9.5px] uppercase tracking-[0.18em] text-ink-muted">
              {t.review.eyebrow}
            </p>
            <h2
              ref={headingRef}
              tabIndex={-1}
              title={row.filename}
              className="max-w-[60vw] truncate font-display text-[22px] leading-tight tracking-tight sm:max-w-[48vw] lg:max-w-[38vw]"
            >
              {row.filename}
            </h2>
          </div>
        </div>

        <p
          aria-live="polite"
          className="font-mono text-[10.5px] tabular-nums text-ink-muted"
        >
          {interpolate(t.review.pageMeta, {
            page: row.page,
            seconds: formatDuration(row.seconds * 1000, locale),
          })}
        </p>
      </header>

      <div className="mt-4 grid gap-4 lg:h-[calc(100dvh-11.5rem)] lg:min-h-[460px] lg:grid-cols-[minmax(0,1fr)_350px] xl:grid-cols-[minmax(0,1fr)_380px]">
        <InvoiceCanvas
          row={row}
          activeField={activeField}
          onActiveField={setActiveField}
          t={t}
        />

        <ReviewRail
          row={row}
          t={t}
          activeField={activeField}
          onActiveField={setActiveField}
          onFieldChange={onFieldChange}
          onFieldBlur={onFieldBlur}
          onFieldReset={onFieldReset}
          onResetRow={onResetRow}
          onValidated={onValidated}
          previousRow={previousRow}
          nextRow={nextRow}
          position={interpolate(t.review.position, {
            current: index + 1,
            total: rows.length,
          })}
          onSelectRow={onSelectRow}
        />
      </div>
    </section>
  );
}
