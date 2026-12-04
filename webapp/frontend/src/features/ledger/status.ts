import type { Dictionary } from "../../i18n";
import type { RowStatus } from "../../types/domain";

export const statusStyles: Record<RowStatus, { dot: string; text: string }> = {
  error: { dot: "bg-danger", text: "text-danger" },
  missing: { dot: "bg-warning-rule", text: "text-ink" },
  edited: { dot: "bg-ink-muted", text: "text-ink" },
  complete: { dot: "bg-success", text: "text-success" },
};

export function statusLabel(status: RowStatus, t: Dictionary): string {
  switch (status) {
    case "error":
      return t.ledger.error;
    case "missing":
      return t.ledger.needsReview;
    case "edited":
      return t.ledger.edited;
    case "complete":
      return t.ledger.complete;
  }
}
