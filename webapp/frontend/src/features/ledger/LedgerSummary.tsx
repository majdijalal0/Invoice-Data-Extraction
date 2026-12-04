import type { Dictionary } from "../../i18n";
import type { LedgerRow, QueuedFile } from "../../types/domain";

interface LedgerSummaryProps {
  files: QueuedFile[];
  rows: LedgerRow[];
  t: Dictionary;
}

function Count({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone?: string;
}) {
  return (
    <div className="flex items-baseline gap-1.5">
      <dt className="text-[10px] uppercase tracking-[0.14em] text-ink-muted">
        {label}
      </dt>
      <dd className={`font-mono text-[13px] tabular-nums ${tone ?? "text-ink"}`}>
        {value}
      </dd>
    </div>
  );
}

export function LedgerSummary({ files, rows, t }: LedgerSummaryProps) {
  const processed = files.filter((file) => file.status === "done").length;
  const failed = files.filter((file) => file.status === "error").length;
  const remaining = files.filter(
    (file) => file.status === "queued" || file.status === "processing",
  ).length;
  const validated = rows.filter((row) => row.validated).length;

  return (
    <dl
      aria-label={t.a11y.batchSummary}
      aria-live="polite"
      className="flex flex-wrap items-baseline gap-x-5 gap-y-1.5"
    >
      <Count label={t.summary.processed} value={processed} />
      <Count
        label={t.summary.failed}
        value={failed}
        tone={failed > 0 ? "text-danger" : undefined}
      />
      <Count label={t.summary.remaining} value={remaining} />
      <Count label={t.summary.pages} value={rows.length} />
      <Count
        label={t.summary.validated}
        value={validated}
        tone={validated > 0 ? "text-success" : undefined}
      />
    </dl>
  );
}
