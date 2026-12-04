function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

const DAY_FIRST = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})$/;
const YEAR_FIRST = /^(\d{4})[/.-](\d{1,2})[/.-](\d{1,2})$/;

/** Normalize a user-entered date to `DD/MM/YYYY`; leave unparseable text alone. */
export function normalizeDate(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) {
    return "";
  }

  const dayFirst = DAY_FIRST.exec(trimmed);
  if (dayFirst) {
    const [, day, month, rawYear] = dayFirst;
    const year = rawYear.length === 2 ? `20${rawYear}` : rawYear;
    return `${pad2(Number(day))}/${pad2(Number(month))}/${year}`;
  }

  const yearFirst = YEAR_FIRST.exec(trimmed);
  if (yearFirst) {
    const [, year, month, day] = yearFirst;
    return `${pad2(Number(day))}/${pad2(Number(month))}/${year}`;
  }

  const parsed = new Date(trimmed);
  if (!Number.isNaN(parsed.getTime())) {
    return `${pad2(parsed.getDate())}/${pad2(parsed.getMonth() + 1)}/${parsed.getFullYear()}`;
  }

  return trimmed;
}

/**
 * Normalize a user-entered amount to two decimals without a currency symbol.
 * Handles `1 234,56`, `1,234.56` and plain `42.4`.
 */
export function normalizeTotal(value: string): string {
  const trimmed = value.trim();
  if (!trimmed) {
    return "";
  }

  let normalized = trimmed
    .replace(/[\s\u00a0]/g, "")
    .replace(/[€$£]/g, "");

  const lastComma = normalized.lastIndexOf(",");
  const lastDot = normalized.lastIndexOf(".");

  if (lastComma > -1 && lastDot > -1) {
    normalized =
      lastComma > lastDot
        ? normalized.replace(/\./g, "").replace(/,/g, ".")
        : normalized.replace(/,/g, "");
  } else if (lastComma > -1) {
    normalized = normalized.replace(/,/g, ".");
  }

  normalized = normalized.replace(/[^\d.-]/g, "");
  const amount = Number(normalized);

  return Number.isFinite(amount) ? amount.toFixed(2) : trimmed;
}

export function formatDuration(ms: number, locale: string): string {
  return new Intl.NumberFormat(locale, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(ms / 1000);
}

export function formatFileSize(bytes: number, locale: string): string {
  if (bytes < 1024 * 1024) {
    const kilobytes = new Intl.NumberFormat(locale, {
      maximumFractionDigits: 0,
    }).format(bytes / 1024);
    return `${kilobytes} KB`;
  }

  const megabytes = new Intl.NumberFormat(locale, {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  }).format(bytes / (1024 * 1024));
  return `${megabytes} MB`;
}
