import {
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
} from "react";

import { interpolate, type Dictionary, type Locale } from "../../i18n";
import { formatDuration, formatFileSize } from "../../lib/format";
import { FILE_INPUT_ACCEPT } from "../../lib/files";
import type {
  BlockedReason,
  QueuedFile,
  RejectedFile,
} from "../../types/domain";

interface UploadPanelProps {
  files: QueuedFile[];
  rejections: RejectedFile[];
  isProcessing: boolean;
  blocked: BlockedReason | null;
  locale: Locale;
  t: Dictionary;
  onAddFiles: (files: File[]) => void;
  onDismissRejections: () => void;
  onRetryFile: (id: string) => void;
  onRemoveFile: (id: string) => void;
  onRetryBlocked: () => void;
}

const statusTone: Record<QueuedFile["status"], string> = {
  queued: "bg-ink-muted",
  processing: "bg-field-date",
  done: "bg-success",
  error: "bg-danger",
};

function statusLabel(item: QueuedFile, t: Dictionary): string {
  switch (item.status) {
    case "queued":
      return t.intake.statusQueued;
    case "processing":
      return t.intake.statusProcessing;
    case "done":
      return t.intake.statusDone;
    case "error":
      return t.intake.statusError;
  }
}

interface QueueRowProps {
  item: QueuedFile;
  locale: Locale;
  t: Dictionary;
  onRetryFile: (id: string) => void;
  onRemoveFile: (id: string) => void;
}

function QueueRow({
  item,
  locale,
  t,
  onRetryFile,
  onRemoveFile,
}: QueueRowProps) {
  const processing = item.status === "processing";

  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1.5 py-2">
      <span
        aria-hidden="true"
        className={`h-1.5 w-1.5 shrink-0 rounded-full ${statusTone[item.status]} ${
          processing ? "animate-pulse" : ""
        }`}
      />

      <div className="min-w-0 flex-1">
        <p className="truncate text-[13px] leading-5" title={item.name}>
          {item.name}
        </p>
        <p className="mt-0.5 text-[11px] leading-4 text-ink-muted">
          <span>{statusLabel(item, t)}</span>
          <span aria-hidden="true"> · </span>
          <span>{formatFileSize(item.size, locale)}</span>
          {item.elapsedMs !== null && (
            <>
              <span aria-hidden="true"> · </span>
              <span>
                {interpolate(t.intake.elapsed, {
                  seconds: formatDuration(item.elapsedMs, locale),
                })}
              </span>
            </>
          )}
          {item.status === "error" && item.failureCode && (
            <>
              <span aria-hidden="true"> · </span>
              <span className="text-danger">{t.failures[item.failureCode]}</span>
            </>
          )}
        </p>
        {item.status === "error" && item.failureDetail && (
          <p className="mt-0.5 break-words text-[11px] leading-4 text-ink-muted">
            {item.failureDetail}
          </p>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-1">
        {item.status === "error" && (
          <button
            type="button"
            onClick={() => onRetryFile(item.id)}
            className="min-h-8 rounded-sm px-2 text-[11px] font-medium uppercase tracking-[0.12em] text-accent hover:bg-accent-soft"
          >
            {t.intake.retry}
          </button>
        )}
        <button
          type="button"
          onClick={() => onRemoveFile(item.id)}
          disabled={processing}
          aria-label={interpolate(t.intake.removeLabel, { name: item.name })}
          className="min-h-8 rounded-sm px-2 text-[11px] uppercase tracking-[0.12em] text-ink-muted hover:bg-paper-sunken hover:text-ink disabled:opacity-40"
        >
          {t.intake.remove}
        </button>
      </div>
    </li>
  );
}

export function UploadPanel({
  files,
  rejections,
  isProcessing,
  blocked,
  locale,
  t,
  onAddFiles,
  onDismissRejections,
  onRetryFile,
  onRemoveFile,
  onRetryBlocked,
}: UploadPanelProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const dragDepth = useRef(0);
  const [dragActive, setDragActive] = useState(false);

  const openPicker = () => inputRef.current?.click();

  const handleSelection = (event: ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(event.target.files ?? []);
    if (selected.length > 0) {
      onAddFiles(selected);
    }
    // Allow choosing the same file again after a removal.
    event.target.value = "";
  };

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    dragDepth.current += 1;
    setDragActive(true);
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    event.dataTransfer.dropEffect = "copy";
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    dragDepth.current = Math.max(0, dragDepth.current - 1);
    if (dragDepth.current === 0) {
      setDragActive(false);
    }
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    dragDepth.current = 0;
    setDragActive(false);

    const dropped = Array.from(event.dataTransfer.files);
    if (dropped.length > 0) {
      onAddFiles(dropped);
    }
  };

  const checkingService =
    isProcessing && !files.some((file) => file.status === "processing");

  return (
    <section
      aria-labelledby="intake-title"
      className="border border-rule bg-paper-raised"
    >
      <div className="border-b border-rule px-4 py-4 sm:px-6">
        <p className="text-[11px] uppercase tracking-[0.18em] text-ink-muted">
          {t.intake.eyebrow}
        </p>
        <div className="mt-1 flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
          <h1
            id="intake-title"
            className="font-display text-3xl leading-tight tracking-tight"
          >
            {t.intake.title}
          </h1>
          <p className="max-w-xl text-[12px] leading-5 text-ink-muted">
            {t.intake.description}
          </p>
        </div>
      </div>

      <div className="px-4 py-4 sm:px-6">
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={FILE_INPUT_ACCEPT}
          onChange={handleSelection}
          className="hidden"
          tabIndex={-1}
        />

        {files.length === 0 ? (
          <div
            onDragEnter={handleDragEnter}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={`flex flex-col items-center justify-center gap-1.5 border border-dashed px-4 py-7 text-center transition-colors duration-[var(--transition-fast)] ${
              dragActive
                ? "border-accent bg-accent-soft/40"
                : "border-rule-strong bg-paper"
            }`}
          >
            <p className="font-display text-lg leading-tight">
              {dragActive ? t.intake.dropActive : t.intake.dropTitle}
            </p>
            <p className="text-[12px] text-ink-muted">{t.intake.dropHint}</p>
            <button
              type="button"
              onClick={openPicker}
              className="mt-2 min-h-9 border border-ink bg-ink px-3.5 text-[11px] font-medium uppercase tracking-[0.14em] text-ink-inverse transition-colors duration-[var(--transition-fast)] hover:border-accent hover:bg-accent"
            >
              {t.intake.browse}
            </button>
            <p className="mt-1 text-[11px] leading-4 text-ink-muted">
              {t.intake.formats}
            </p>
          </div>
        ) : (
          <div
            onDragEnter={handleDragEnter}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
            className={`flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border border-dashed px-3 py-2.5 transition-colors duration-[var(--transition-fast)] ${
              dragActive
                ? "border-accent bg-accent-soft/40"
                : "border-rule-strong bg-paper"
            }`}
          >
            <div className="min-w-0">
              <p className="font-display text-[15px] leading-tight">
                {dragActive ? t.intake.dropActive : t.intake.dropTitle}
              </p>
              <p className="mt-0.5 text-[11px] leading-4 text-ink-muted">
                {t.intake.formats}
              </p>
            </div>
            <button
              type="button"
              onClick={openPicker}
              className="min-h-8 shrink-0 border border-ink px-2.5 text-[11px] font-medium uppercase tracking-[0.12em] transition-colors duration-[var(--transition-fast)] hover:bg-ink hover:text-ink-inverse"
            >
              {t.intake.addMore}
            </button>
          </div>
        )}

        {blocked && (
          <div
            role="alert"
            className="mt-4 flex flex-wrap items-start justify-between gap-3 border border-warning-rule bg-warning-surface px-3 py-2.5"
          >
            <div className="min-w-0">
              <p className="text-[11px] font-medium uppercase tracking-[0.14em]">
                {t.blocked.title}
              </p>
              <p className="mt-0.5 text-[13px] leading-5">{t.blocked[blocked]}</p>
            </div>
            <button
              type="button"
              onClick={onRetryBlocked}
              className="min-h-8 shrink-0 border border-ink px-2.5 text-[11px] font-medium uppercase tracking-[0.12em] hover:bg-ink hover:text-ink-inverse"
            >
              {t.blocked.retry}
            </button>
          </div>
        )}

        {rejections.length > 0 && (
          <div
            role="alert"
            className="mt-4 border border-danger/40 bg-paper px-3 py-2.5"
          >
            <div className="flex items-start justify-between gap-3">
              <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-danger">
                {t.intake.rejectedTitle}
              </p>
              <button
                type="button"
                onClick={onDismissRejections}
                className="min-h-7 rounded-sm px-1.5 text-[11px] uppercase tracking-[0.12em] text-ink-muted hover:bg-paper-sunken hover:text-ink"
              >
                {t.intake.rejectedDismiss}
              </button>
            </div>
            <ul className="mt-1 space-y-0.5">
              {rejections.map((rejection) => (
                <li
                  key={rejection.id}
                  className="text-[12px] leading-5 text-ink"
                >
                  {interpolate(t.validation[rejection.code], {
                    name: rejection.name,
                  })}
                </li>
              ))}
            </ul>
          </div>
        )}

        <div className="mt-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-rule-strong pb-2">
            <h2 className="text-[11px] font-medium uppercase tracking-[0.16em] text-ink-muted">
              {t.intake.queueTitle}
            </h2>
            <p className="text-[11px] text-ink-muted">
              {checkingService
                ? t.intake.checkingService
                : interpolate(t.summary.files, { count: files.length })}
            </p>
          </div>

          {files.length === 0 ? (
            <p className="py-4 text-[13px] text-ink-muted">
              {t.intake.queueEmpty}
            </p>
          ) : (
            <ul aria-label={t.a11y.documentQueue} className="divide-y divide-rule">
              {files.map((item) => (
                <QueueRow
                  key={item.id}
                  item={item}
                  locale={locale}
                  t={t}
                  onRetryFile={onRetryFile}
                  onRemoveFile={onRemoveFile}
                />
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
  );
}
