import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, extractInvoice, isAbortError } from "../../lib/api";
import { normalizeDate, normalizeTotal } from "../../lib/format";
import { validateFiles } from "../../lib/files";
import {
  FIELD_NAMES,
  type ExtractResponse,
  type FieldName,
  type HealthResponse,
} from "../../types/api";
import {
  editedFieldsFrom,
  type BlockedReason,
  type ExtractionFailureCode,
  type LedgerRow,
  type QueuedFile,
  type RejectedFile,
} from "../../types/domain";

interface Failure {
  code: ExtractionFailureCode;
  detail: string | null;
}

function classifyFailure(error: unknown): Failure {
  if (error instanceof ApiError) {
    if (error.status === 0) {
      return { code: "network", detail: null };
    }
    if (error.code === "model_loading") {
      return { code: "model_loading", detail: error.detail ?? null };
    }
    if (error.code === "model_unavailable") {
      return { code: "model_unavailable", detail: error.detail ?? null };
    }
    if (error.status === 413) {
      return { code: "too_large", detail: error.detail ?? null };
    }
    if (error.status === 400) {
      return { code: "unsupported_type", detail: error.detail ?? null };
    }
    if (error.status === 422) {
      return { code: "invalid_document", detail: error.detail ?? null };
    }
    return { code: "unknown", detail: error.detail ?? error.message };
  }

  if (isAbortError(error)) {
    return { code: "unknown", detail: null };
  }

  return { code: "unknown", detail: null };
}

export interface UseExtractionQueueOptions {
  refreshHealth: () => Promise<HealthResponse | null>;
}

export interface ExtractionQueue {
  files: QueuedFile[];
  rows: LedgerRow[];
  rejections: RejectedFile[];
  isProcessing: boolean;
  blocked: BlockedReason | null;
  addFiles: (files: File[]) => void;
  dismissRejections: () => void;
  retryFile: (id: string) => void;
  removeFile: (id: string) => void;
  retryBlocked: () => void;
  updateField: (rowKey: string, field: FieldName, value: string) => void;
  normalizeField: (rowKey: string, field: FieldName) => void;
  resetField: (rowKey: string, field: FieldName) => void;
  resetRow: (rowKey: string) => void;
  setRowValidated: (rowKey: string, validated: boolean) => void;
}

export function useExtractionQueue({
  refreshHealth,
}: UseExtractionQueueOptions): ExtractionQueue {
  const [files, setFiles] = useState<QueuedFile[]>([]);
  const [rows, setRows] = useState<LedgerRow[]>([]);
  const [rejections, setRejections] = useState<RejectedFile[]>([]);
  const [isProcessing, setIsProcessing] = useState(false);
  const [blocked, setBlocked] = useState<BlockedReason | null>(null);

  const filesRef = useRef<QueuedFile[]>([]);
  const rowsRef = useRef<LedgerRow[]>([]);
  const runningRef = useRef(false);
  const idRef = useRef(0);

  const updateFiles = useCallback(
    (updater: (previous: QueuedFile[]) => QueuedFile[]) => {
      const next = updater(filesRef.current);
      filesRef.current = next;
      setFiles(next);
    },
    [],
  );

  const updateRows = useCallback(
    (updater: (previous: LedgerRow[]) => LedgerRow[]) => {
      const next = updater(rowsRef.current);
      rowsRef.current = next;
      setRows(next);
    },
    [],
  );

  const nextFileId = useCallback(() => {
    idRef.current += 1;
    return `file-${idRef.current}`;
  }, []);

  const appendRows = useCallback(
    (file: QueuedFile, response: ExtractResponse) => {
      const appended: LedgerRow[] = response.pages.map((page, index) => ({
        key: `${file.id}:${index}:${page.page}`,
        fileId: file.id,
        filename: response.file || file.name,
        page: page.page,
        image: page.image,
        imageSize: page.image_size,
        boxes: page.boxes,
        original: { ...page.fields },
        edited: editedFieldsFrom(page.fields),
        review: page.review,
        error: page.error,
        seconds: page.seconds,
        validated: false,
      }));

      updateRows((previous) => [...previous, ...appended]);
    },
    [updateRows],
  );

  const startProcessing = useCallback(async () => {
    if (runningRef.current) {
      return;
    }
    if (!filesRef.current.some((file) => file.status === "queued")) {
      return;
    }

    runningRef.current = true;
    setIsProcessing(true);
    setBlocked(null);

    try {
      const health = await refreshHealth();

      if (!health) {
        setBlocked("network");
        return;
      }
      if (health.model_status === "loading") {
        setBlocked("model_loading");
        return;
      }
      if (health.model_status !== "ready") {
        setBlocked("model_unavailable");
        return;
      }

      for (;;) {
        const next = filesRef.current.find((file) => file.status === "queued");
        if (!next) {
          break;
        }

        updateFiles((previous) =>
          previous.map((file) =>
            file.id === next.id
              ? {
                  ...file,
                  status: "processing",
                  elapsedMs: null,
                  failureCode: null,
                  failureDetail: null,
                }
              : file,
          ),
        );

        const startedAt = performance.now();

        try {
          const response = await extractInvoice(next.file);
          const elapsedMs = performance.now() - startedAt;

          updateFiles((previous) =>
            previous.map((file) =>
              file.id === next.id ? { ...file, status: "done", elapsedMs } : file,
            ),
          );
          appendRows(next, response);
        } catch (error) {
          const elapsedMs = performance.now() - startedAt;
          const failure = classifyFailure(error);

          updateFiles((previous) =>
            previous.map((file) =>
              file.id === next.id
                ? {
                    ...file,
                    status: "error",
                    elapsedMs,
                    failureCode: failure.code,
                    failureDetail: failure.detail,
                  }
                : file,
            ),
          );

          if (
            failure.code === "network" ||
            failure.code === "model_loading" ||
            failure.code === "model_unavailable"
          ) {
            setBlocked(failure.code);
            break;
          }
        }
      }
    } finally {
      runningRef.current = false;
      setIsProcessing(false);
    }
  }, [appendRows, refreshHealth, updateFiles]);

  const addFiles = useCallback(
    (incoming: File[]) => {
      const { accepted, rejected } = validateFiles(incoming);

      setRejections(
        rejected.map(({ file, code }, index) => ({
          id: `rejected-${Date.now()}-${index}`,
          name: file.name,
          code,
        })),
      );

      if (accepted.length === 0) {
        return;
      }

      const queued: QueuedFile[] = accepted.map((file) => ({
        id: nextFileId(),
        file,
        name: file.name,
        size: file.size,
        status: "queued",
        elapsedMs: null,
        failureCode: null,
        failureDetail: null,
      }));

      updateFiles((previous) => [...previous, ...queued]);
      void startProcessing();
    },
    [nextFileId, startProcessing, updateFiles],
  );

  const dismissRejections = useCallback(() => {
    setRejections([]);
  }, []);

  const retryFile = useCallback(
    (id: string) => {
      const item = filesRef.current.find((file) => file.id === id);
      if (!item || item.status === "processing") {
        return;
      }

      updateFiles((previous) =>
        previous.map((file) =>
          file.id === id
            ? {
                ...file,
                status: "queued",
                elapsedMs: null,
                failureCode: null,
                failureDetail: null,
              }
            : file,
        ),
      );
      updateRows((previous) => previous.filter((row) => row.fileId !== id));
      void startProcessing();
    },
    [startProcessing, updateFiles, updateRows],
  );

  const removeFile = useCallback(
    (id: string) => {
      const item = filesRef.current.find((file) => file.id === id);
      if (!item || item.status === "processing") {
        return;
      }

      updateFiles((previous) => previous.filter((file) => file.id !== id));
      updateRows((previous) => previous.filter((row) => row.fileId !== id));
    },
    [updateFiles, updateRows],
  );

  const retryBlocked = useCallback(() => {
    void startProcessing();
  }, [startProcessing]);

  const updateField = useCallback(
    (rowKey: string, field: FieldName, value: string) => {
      updateRows((previous) =>
        previous.map((row) => {
          if (row.key !== rowKey || row.edited[field] === value) {
            return row;
          }
          return {
            ...row,
            edited: { ...row.edited, [field]: value },
            validated: false,
          };
        }),
      );
    },
    [updateRows],
  );

  const normalizeField = useCallback(
    (rowKey: string, field: FieldName) => {
      updateRows((previous) =>
        previous.map((row) => {
          if (row.key !== rowKey) {
            return row;
          }

          const value = row.edited[field];
          const normalized =
            field === "date"
              ? normalizeDate(value)
              : field === "total"
                ? normalizeTotal(value)
                : value;

          return normalized === value
            ? row
            : {
                ...row,
                edited: { ...row.edited, [field]: normalized },
                validated: false,
              };
        }),
      );
    },
    [updateRows],
  );

  const resetField = useCallback(
    (rowKey: string, field: FieldName) => {
      updateRows((previous) =>
        previous.map((row) => {
          const original = row.original[field] ?? "";
          if (row.key !== rowKey || row.edited[field] === original) {
            return row;
          }
          return {
            ...row,
            edited: { ...row.edited, [field]: original },
            validated: false,
          };
        }),
      );
    },
    [updateRows],
  );

  const resetRow = useCallback(
    (rowKey: string) => {
      updateRows((previous) =>
        previous.map((row) => {
          if (row.key !== rowKey) {
            return row;
          }

          const restored = editedFieldsFrom(row.original);
          const unchanged = FIELD_NAMES.every(
            (field) => row.edited[field] === restored[field],
          );

          return unchanged
            ? row
            : { ...row, edited: restored, validated: false };
        }),
      );
    },
    [updateRows],
  );

  const setRowValidated = useCallback(
    (rowKey: string, validated: boolean) => {
      updateRows((previous) =>
        previous.map((row) => {
          if (row.key !== rowKey) {
            return row;
          }
          if (!validated) {
            return row.validated ? { ...row, validated: false } : row;
          }

          return {
            ...row,
            edited: {
              ...row.edited,
              date: normalizeDate(row.edited.date),
              total: normalizeTotal(row.edited.total),
            },
            validated: true,
          };
        }),
      );
    },
    [updateRows],
  );

  const hasUnsavedEdits = rows.some((row) =>
    FIELD_NAMES.some((field) => row.edited[field] !== (row.original[field] ?? "")),
  );

  useEffect(() => {
    if (!hasUnsavedEdits) {
      return;
    }

    const guard = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };

    window.addEventListener("beforeunload", guard);
    return () => window.removeEventListener("beforeunload", guard);
  }, [hasUnsavedEdits]);

  return {
    files,
    rows,
    rejections,
    isProcessing,
    blocked,
    addFiles,
    dismissRejections,
    retryFile,
    removeFile,
    retryBlocked,
    updateField,
    normalizeField,
    resetField,
    resetRow,
    setRowValidated,
  };
}
