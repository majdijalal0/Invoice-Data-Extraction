import type { Dictionary } from "../../i18n";
import type { LedgerRow } from "../../types/domain";
import { useLedgerExport } from "./useLedgerExport";

interface ExportActionProps {
  rows: LedgerRow[];
  t: Dictionary;
}

export function ExportAction({ rows, t }: ExportActionProps) {
  const { preparing, error, download } = useLedgerExport(
    rows,
    t.export.filename,
  );

  return (
    <div className="flex flex-col items-end gap-1">
      <button
        type="button"
        onClick={download}
        disabled={preparing || rows.length === 0}
        aria-busy={preparing}
        className="min-h-9 border border-ink bg-ink px-3.5 text-[11px] font-medium uppercase tracking-[0.14em] text-ink-inverse transition-colors duration-[var(--transition-fast)] hover:border-accent hover:bg-accent disabled:cursor-not-allowed disabled:border-rule-strong disabled:bg-transparent disabled:text-ink-muted"
      >
        {preparing ? t.export.preparing : t.export.action}
      </button>

      {error && (
        <p
          role="alert"
          className="max-w-[260px] text-right text-[11px] leading-4 text-danger"
        >
          {t.export[error]}
        </p>
      )}
    </div>
  );
}
