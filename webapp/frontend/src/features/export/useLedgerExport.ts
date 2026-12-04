import { useState } from "react";

import { ApiError, exportLedgerXlsx } from "../../lib/api";
import type { LedgerRow } from "../../types/domain";
import { buildExportRows } from "./exportRows";

export type ExportErrorCode = "networkError" | "error";

function isoDate(date: Date): string {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, "0"),
    String(date.getDate()).padStart(2, "0"),
  ].join("-");
}

/**
 * Build and download the workbook from the current edited rows.
 * Nothing is stored server-side; the Blob is released after the download.
 */
export function useLedgerExport(rows: LedgerRow[], filenameBase: string) {
  const [preparing, setPreparing] = useState(false);
  const [error, setError] = useState<ExportErrorCode | null>(null);

  const download = async () => {
    if (rows.length === 0 || preparing) {
      return;
    }

    setPreparing(true);
    setError(null);

    try {
      const blob = await exportLedgerXlsx(buildExportRows(rows));
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${filenameBase}-${isoDate(new Date())}.xlsx`;
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (caught) {
      setError(
        caught instanceof ApiError && caught.status === 0
          ? "networkError"
          : "error",
      );
    } finally {
      setPreparing(false);
    }
  };

  return { preparing, error, download };
}
