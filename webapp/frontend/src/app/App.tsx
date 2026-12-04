import { useEffect, useRef, useState } from "react";

import { LanguageSwitch } from "../components/LanguageSwitch";
import { LedgerTable } from "../features/ledger/LedgerTable";
import { ReviewWorkbench } from "../features/review/ReviewWorkbench";
import { UploadPanel } from "../features/upload/UploadPanel";
import { useExtractionQueue } from "../features/upload/useExtractionQueue";
import type { Dictionary } from "../i18n";
import { useHealth, type HealthState } from "./useHealth";
import { useLocale } from "./useLocale";

function healthLabel(state: HealthState, t: Dictionary): string {
  if (state.status === "checking") {
    return t.status.checking;
  }
  if (state.status === "unavailable") {
    return t.status.unavailable;
  }
  if (state.modelStatus === "loading") {
    return t.status.loading;
  }
  if (state.modelStatus === "error") {
    return t.status.error;
  }
  return t.status.ready;
}

function healthTone(state: HealthState): string {
  if (state.status === "checking") {
    return "bg-ink-muted";
  }
  if (state.status === "unavailable") {
    return "bg-danger";
  }
  if (state.modelStatus === "loading") {
    return "bg-field-date";
  }
  if (state.modelStatus === "error") {
    return "bg-danger";
  }
  return "bg-success";
}

export function App() {
  const { locale, setLocale, t } = useLocale();
  const { health, refresh } = useHealth();
  const queue = useExtractionQueue({ refreshHealth: refresh });
  const [reviewKey, setReviewKey] = useState<string | null>(null);
  const returnFocusRef = useRef<string | null>(null);

  const reviewRow = reviewKey
    ? queue.rows.find((row) => row.key === reviewKey) ?? null
    : null;

  useEffect(() => {
    if (reviewKey && !queue.rows.some((row) => row.key === reviewKey)) {
      setReviewKey(null);
    }
  }, [queue.rows, reviewKey]);

  useEffect(() => {
    if (reviewRow || !returnFocusRef.current) {
      return;
    }

    const rowKey = returnFocusRef.current;
    returnFocusRef.current = null;
    const row = Array.from(
      document.querySelectorAll<HTMLElement>("[data-row-key]"),
    ).find((candidate) => candidate.dataset.rowKey === rowKey);
    row?.querySelector<HTMLButtonElement>("[data-review-trigger]")?.focus();
  }, [reviewRow]);

  const openReview = (rowKey: string) => {
    setReviewKey(rowKey);
    window.scrollTo(0, 0);
  };

  const closeReview = () => {
    returnFocusRef.current = reviewKey;
    setReviewKey(null);
    window.scrollTo(0, 0);
  };

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="border-b border-rule bg-paper-raised">
        <div className="mx-auto flex min-h-16 max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="min-w-0">
            <p className="font-display text-2xl leading-none tracking-tight">
              {t.app.name}
            </p>
            <p className="mt-1 text-[11px] uppercase tracking-[0.18em] text-ink-muted">
              {t.app.tagline}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <div
              role="status"
              aria-live="polite"
              aria-label={t.a11y.serviceStatus}
              className="flex items-center gap-2 text-xs text-ink-muted"
            >
              <span
                aria-hidden="true"
                className={`h-2 w-2 rounded-full ${healthTone(health)}`}
              />
              <span>{healthLabel(health, t)}</span>
            </div>

            <LanguageSwitch
              locale={locale}
              onChange={setLocale}
              label={t.a11y.languageSwitch}
              labels={{
                fr: t.language.frenchShort,
                en: t.language.englishShort,
              }}
              names={{
                fr: t.language.french,
                en: t.language.english,
              }}
            />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-5 sm:px-6 sm:py-6">
        {reviewRow ? (
          <ReviewWorkbench
            row={reviewRow}
            rows={queue.rows}
            locale={locale}
            t={t}
            onBack={closeReview}
            onSelectRow={setReviewKey}
            onFieldChange={queue.updateField}
            onFieldBlur={queue.normalizeField}
            onFieldReset={queue.resetField}
            onResetRow={queue.resetRow}
            onValidated={(validated) =>
              queue.setRowValidated(reviewRow.key, validated)
            }
          />
        ) : (
          <>
            <UploadPanel
              files={queue.files}
              rejections={queue.rejections}
              isProcessing={queue.isProcessing}
              blocked={queue.blocked}
              locale={locale}
              t={t}
              onAddFiles={queue.addFiles}
              onDismissRejections={queue.dismissRejections}
              onRetryFile={queue.retryFile}
              onRemoveFile={queue.removeFile}
              onRetryBlocked={queue.retryBlocked}
            />

            <LedgerTable
              files={queue.files}
              rows={queue.rows}
              t={t}
              onFieldChange={queue.updateField}
              onFieldBlur={queue.normalizeField}
              onResetRow={queue.resetRow}
              onOpenRow={openReview}
            />
          </>
        )}
      </main>
    </div>
  );
}
