import type {
  ExtractResponse,
  HealthResponse,
  XlsxExportRow,
} from "../types/api";

const DEFAULT_API_BASE_URL = "http://localhost:8000";
const XLSX_MEDIA_TYPE =
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_API_BASE_URL
).replace(/\/+$/, "");

interface ApiErrorOptions {
  code?: string;
  detail?: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly detail?: string;

  constructor(status: number, message: string, options: ApiErrorOptions = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = options.code;
    this.detail = options.detail;
  }
}

interface ErrorPayload {
  detail?: string | { code?: string; message?: string };
}

async function readError(response: Response): Promise<ApiError> {
  const text = await response.text();
  let payload: ErrorPayload | null = null;

  if (text) {
    try {
      payload = JSON.parse(text) as ErrorPayload;
    } catch {
      // The API normally returns JSON; fall back to the status code.
    }
  }

  const detail = payload?.detail;
  if (typeof detail === "string") {
    return new ApiError(response.status, detail, { detail });
  }
  if (detail && typeof detail === "object") {
    const message = detail.message ?? `HTTP ${response.status}`;
    return new ApiError(response.status, message, {
      code: detail.code,
      detail: message,
    });
  }
  return new ApiError(response.status, `HTTP ${response.status}`);
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === "AbortError";
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { Accept: "application/json" },
    });
  } catch (error) {
    if (isAbortError(error)) {
      throw error;
    }
    throw new ApiError(0, "Network request failed");
  }

  if (!response.ok) {
    throw await readError(response);
  }

  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError(response.status, "Invalid JSON response");
  }
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health", { method: "GET", signal });
}

export interface ExtractInvoiceOptions {
  firstPageOnly?: boolean;
  signal?: AbortSignal;
}

export function extractInvoice(
  file: File,
  options: ExtractInvoiceOptions = {},
): Promise<ExtractResponse> {
  const body = new FormData();
  body.append("file", file);

  if (options.firstPageOnly) {
    body.append("first_page_only", "true");
  }

  return requestJson<ExtractResponse>("/extract", {
    method: "POST",
    body,
    signal: options.signal,
  });
}

/**
 * Send the current edited rows and return the generated workbook as a Blob.
 * The backend builds it in memory; nothing is stored server-side.
 */
export async function exportLedgerXlsx(
  rows: XlsxExportRow[],
  signal?: AbortSignal,
): Promise<Blob> {
  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}/export/xlsx`, {
      method: "POST",
      headers: {
        Accept: XLSX_MEDIA_TYPE,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ rows }),
      signal,
    });
  } catch (error) {
    if (isAbortError(error)) {
      throw error;
    }
    throw new ApiError(0, "Network request failed");
  }

  if (!response.ok) {
    throw await readError(response);
  }

  return response.blob();
}
