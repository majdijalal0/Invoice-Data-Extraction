import type { FileRejectionCode } from "../types/domain";

export const MAX_FILE_BYTES = 25 * 1024 * 1024;

export const ACCEPTED_EXTENSIONS = [
  "jpg",
  "jpeg",
  "png",
  "tif",
  "tiff",
  "bmp",
  "webp",
  "pdf",
] as const;

const ALLOWED_MIME_TYPES = new Set([
  "image/jpeg",
  "image/jpg",
  "image/pjpeg",
  "image/png",
  "image/tiff",
  "image/tif",
  "image/x-tiff",
  "image/bmp",
  "image/x-bmp",
  "image/x-ms-bmp",
  "image/x-windows-bmp",
  "image/webp",
  "application/pdf",
  "application/x-pdf",
]);

/** Browsers sometimes report these for otherwise valid files. */
const GENERIC_MIME_TYPES = new Set(["", "application/octet-stream"]);

export const FILE_INPUT_ACCEPT = [
  ...ACCEPTED_EXTENSIONS.map((extension) => `.${extension}`),
  ...ALLOWED_MIME_TYPES,
].join(",");

export interface FileRejection {
  file: File;
  code: FileRejectionCode;
}

export interface FileValidation {
  accepted: File[];
  rejected: FileRejection[];
}

function extensionOf(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot > -1 ? name.slice(dot + 1).toLowerCase() : "";
}

/**
 * Validate by extension first, then reject a clearly different MIME type.
 * The backend keys on the extension, so an extension-less file is unusable
 * even when the browser reports a valid MIME type.
 */
export function validateFiles(files: readonly File[]): FileValidation {
  const accepted: File[] = [];
  const rejected: FileRejection[] = [];

  for (const file of files) {
    const extension = extensionOf(file.name);
    const mime = file.type.toLowerCase();

    if (!(ACCEPTED_EXTENSIONS as readonly string[]).includes(extension)) {
      rejected.push({ file, code: "unsupported_type" });
      continue;
    }

    if (!GENERIC_MIME_TYPES.has(mime) && !ALLOWED_MIME_TYPES.has(mime)) {
      rejected.push({ file, code: "unsupported_type" });
      continue;
    }

    if (file.size === 0) {
      rejected.push({ file, code: "empty" });
      continue;
    }

    if (file.size > MAX_FILE_BYTES) {
      rejected.push({ file, code: "too_large" });
      continue;
    }

    accepted.push(file);
  }

  return { accepted, rejected };
}
