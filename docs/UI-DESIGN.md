# Interface design acceptance

The visual redesign preserves existing routes, engagement context, workflow
controls, four accent presets, dark/light modes and browser-local font sizing.
It is reviewed through the production React build served by FastAPI, with
synthetic fixtures only. No screenshot or browser test uses an existing data
directory.

## Visual direction

- Neutral slate surfaces in dark mode and cool white surfaces in light mode.
  Accent color identifies selected navigation and primary actions; decorative
  background gradients and strong glow effects are removed.
- An integrated header keeps engagement context and account actions separate
  from page content. Navigation uses quieter icons, clear groups and a compact
  engagement selector; its mobile drawer retains keyboard focus management.
- A shared spacing and type scale establishes page titles, section labels,
  metrics and supporting text. Buttons, inputs, tables and badges use consistent
  corners, borders and interaction states.
- The dashboard starts with a compact summary and then separates findings,
  scope, delivery checks and recent activity. Finding details read as one
  document alongside the list; report preparation and delivery are clearly grouped.
- Existing Crimson, Blue, Green and Slate preferences remain available with
  contrast-tested accent values. Font-size and dark/light preferences are retained.
  The same self-hosted font families continue to be used.

No backend schema, account provisioning, report artifacts or engagement records
are changed by this UI branch.

## Objective checks

`frontend/tests/design-browser.cjs` adds four design contexts: desktop 1440px
and narrow 390px, each in dark and light mode. Each context checks:

- Labeled sign-in fields, disabled loading state, keyboard submission and visible
  keyboard focus.
- A semantic workspace header, skip-to-content target, desktop navigation
  collapse, and mobile navigation focus containment/Escape restoration.
- Every existing accent preset remains distinct and survives reload. Color mode
  changes survive reload. Font sizing remains available from 100% to 150%, with
  disabled controls at the limits and no narrow-screen overflow at the maximum.
- Primary button text/background contrast is at least 4.5:1 in every accent/mode
  combination; muted dark-mode text also meets 4.5:1 against the body background.
- Dashboard, split-pane findings, evidence and reports have no document/main
  horizontal overflow. Visible controls remain clickable rather than obscured by
  fixed headers or neighboring controls. Table-local horizontal scrolling is
  permitted where necessary to retain useful columns.
- Empty findings and a recoverable synthetic load error are visible. Retry returns
  to the actual application data. Browser errors and external font requests fail
  the check.

Screenshots are saved as `/tmp/redledger-design-<view>-<mode>-<width>.png`, including
sign-in, dashboard, enlarged text, findings, evidence, report, empty and error
states. They are review artifacts rather than brittle pixel-difference baselines.

## Running the checks

```bash
npm --prefix frontend run build
python scripts/test_browser.py
```

The runner creates and removes a dedicated synthetic server/data directory and
discovers this suite alongside the existing workflow suites. Those suites retain
the deeper report parity, evidence redaction, lifecycle, saved-view, bulk-action,
navigation, unsaved-change and AI-consent checks; the design suite does not
duplicate them.

Use `REDLEDGER_TEST_ARTIFACTS_DIR` to retain synthetic screenshots from a run.
Visual inspection of selected desktop and narrow screenshots supplements the
geometry/focus checks. These checks do not claim a complete accessibility audit
or screen-reader conformance certification.

## Status

Passed against the redesigned production build served by an isolated FastAPI
instance: all four viewport/mode contexts, all accent checks, 150% text, keyboard
and focus checks, empty/error recovery, and 32 synthetic screenshots. Desktop
dashboard, desktop light findings, narrow dark evidence and narrow light enlarged
text screenshots were also visually inspected. The existing workflow regression
suites also pass in the final integrated run: eight suites total through a fresh
isolated FastAPI instance. The production build passes. The final review also
corrected a mobile Columns menu alignment issue and saved-view field sizing.

## Visual redaction follow-up

The evidence preview now supports direct drawing, movement and corner resizing
for multiple redaction areas. Touch input and equivalent keyboard controls avoid
manual coordinate entry. Undo, removal and draft navigation protection are
available, with save controls immediately below the preview. Redactions remain
pixel-only derivatives; original files and metadata are retained. The backend
normalizes EXIF orientation in newly generated copies to match browser display.
