import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from "react";

import { interpolate, type Dictionary } from "../../i18n";
import {
  FIELD_NAMES,
  type BoundingBox,
  type FieldName,
  type PageImageSize,
} from "../../types/api";
import type { LedgerRow } from "../../types/domain";
import { FIELD_COLORS, usableBoxes } from "./boxes";

const FIT_PADDING = 16;
const MIN_ZOOM = 1;
const MAX_ZOOM = 4;
const ZOOM_STEP = 0.5;

interface Size {
  width: number;
  height: number;
}

interface Point {
  x: number;
  y: number;
}

interface FitSize {
  width: number;
  height: number;
}

interface InvoiceCanvasProps {
  row: LedgerRow;
  activeField: FieldName | null;
  onActiveField: (field: FieldName | null) => void;
  t: Dictionary;
}

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

function clampPan(
  pan: Point,
  fit: FitSize | null,
  viewport: Size,
  zoom: number,
): Point {
  if (!fit) {
    return pan.x === 0 && pan.y === 0 ? pan : { x: 0, y: 0 };
  }

  const availableWidth = Math.max(0, viewport.width - FIT_PADDING * 2);
  const availableHeight = Math.max(0, viewport.height - FIT_PADDING * 2);
  const maxX = Math.max(0, (fit.width * zoom - availableWidth) / 2);
  const maxY = Math.max(0, (fit.height * zoom - availableHeight) / 2);
  const x = clamp(pan.x, -maxX, maxX);
  const y = clamp(pan.y, -maxY, maxY);

  return x === pan.x && y === pan.y ? pan : { x, y };
}

function useElementSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState<Size>({ width: 0, height: 0 });

  useEffect(() => {
    const element = ref.current;
    if (!element) {
      return;
    }

    const measure = () => {
      const rect = element.getBoundingClientRect();
      setSize((previous) =>
        previous.width === rect.width && previous.height === rect.height
          ? previous
          : { width: rect.width, height: rect.height },
      );
    };

    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return { ref, size };
}

export function InvoiceCanvas({
  row,
  activeField,
  onActiveField,
  t,
}: InvoiceCanvasProps) {
  const { ref: viewportRef, size: viewport } =
    useElementSize<HTMLDivElement>();
  const [naturalSize, setNaturalSize] = useState<PageImageSize | null>(
    row.imageSize,
  );
  const [imageFailed, setImageFailed] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<Point>({ x: 0, y: 0 });
  const [visibleFields, setVisibleFields] = useState<
    Record<FieldName, boolean>
  >({
    company: true,
    date: true,
    address: true,
    total: true,
  });
  const dragRef = useRef<{
    pointerId: number;
    startX: number;
    startY: number;
    originX: number;
    originY: number;
  } | null>(null);

  useEffect(() => {
    setNaturalSize(row.imageSize);
    setImageFailed(false);
  }, [row.key, row.imageSize, row.image]);

  useEffect(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    dragRef.current = null;
  }, [row.key]);

  const fit = useMemo<FitSize | null>(() => {
    if (!naturalSize) {
      return null;
    }

    const [imageWidth, imageHeight] = naturalSize;
    if (
      imageWidth <= 0 ||
      imageHeight <= 0 ||
      viewport.width <= 0 ||
      viewport.height <= 0
    ) {
      return null;
    }

    const availableWidth = Math.max(1, viewport.width - FIT_PADDING * 2);
    const availableHeight = Math.max(1, viewport.height - FIT_PADDING * 2);
    const scale = Math.min(
      availableWidth / imageWidth,
      availableHeight / imageHeight,
    );

    return {
      width: imageWidth * scale,
      height: imageHeight * scale,
    };
  }, [naturalSize, viewport.width, viewport.height]);

  const boxLists = useMemo(() => {
    const lists = {} as Record<FieldName, BoundingBox[]>;
    for (const field of FIELD_NAMES) {
      lists[field] = usableBoxes(row.boxes[field]);
    }
    return lists;
  }, [row.boxes]);

  useEffect(() => {
    setPan((previous) => clampPan(previous, fit, viewport, zoom));
  }, [fit, viewport, zoom]);

  const changeZoom = (next: number) => {
    const clamped = clamp(next, MIN_ZOOM, MAX_ZOOM);
    setZoom(clamped);
    setPan((previous) => clampPan(previous, fit, viewport, clamped));
  };

  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    dragRef.current = null;
  };

  const startPan = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (zoom <= MIN_ZOOM) {
      return;
    }
    if (event.pointerType === "mouse" && event.button !== 0) {
      return;
    }

    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      // Pointer capture is an enhancement; dragging can still continue.
    }

    dragRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      originX: pan.x,
      originY: pan.y,
    };
  };

  const movePan = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) {
      return;
    }

    setPan(
      clampPan(
        {
          x: drag.originX + event.clientX - drag.startX,
          y: drag.originY + event.clientY - drag.startY,
        },
        fit,
        viewport,
        zoom,
      ),
    );
  };

  const endPan = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (dragRef.current?.pointerId !== event.pointerId) {
      return;
    }
    dragRef.current = null;
    try {
      event.currentTarget.releasePointerCapture(event.pointerId);
    } catch {
      // The pointer may already have been released.
    }
  };

  const toggleField = (field: FieldName) => {
    setVisibleFields((previous) => ({
      ...previous,
      [field]: !previous[field],
    }));
  };

  const visibleBoxFields = FIELD_NAMES.filter(
    (field) => visibleFields[field] && boxLists[field].length > 0,
  );
  const highlightedField =
    activeField && visibleBoxFields.includes(activeField) ? activeField : null;

  const hasImage = Boolean(row.image) && !imageFailed;
  const isPanned = pan.x !== 0 || pan.y !== 0;
  const canReset = zoom !== MIN_ZOOM || isPanned;

  if (!hasImage) {
    return (
      <section
        aria-label={t.review.overlayTitle}
        data-review-canvas
        className="flex h-[58vh] min-h-[360px] flex-col border border-rule bg-paper-raised lg:h-full lg:min-h-0"
      >
        <div className="flex flex-1 flex-col items-center justify-center gap-2 bg-paper-sunken/40 px-6 py-8 text-center">
          <p className="font-display text-lg">{t.review.imageUnavailable}</p>
          {row.error && (
            <p className="max-w-md break-words font-mono text-[10px] leading-4 text-ink-muted">
              {row.error}
            </p>
          )}
        </div>
      </section>
    );
  }

  return (
    <section
      aria-label={t.review.overlayTitle}
      data-review-canvas
      data-active-field={activeField ?? ""}
      className="flex h-[58vh] min-h-[360px] flex-col border border-rule bg-paper-raised lg:h-full lg:min-h-0"
    >
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-x-3 gap-y-1.5 border-b border-rule px-3 py-2">
        <div
          role="group"
          aria-label={t.a11y.fieldLegend}
          className="flex flex-wrap items-center gap-1"
        >
          {FIELD_NAMES.map((field) => {
            const hasBoxes = boxLists[field].length > 0;
            const visible = visibleFields[field] && hasBoxes;

            return (
              <button
                key={field}
                type="button"
                onClick={() => toggleField(field)}
                disabled={!hasBoxes}
                aria-pressed={visible}
                aria-label={
                  hasBoxes
                    ? interpolate(t.review.toggleLabel, {
                        field: t.fields[field],
                      })
                    : interpolate(t.review.noSourceLabel, {
                        field: t.fields[field],
                      })
                }
                title={
                  hasBoxes
                    ? interpolate(t.review.toggleLabel, {
                        field: t.fields[field],
                      })
                    : interpolate(t.review.noSourceLabel, {
                        field: t.fields[field],
                      })
                }
                className={`inline-flex min-h-7 items-center gap-1.5 border px-1.5 text-[10px] uppercase tracking-[0.1em] transition-colors duration-[var(--transition-fast)] ${
                  visible
                    ? "border-rule bg-paper text-ink"
                    : "border-transparent text-ink-muted"
                } disabled:cursor-not-allowed disabled:opacity-40`}
              >
                <span
                  aria-hidden="true"
                  className="h-2 w-2 border"
                  style={{
                    borderColor: FIELD_COLORS[field],
                    backgroundColor: visible ? FIELD_COLORS[field] : "transparent",
                  }}
                />
                {t.fields[field]}
                {!hasBoxes && <span aria-hidden="true">—</span>}
              </button>
            );
          })}
        </div>

        <div
          role="group"
          aria-label={t.a11y.zoomControls}
          className="flex items-center gap-1"
        >
          <button
            type="button"
            onClick={() => changeZoom(zoom - ZOOM_STEP)}
            disabled={zoom <= MIN_ZOOM}
            aria-label={t.review.zoomOut}
            className="flex h-7 w-7 items-center justify-center border border-rule bg-paper text-[14px] leading-none text-ink hover:border-rule-strong hover:bg-paper-sunken disabled:cursor-not-allowed disabled:opacity-35"
          >
            <span aria-hidden="true">−</span>
          </button>
          <span
            aria-live="polite"
            className="w-11 text-center font-mono text-[10px] tabular-nums text-ink-muted"
          >
            {Math.round(zoom * 100)} %
          </span>
          <button
            type="button"
            onClick={() => changeZoom(zoom + ZOOM_STEP)}
            disabled={zoom >= MAX_ZOOM}
            aria-label={t.review.zoomIn}
            className="flex h-7 w-7 items-center justify-center border border-rule bg-paper text-[14px] leading-none text-ink hover:border-rule-strong hover:bg-paper-sunken disabled:cursor-not-allowed disabled:opacity-35"
          >
            <span aria-hidden="true">+</span>
          </button>
          <button
            type="button"
            onClick={resetView}
            disabled={!canReset}
            className="ml-1 min-h-7 border border-transparent px-1.5 text-[10px] uppercase tracking-[0.1em] text-ink-muted hover:border-rule hover:bg-paper disabled:cursor-not-allowed disabled:opacity-35"
          >
            {t.review.zoomReset}
          </button>
        </div>
      </div>

      <div
        ref={viewportRef}
        data-review-viewport
        onPointerDown={startPan}
        onPointerMove={movePan}
        onPointerUp={endPan}
        onPointerCancel={endPan}
        style={{ touchAction: zoom > MIN_ZOOM ? "none" : "pan-y" }}
        className={`relative flex min-h-0 flex-1 items-center justify-center overflow-hidden bg-paper-sunken/40 p-4 ${
          zoom > MIN_ZOOM ? "cursor-grab active:cursor-grabbing" : ""
        }`}
      >
        {zoom > MIN_ZOOM && (
          <p className="pointer-events-none absolute bottom-2 left-1/2 z-10 -translate-x-1/2 border border-rule bg-paper-raised/95 px-2 py-0.5 text-[10px] leading-4 text-ink-muted">
            {t.review.panHint}
          </p>
        )}

        {fit ? (
          <div
            data-review-stage
            data-zoom={zoom}
            data-pan-x={pan.x}
            data-pan-y={pan.y}
            className="relative shrink-0 select-none bg-white ring-1 ring-rule-strong"
            style={{
              width: fit.width,
              height: fit.height,
              transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
              transformOrigin: "center center",
            }}
          >
            <img
              src={row.image ?? undefined}
              alt={interpolate(t.review.imageAlt, {
                name: row.filename,
                page: row.page,
              })}
              data-review-image
              draggable={false}
              onLoad={(event) => {
                const { naturalWidth, naturalHeight } = event.currentTarget;
                if (naturalWidth <= 0 || naturalHeight <= 0) {
                  return;
                }
                setNaturalSize((previous) =>
                  previous &&
                  previous[0] === naturalWidth &&
                  previous[1] === naturalHeight
                    ? previous
                    : [naturalWidth, naturalHeight],
                );
              }}
              onError={() => setImageFailed(true)}
              className="block h-full w-full select-none object-fill"
            />

            <svg
              viewBox="0 0 1000 1000"
              preserveAspectRatio="none"
              role="group"
              aria-label={t.a11y.sourceOverlay}
              data-review-overlay
              className="absolute inset-0 h-full w-full"
            >
              {visibleBoxFields.map((field) => {
                const fieldBoxes = boxLists[field];
                const active = highlightedField === field;
                const dimmed = highlightedField !== null && !active;
                const color = FIELD_COLORS[field];

                return (
                  <g
                    key={field}
                    role="img"
                    tabIndex={0}
                    focusable="true"
                    aria-label={interpolate(t.review.boxGroupLabel, {
                      field: t.fields[field],
                      count: fieldBoxes.length,
                    })}
                    data-field={field}
                    data-active={active ? "true" : "false"}
                    onPointerEnter={() => onActiveField(field)}
                    onPointerLeave={() => onActiveField(null)}
                    onFocus={() => onActiveField(field)}
                    onBlur={() => onActiveField(null)}
                  >
                    {fieldBoxes.map((box, index) => (
                      <rect
                        key={`${field}-${index}`}
                        x={box[0]}
                        y={box[1]}
                        width={box[2] - box[0]}
                        height={box[3] - box[1]}
                        rx={1}
                        fill={color}
                        fillOpacity={active ? 0.22 : dimmed ? 0.05 : 0.12}
                        stroke={color}
                        strokeOpacity={active ? 1 : dimmed ? 0.35 : 0.75}
                        strokeWidth={active ? 2.5 : 1.25}
                        vectorEffect="non-scaling-stroke"
                        data-review-box
                        data-field={field}
                        data-box-index={index}
                      />
                    ))}
                  </g>
                );
              })}
            </svg>
          </div>
        ) : (
          <span className="sr-only">{t.review.imageUnavailable}</span>
        )}
      </div>
    </section>
  );
}
