# Gateway Control Plane — Design System

A dark-first visual system for the human-facing console that sits on top of the
`api-gateway` admin surface (`/metrics`, `/admin/cache`, `/admin/upstreams`,
`/health`, `/ready`).

- **Version:** 1.0.0
- **Tokens:** [`design-tokens.json`](design-tokens.json)
- **Reference implementation:** [`design-preview.html`](design-preview.html)
- **Scope:** the gateway is a backend service today (aiohttp, no HTML/CSS). This
  system defines how its future control plane should look and behave.

---

## 1. Principles

1. **Signal over decoration.** The console exists to answer three questions:
   *is traffic healthy, where is it going, and what is failing?* Every element
   earns its place by answering one of them.
2. **Borders before shadows.** Depth comes from 1px hairlines and surface
   steps, not floating glass cards. Shadows are reserved for overlays.
3. **Monospace for truth.** Labels, identifiers, metrics, and status text use a
   mono stack with tabular numerals. Body copy stays in the system sans stack
   for comfortable reading.
4. **Amber means attention.** One accent color. It marks focus, primary action,
   active navigation, and warnings — nothing else. Status colors are never used
   as decoration.
5. **Dense, but breathable.** Operations screens are scanned, not read. Rows are
   compact (~40px), sections are separated by hairlines, and whitespace is
   applied in a strict 4px rhythm.
6. **Accessible by construction.** Contrast, focus rings, touch targets, and
   reduced-motion behavior are part of the component spec, not a later pass.

---

## 2. Research references

| Reference | Borrowed | Rejected |
|-----------|----------|----------|
| **Kong Manager** | Status-at-a-glance overviews, HTTP status/error-rate summaries, clear empty states | Form-heavy CRUD layouts as the default view |
| **Grafana / Saga** | Semantic token roles (`success`/`warning`/`danger` with text + background pairs), border-led layering, deliberate use of one brand accent | Chart-first dashboard density for a task that is mostly tables |
| **Traefik Dashboard** | Compact service/router tables, dark default, data-dense rows | Generic blue-gray palette and rounded-everything treatment |

The differentiator: **graphite + phosphor amber**, a control-plane palette with
terminal heritage rather than another blue-purple SaaS dashboard.

---

## 3. Foundations

### 3.1 Color

Semantic roles, not raw hex, are used in components. Both themes are complete
and AA-compliant.

| Role | Dark | Light | Use |
|------|------|-------|-----|
| `bg` | `#0C0F13` | `#F6F7F9` | Page canvas |
| `bg-subtle` | `#0F1319` | `#EFF2F6` | Table headers, code blocks |
| `surface` | `#12171E` | `#FFFFFF` | Cards, panels |
| `surface-raised` | `#181E27` | `#F2F5F9` | Hover rows, inset controls |
| `border` | `#242D38` | `#DCE2E9` | Hairlines |
| `border-strong` | `#34404D` | `#C2CBD5` | Inputs, outlined buttons |
| `text` | `#E9EEF4` | `#11171E` | Primary copy |
| `text-secondary` | `#A7B3C0` | `#4A5866` | Supporting copy |
| `text-muted` | `#7D8A97` | `#5F6C79` | Labels, captions |
| `accent` | `#FFB000` | `#8A4F00` | Links, focus, active nav, icons |
| `accent-solid` | `#FFB000` | `#F0A500` | Primary button fill |
| `on-accent` | `#1A1200` | `#1A1200` | Text on primary button |
| `success` | `#57D98A` | `#146C3C` | Healthy, 2xx, recovered |
| `warning` | `#FFB000` | `#8A4F00` | Degraded, 4xx, half-open |
| `danger` | `#FF6B6B` | `#B3261E` | Down, 5xx, open circuit |
| `info` | `#6AC9E8` | `#0B6E86` | Metadata, 3xx, neutral signals |

**Contrast (verified, WCAG 2.1 relative luminance):**

| Pair | Ratio |
|------|-------|
| Dark: `text` on `bg` | 16.46:1 |
| Dark: `text-secondary` on `bg` | 9.01:1 |
| Dark: `text-muted` on `bg` | 5.45:1 |
| Dark: `accent` on `bg` | 10.48:1 |
| Dark: `on-accent` on `accent-solid` | 10.14:1 |
| Light: `text` on `bg` | 16.81:1 |
| Light: `text-secondary` on `bg` | 6.80:1 |
| Light: `text-muted` on `bg` | 5.01:1 |
| Light: `accent` on `bg` | 6.12:1 |
| Light: `on-accent` on `accent-solid` | 8.92:1 |
| Status pills (both themes) | 5.18:1 – 8.70:1 |

**Rules**

- Accent coverage target: ≤ ~10% of the viewport.
- Never place status text directly on a status-colored fill; use the tinted
  background + full-strength status text pairs.
- Never use `danger` for destructive decoration; only for failure and
  destructive action.
- Do not introduce new hex values in components. Add a semantic token instead.

### 3.2 Typography

Two stacks, each with a job:

- **Mono** — `ui-monospace, "Cascadia Code", "JetBrains Mono", "SF Mono",
  Menlo, Consolas, monospace`: display headings, eyebrows, labels, identifiers,
  metrics, table numerics. Uppercase only at micro sizes.
- **Sans** — `system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue",
  Arial, sans-serif`: body copy, helper text, inputs.

| Token | Size / line | Weight | Notes |
|-------|-------------|--------|-------|
| `display` | 32 / 38 | 600 | Mono, page titles only |
| `h1` | 24 / 30 | 600 | Mono, section titles |
| `h2` | 18 / 24 | 600 | Mono, panel titles |
| `body` | 14 / 22 | 400 | Sans |
| `small` | 12 / 18 | 400 | Sans, helper text |
| `micro` | 11 / 16 | 500 | Mono, uppercase, `0.08em` tracking |
| `data` | 13 / 20 | 400 | Mono, tabular numerals |

**Rules:** never go below 11px; use `font-variant-numeric: tabular-nums` for
all metrics and table numbers; reserve uppercase mono for labels ≤ 12px.

### 3.3 Spacing

4px base scale. Only these steps: `4, 8, 12, 16, 24, 32, 48, 64`.

| Token | px | Typical use |
|-------|----|-------------|
| `space-1` | 4 | Icon-to-label, badge padding |
| `space-2` | 8 | Control inner gaps |
| `space-3` | 12 | Card padding (compact), grid gap |
| `space-4` | 16 | Default padding, table cells |
| `space-5` | 24 | Panel padding, section sub-gaps |
| `space-6` | 32 | Section padding |
| `space-7` | 48 | Section rhythm |
| `space-8` | 64 | Page-level rhythm |

### 3.4 Radius, borders, elevation

- Radius: `2px` (badges), `4px` (buttons/inputs/code), `6px` (cards/tables),
  `8px` (overlays), `999px` (pills/meters). Nothing larger.
- Borders: `1px` hairlines; `3px` only for alert rails and active indicators.
- Elevation: surfaces are flat. The only shadow is the overlay shadow
  (`0 16px 40px rgba(0,0,0,.45)` dark / `rgba(17,23,30,.18)` light) used by
  toasts, menus, and dialogs.
- Focus: `0 0 0 2px bg, 0 0 0 4px accent` (or a 2px accent outline with 2px
  offset). Focus must never be removed.

### 3.5 Motion

- Durations: `120ms` (fast: hover, focus), `180ms` (base: toggles), `240ms`
  (slow: overlays).
- Easing: `cubic-bezier(0.2, 0.8, 0.2, 1)`.
- Animate only `background-color`, `border-color`, `color`, `opacity`, and
  `transform` (≤ 6px). No scroll-triggered choreography.
- Respect `prefers-reduced-motion: reduce` by disabling transitions and smooth
  scrolling.

### 3.6 Layout & breakpoints

- Top bar: 56px, sticky. Rail: 220px, sticky. Content max-width: 1160px.
- Breakpoints: `560px`, `760px`, `980px`, `1100px`.
- Below 980px the rail becomes a horizontal, scrollable section switcher.
- Tables always live in an `overflow-x: auto` wrapper; never clip data.

---

## 4. Components

### 4.1 Buttons

| Variant | Fill | Text | Border | Use |
|---------|------|------|--------|-----|
| Primary | `accent-solid` | `on-accent` | none | One per view: flush cache, apply |
| Secondary | transparent | `text` | `border-strong` | Adjacent actions |
| Ghost | transparent | `text-secondary` | none | Tertiary / inline |
| Danger | transparent | `danger` | `danger` | Destructive actions only |

Heights: `36px` default, `44px` for primary touch contexts. Mono 12px/600,
`0.04em` tracking. Hover changes fill or border color only; focus uses the ring;
disabled drops to 45% opacity with `not-allowed`.

### 4.2 Inputs

- Label: mono 11px uppercase, `text-muted`, 6px above the field.
- Field height 36px, `bg-subtle` fill, `border-strong` border, `4px` radius.
- Focus: border becomes `accent` + 3px `selection` glow; no outline removal.
- Placeholder: `text-muted`. Invalid: `danger` border + 12px message below.
- Search fields include a 16px leading icon and 32px left padding.
- Switch/checkbox: 32×18px track, `accent-solid` when on, 44px hit area.

### 4.3 Status pills

Dot + label, mono 11px, pill radius, tinted background, full-strength status
text. Variants: `ok`, `warn`, `danger`, `neutral`.

**Never rely on color alone** — the label ("Healthy", "Circuit open") carries
the meaning.

### 4.4 Alerts

Left rail 3px in the status color, `surface` background, 14–16px padding.
Title is mono 13px/600; body is 13px `text-secondary`. Max one alert per
failure class; link to the affected upstream or action.

### 4.5 Tables

- Header: `bg-subtle`, mono 11px uppercase, `0.1em` tracking, `text-muted`.
- Rows: 40–44px, `1px` bottom border, hover `surface-raised`.
- Numeric columns right-aligned, mono, tabular numerals.
- IDs and URLs use mono 12px; ellipsize with `text-overflow` + full value in
  `title`.
- Status columns use pills, not colored text alone.

### 4.6 Metric cards

Label (micro mono, muted) → value (mono 28px, tabular) → delta (mono 11px,
status color) → optional 28px sparkline. One card per question: throughput,
latency, errors, cache hit rate.

### 4.7 Code and toasts

- Code: `bg-subtle`, 1px border, 12.5px mono, 1.7 line-height; comments muted.
- Toast: bottom-right, `surface-raised`, overlay shadow, 3px accent left rail,
  auto-dismiss 1.6s, `role="status"` live region.

---

## 5. Patterns

- **Overview:** four metric cards, then a 2-column row (rate-limit meter +
  circuit summary), then upstream health table. No charts larger than a
  sparkline.
- **Upstream health:** table of URL, circuit state, requests/min, p95, error
  rate, last failure. Circuit state drives row emphasis, never row color fill.
- **Rate limits:** remaining/limit label, single meter, reset countdown, and the
  key identity in mono. Over-limit state swaps the meter to `danger`.
- **Request log:** method badge, path, status, latency, request id, cache
  result. Most recent first; 50 rows max; filter field above.
- **Empty states:** one sentence of cause + one action ("No cached responses —
  GET traffic will populate the cache."). No illustrations.

---

## 6. Accessibility

- Contrast: all text pairs pass AA (see §3.1); status pills are 5.18:1+.
- Focus visible on every interactive element, 2px accent ring, 2px offset.
- Touch targets: 44×44px minimum for primary/touch controls; 36px desktop
  controls are acceptable for pointer-only density.
- Status is encoded by dot + text, never color alone.
- Tables use real `<table>` semantics with `<th scope="col">` and captions
  (visually hidden when redundant).
- Live regions: throttling/rate-limit state changes and toasts announce via
  `role="status"`.
- Reduced motion supported globally.
- Skip link as the first focusable element.
- Dark and light themes both ship; theme toggle exposes `aria-pressed`.

---

## 7. Anti-slop guardrails (Mode 3)

Reject any of the following:

- Purple→blue gradients, gradient text, or gradient buttons.
- Glassmorphism / backdrop blur cards with no functional purpose.
- Rounded corners above 8px on rectangular surfaces.
- Decorative scroll animations, parallax, or hover tilt.
- Generic centered hero over a stock gradient.
- Icon soup: more than one icon per action, or icons without labels in tables.
- Neon glows, drop shadows on every card, or multiple accent colors.
- Emoji used as UI iconography.
- Fonts below 11px or body text in all-caps.

This system stays flat, bordered, mono-labeled, and single-accent.

---

## 8. Implementation

```css
:root {
  --bg: #0c0f13;
  --surface: #12171e;
  --border: #242d38;
  --text: #e9eef4;
  --text-muted: #7d8a97;
  --accent: #ffb000;
  --accent-solid: #ffb000;
  --on-accent: #1a1200;
  --success: #57d98a;
  --danger: #ff6b6b;
  --font-mono: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;
  --space-4: 16px;
  --radius-md: 6px;
  --ease: cubic-bezier(0.2, 0.8, 0.2, 1);
}
```

- Components consume **semantic** tokens only; primitives live in
  `design-tokens.json` for tooling.
- One accent per view. One primary button per view.
- When adding a component, define its states (default, hover, focus, disabled,
  loading, error) before styling happy paths.

**File map**

| File | Purpose |
|------|---------|
| `DESIGN.md` | Rationale, rules, component specs, accessibility |
| `design-tokens.json` | Machine-readable tokens for both themes |
| `design-preview.html` | Self-contained interactive reference page |

---

## 9. Future audit rubric (Mode 2)

When a console UI exists, score 0–10 per dimension:

| Dimension | 10/10 looks like |
|-----------|------------------|
| Color consistency | Only semantic tokens; accent ≤ 10% of viewport |
| Typography hierarchy | Mono display/labels, sans body, no size below 11px |
| Spacing rhythm | Only 4/8/12/16/24/32/48/64 steps |
| Component consistency | Pills/buttons/inputs match §4 exactly |
| Responsive behavior | Rail collapses at 980px; tables scroll, never clip |
| Dark mode | Both themes complete, AA, no hardcoded colors |
| Animation | ≤ 240ms, functional only, reduced-motion honored |
| Accessibility | AA contrast, visible focus, 44px targets, semantic tables |
| Information density | One question per panel; no duplicate metrics |
| Polish | Hover/focus/disabled/loading/empty states all defined |
