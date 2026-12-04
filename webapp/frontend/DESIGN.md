# Invoice Extractor — Frontend Design Note

## Purpose

This is a working invoice review desk, not a marketing site. The interface exists to make extracted fields fast to inspect, correct, and export. The document workflow is the product: intake, ledger, review, then export.

The visual direction is an **editorial bookkeeping desk**: warm paper, ink, fine rules, a restrained vermilion accent, serif display type, clean sans UI, and monospaced extracted values. Avoid generic AI SaaS styling, gradients, glass panels, floating card grids, stock illustrations, emoji icons, and decorative charts.

## Design tokens

The source of truth is `src/styles/tokens.css`. Tailwind theme tokens are mapped from these CSS variables in `src/index.css` via `@theme inline`.

### Surfaces and ink

| Token | Value | Use |
|---|---|---|
| `--paper` | `#F6F3EC` | App canvas |
| `--paper-raised` | `#FBF9F4` | Work surface, masthead, review rail |
| `--paper-sunken` | `#EFEAE0` | Hover, inset controls, quiet wells |
| `--ink` | `#25251F` | Primary text and active controls |
| `--ink-muted` | `#716F67` | Secondary text, metadata |
| `--ink-inverse` | `#FBF9F4` | Text on dark ink |
| `--rule` | `#D8D2C6` | Hairlines, table separators |
| `--rule-strong` | `#B9B1A2` | Emphasized dividers, input borders |
| `--accent` | `#B54432` | Primary actions, active states, important warnings |
| `--accent-soft` | `#F1DCD5` | Accent tint, selection |
| `--success` | `#356B59` | Restrained confirmation |
| `--danger` | `#9D382E` | Errors |
| `--warning-surface` | `#FBF0D2` | Review rows and warning panels |
| `--warning-rule` | `#D8B25E` | Review-row border and warning emphasis |

### Field overlay palette

These colors are stable per field and must not be reused for unrelated UI chrome.

| Field | Token | Value |
|---|---|---|
| Company | `--field-company` | `#087F78` |
| Date | `--field-date` | `#A56A00` |
| Address | `--field-address` | `#5865A8` |
| Total | `--field-total` | `#B34D37` |

Use translucent fills (roughly 12–16% opacity) with 1–2px outlines. Do not rely on color alone: pair boxes with field names, legend toggles, and visible focus/hover states.

**Current limitation:** only company and address boxes are available from the API. Date and total boxes are intentionally empty. Show an explicit “no source region available” state for those fields; never fabricate a box.

### Typography

| Role | Family | Fallback |
|---|---|---|
| Display / headings | Newsreader | Iowan Old Style, Palatino Linotype, Georgia, serif |
| UI / body | IBM Plex Sans | system-ui, -apple-system, Segoe UI, sans-serif |
| Extracted values / amounts | IBM Plex Mono | ui-monospace, SFMono-Regular, Consolas, monospace |

Scale:

- Micro metadata: 10–11px, uppercase only when useful, slight tracking.
- Labels / helper text: 12px.
- Dense controls: 13px.
- Body / table: 14px.
- Section title: 18–20px.
- Page title: 28–34px serif.
- Key monetary figure: 30–40px mono or serif/mono pairing.

Use tabular numerals for money and table figures. Keep line lengths controlled; the review rail should stay readable rather than stretching across the viewport.

### Spacing, radii, borders

- 4px rhythm: 4, 8, 12, 16, 24, 32, 48, 64.
- Radii: 2px for controls; 0–2px for panels. Do not turn every element into a pill or rounded card.
- Borders: 1px rules. Prefer whitespace and hairlines over shadows.
- Shadows: avoid decorative shadows; a single subtle surface shadow is acceptable only for overlays/dialogs.

### Motion

- Fast state transitions: 120–180ms.
- Use opacity and small position changes for row insertion, active highlights, and view changes.
- Respect `prefers-reduced-motion`; do not animate layout or document zoom unnecessarily.

## Layout

### Masthead

Compact, roughly 64px tall. Plain wordmark on the left, service status and language switch on the right. No tagline-heavy hero. The masthead is chrome; the document workflow owns the page.

### Intake

A compact document intake surface, not a giant hero. Show accepted formats and limits close to the drop target. Keep the paper/ledger tone. Once files exist, move the ledger into primary position.

### Ledger

The ledger is the batch overview. Use a strong column rhythm, quiet row separators, tabular numerals, right-aligned totals, and a restrained review/status column.

Primary columns: file, page, company, date, address, total, review. Missing values use a quiet em dash, not a false value. Review rows use `--warning-surface` with a visible label, not color alone.

### Review workbench

At 1280×720 and wider, use a two-region layout:

- Document image: dominant left region, roughly 60–65% of available width.
- Review rail: calm right region, roughly 35–40%, with editable fields, field legend, validation, and previous/next controls.

The page image is the focal point. Size an inner stage to the image’s intrinsic aspect ratio, then apply zoom/pan to the stage so the image and SVG overlay share one transform. Never independently size the overlay from viewport dimensions.

On desktop, the workbench fills the height left below the masthead and review header. The rail scrolls internally when fields do not fit; automatic status, previous/next, and the validation footer stay reachable. At narrower widths the rail stacks below the image and the page scrolls normally.

Interaction rules:

- **Entry and exit:** clicking a ledger row, its filename, or its Review action opens the dedicated review view. Back returns to the ledger without losing edits.
- **Linked highlighting:** hovering or focusing a field in the rail highlights its source regions; hovering a region highlights the field. Field legend toggles show or hide each available region group.
- **Zoom and pan:** Fit is 100%; zoom runs from 100% to 400% in deliberate steps. Panning is enabled only when zoomed and is clamped so the page cannot be lost. Fit resets both zoom and pan.
- **Field states:** an empty current value is visibly marked as empty. The extracted value remains visible beside each input; a changed field offers an inline restore, and the rail offers a full reset when any field differs.
- **Two status layers:** the automatic extraction status (`Error`, `Needs review`, `Edited`, `Complete`) is always shown separately from manual validation. Manual validation is a reviewer decision; editing, normalizing, or restoring a field clears it. Validated rows show a check and the ledger summary counts them.
- **Keyboard:** Left/Right arrows move between pages when focus is not in a text control. Enter validates the invoice when focus is not in a field or on a control; Enter inside a field normalizes that field without submitting the invoice. Every control has a visible focus state.
- **Unavailable regions:** date and total have no boxes. Show “No source region” and the equivalent accessible name; never draw a placeholder box.

### Responsive behavior

- **≥1280px:** full ledger and side-by-side review.
- **1024–1279px:** reduce padding; preserve the side-by-side review.
- **768–1023px:** stack the review rail below the image; keep fields usable.
- **<768px:** allow deliberate horizontal scrolling for the ledger; do not crush the table into unreadable columns. Keep the image and fields usable.

The primary presentation viewport is 1280×720. Essential controls should remain visible without excessive scrolling.

## Component inventory

- `App` shell and masthead.
- `LanguageSwitch` (FR/EN, persisted).
- Service status indicator (checking, ready, model loading, model unavailable, API unavailable).
- Document intake / drop surface.
- Sequential upload queue with per-file status and elapsed time.
- Ledger table with missing/review/error states.
- Review layout with document stage, box overlay, and field legend.
- Editable field controls with reset-to-extracted and validation.
- Previous/next navigation and explicit row validation.
- Export controls: CSV download, append existing CSV, XLSX download.
- Dialogs for confirmation, unsaved-work warning, and export errors.

Stage 1 implements only the shell, masthead, language switch, service status, tokens, dictionaries, types, and API client.

## Data display rules

- Dates: `DD/MM/YYYY` in both languages.
- Money: consistent 2-decimal display, right-aligned, tabular numerals.
- Missing values: em dash or an explicit “missing” label; never invent a value.
- Review/error text: translated in the frontend. The API’s English `review`/`error` strings are raw signals, not final UI copy.
- Do not display model confidence scores.
- Only show boxes returned by the API. Company and address are available; date and total show “no source region available.”

## Export rules

- CSV: PapaParse for parsing and appending; UTF-8 with BOM for spreadsheet compatibility; preserve delimiter and header order; reject mismatched headers.
- XLSX: stateless API endpoint using `openpyxl`; workbook built in memory and returned without server-side files.
- XLSX columns: `file, page, company, date, address, total, currency, review`. Currency stays empty until the extraction contract supplies one.
- XLSX must contain true date cells formatted `DD/MM/YYYY`, true numeric total cells formatted `0.00`, and visibly highlighted review rows.
- Export rows are built from current edited browser state, never raw API responses or stale originals.

## Accessibility and interaction

- Semantic headings, tables, buttons, inputs, labels, and status messages.
- Every input has an associated visible or programmatic label.
- Every icon-only control has an accessible name and visible focus state.
- Keep focus indicators visible; use a 2px accent outline with offset.
- Do not attach global arrow/Enter shortcuts while focus is inside an input, textarea, select, or editable control.
- Use polite `aria-live` for upload progress and actionable errors; do not announce every OCR detail.
- Respect `prefers-reduced-motion`.
- Do not communicate review state by color alone.

## Implementation notes

- CSS variables live in `src/styles/tokens.css`.
- Tailwind theme mappings live in `src/index.css` under `@theme inline`.
- Use `font-display`, `font-sans`, and `font-mono` utilities; use `bg-paper`, `text-ink`, `border-rule`, `text-field-company`, etc.
- Google Fonts are loaded with `display=swap` and robust local fallbacks. A font network failure must not break layout.
- No UI kit, state-management framework, router, or charting library.
- French is the default locale; the selected locale is stored in `localStorage` under `invoice-extractor.locale`.
