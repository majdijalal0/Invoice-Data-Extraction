import type { BoundingBox, FieldName } from "../../types/api";

/** Stable overlay colors, shared by the canvas, legend, and review rail. */
export const FIELD_COLORS: Record<FieldName, string> = {
  company: "var(--field-company)",
  date: "var(--field-date)",
  address: "var(--field-address)",
  total: "var(--field-total)",
};

function clampCoordinate(value: number): number {
  return Math.min(1000, Math.max(0, value));
}

/**
 * LayoutLM boxes are [x0, y0, x1, y1] in a 0–1000 space. Ignore malformed
 * entries and clamp only the display copy; the API response is never mutated.
 */
export function usableBoxes(
  boxes: BoundingBox[] | null | undefined,
): BoundingBox[] {
  if (!Array.isArray(boxes)) {
    return [];
  }

  const usable: BoundingBox[] = [];

  for (const box of boxes) {
    if (
      !Array.isArray(box) ||
      box.length !== 4 ||
      !box.every((value) => typeof value === "number" && Number.isFinite(value))
    ) {
      continue;
    }

    const x0 = clampCoordinate(Math.min(box[0], box[2]));
    const y0 = clampCoordinate(Math.min(box[1], box[3]));
    const x1 = clampCoordinate(Math.max(box[0], box[2]));
    const y1 = clampCoordinate(Math.max(box[1], box[3]));

    if (x1 - x0 < 0.5 || y1 - y0 < 0.5) {
      continue;
    }

    usable.push([x0, y0, x1, y1]);
  }

  return usable;
}
