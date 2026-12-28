# Changelog

## Unreleased

- Fix excluded findings reappearing in HTML and PDF report downloads.
- Store append-only report revisions with frozen Markdown, HTML, PDF and source
  metadata. Downloads may select a revision; existing Markdown artifacts remain
  available when no revision exists.
- Allow reports with no findings. Preview creates a frozen revision that downloads
  reuse; generating again creates a new revision.
- Sanitize rendered Markdown, escape HTML fields and restrict PDF resource loading.

- Add offline private recovery archives with versioned manifests, per-file hashes,
  complete SQLite table inventories and non-overwriting restores.
- Reject unsafe, oversized or incomplete legacy ZIP imports; roll back copied
  evidence and database changes if report restoration fails.
- Require explicit AI opt-in, restrict default CORS and constrain SPA file serving.
- Label legacy transfers as private and incomplete; document recovery procedures.

- Add local Argon2 accounts and OIDC/PKCE sign-in, opaque revocable sessions,
  CSRF protection and administrator-managed viewer/editor engagement access.
- Encrypt credentials, mask ordinary responses, audit explicit reveal, and prevent
  passwords/provider error bodies/query credentials from appearing in responses/logs.
- Add versioned migration tracking and deployment/recovery-key documentation.
- Add allowlisted aggregate-only sanitized sharing separate from private transfers.
- Patch frontend dependencies; dependency audit reports zero advisories.
- Restore loopback Compose binding by default with an explicit environment override.

- Group navigation, expose Scope and synchronize the current engagement with URLs.
- Replace repeated dashboard tables with readiness/remediation/status summaries.
- Add responsive navigation, a split-pane finding editor, saved views, configurable
  columns, persistent filters, keyboard row controls and unsaved-change guards.

### Phase 3 — lifecycle and delivery

- Added remediation ownership, due dates, ticket references, disposition, retest
  results, verification evidence, and append-only lifecycle history.
- Added a central evidence library with integrity checks, capture dates, multiple
  finding links, original retention, static-image redaction and archive/restore.
- Added executive/technical report templates, text/color branding, explicit client
  and internal content selection, readiness checks, version history and independent
  reviewer sign-off. All formats remain frozen to the selected revision.
- Fixed legacy preview generation CSRF, older redacted-copy selection, asset cycles,
  and deleted-asset chat/association leakage through reused IDs. Legacy orphaned
  records are preserved in private quarantine instead of reassigned.
- Added asset-context AI consent and corrected provider/storage disclosures.

### Phase 4 — release engineering

- Added hash-locked dependencies, verified offline guide inputs, additive upgrade
  tests from the original schema, and disposable application/browser test runners.
- Added non-root read-only container defaults, health checks, pinned multi-platform
  base images and Debian inputs, and native AMD64/ARM64 CI smoke jobs.
- Added container-runtime path mapping for private restores, retained sign-off and
  derivative recovery tests, atomic deletion file handling, and visible chat errors.
- Added an isolated synthetic demonstration and screenshot/deployment walkthroughs.

### Professional interface refinement

- Introduced neutral dark/light surfaces, restrained accents, consistent controls,
  accessible status colors and reduced-motion support. Existing theme preferences remain.
- Integrated account actions and engagement breadcrumbs into a dedicated header;
  refined desktop navigation, the mobile drawer and the sign-in screen.
- Redesigned engagement overview, findings, evidence and report workspace layouts
  while retaining existing workflows and dedicated views.
- Added a design acceptance matrix for both modes and viewport sizes, accent contrast,
  enlarged text, keyboard navigation and visible loading/empty/error states.

### Visual evidence redaction

- Replace manual pixel coordinates with direct drawing, moving and corner resizing.
  Support multiple areas, touch input, undo/removal and keyboard adjustments.
- Protect unsaved selections and keep the original evidence unchanged. Saved PNGs
  contain solid black pixels in the selected regions.
- Align redaction coordinates with EXIF-oriented image display, covered by a
  synthetic regression alongside exact pixel checks at desktop/mobile widths.

### Local code-review folder uploads

- Resolve the default upload directory under application data instead of assuming
  Docker's `/app/data/scan`. Preserve explicitly configured `SCAN_DIR` locations.
- Return actionable storage errors when directory creation or file writes fail.
- Cover the default, explicit overrides, denied storage and the browser folder picker
  with synthetic regression fixtures. No AI analysis is invoked by these tests.

### Built-in local Semgrep scanning

- Upload/select source folders and start bounded background scans from the Semgrep
  tab, with status, cancellation, failure/partial reporting and durable history.
- Bundle an original, versioned offline baseline and isolated hash-locked Semgrep
  runtime; preserve JSON import and existing AI review workflows.
- Retain existing results, deduplicate repeat matches, protect source boundaries,
  and add migration 6 plus backup/restore and authorization coverage.

### Semgrep profiles, settings and scan diagnostics

- Make official `p/default` the normal profile; offer explicit `auto`, private
  versioned caching and rule refresh. Keep an attributed 103-rule offline fallback.
- Expose scope, timeout, file/repository size, worker and memory controls in the UI;
  record those settings for each run and remove the narrow extension allowlist.
- Validate SQL injection, SSRF, traversal, command injection and XSS in invented
  JavaScript/TypeScript fixtures; preserve existing scan results and JSON imports.
- Show configured versus executed checks, provenance, skip reason totals and up
  to 200 affected paths. Distinguish excluded directories from skipped files.
- Migration 7 retains old scan history without inventing missing diagnostics.

### Error details and guided remediation

- Added searchable diagnostic categories and locations to new scan history.
- Added per-result remediation discussions with a message preview, model choice
  and consent before every request. Migration 8 preserves existing results.

### Free-form finding investigation

- Replace fixed questions with free-form chat and follow-ups for each Semgrep result.
- Start with the finding, affected source excerpt and folder paths; provide read-only
  repository search/read tools for tracing routes, callers and related files.
- Add explicit context previews, source-change detection, lookup history and
  administrator-scoped repository sharing. Preserve existing discussions.

- Fix the finding chat Send button silently staying disabled behind preview and
  sharing prerequisites. Send now opens the preview and displays the missing
  step, with keyboard focus for required controls and errors beside the button.

### Direct chat and separate assistant conversations

- Move chat model selection to **Settings → AI chat**, shared by the engagement
  assistant, asset assistant and finding discussions. Preserve server-level AI opt-in.
- Replace required finding previews and per-message sharing checkboxes with direct
  Send/Enter and a normal conversation layout. Optional asset context remains optional.
- Render finding replies as Markdown and code blocks; raise the output allowance
  to 8,192 tokens and follow provider-reported truncation with up to two automatic
  continuations. Retain useful partial answers and offer Continue reply when needed.
- Remove the finding conversation's 20-reply cap while retaining bounded outgoing context.
- Add multiple named conversations to the engagement assistant, with New chat,
  independent histories, rename/delete and URL selection. Migration 9 preserves
  existing messages in Previous conversation and retains legacy API compatibility.
- Include new conversations in private recovery and asset/engagement deletion cleanup;
  verify authorization, upgrade and restore with synthetic fixtures.

- Fix outer-page scrolling in the Assistant at shorter window heights. Keep the
  composer visible, scroll messages and topics independently, and use a compact
  horizontal topic list on narrow screens.

### Engagement-aware assistant

- Connect main-assistant conversations to engagement-scoped scope, assets, findings,
  imported tool outputs including Nmap, Semgrep results, code reviews, notes,
  evidence metadata, report text/reviews and related records through paginated tools.
- Add read-only source listing/search/reading for associated Semgrep and AI-review
  repositories, allowing route tracing without sending the whole repository upfront.
- Stream grounded replies and lookup progress; preserve direct Send and shared model
  settings. Keep unrelated conversations, credential secrets and unassociated source
  out of context, with administrator-only access to the shared repository library.
- Document retained-data limitations, including historical Nmap XML truncation,
  binary evidence exclusions, source budgets and incomplete lookup coverage.
- Preserve partial assistant replies on provider interruptions, and prevent automatic
  fetching of model-generated image URLs in chat.

- Fix valid larger tool-call batches being rejected as unusable assistant replies.
  Retain the 48-lookup total budget while accepting batches larger than four.
- Distinguish provider timeouts, empty replies and malformed streams using safe
  diagnostic codes without exposing prompts or provider error bodies.

### Background assistant conversations

- Save questions immediately and generate replies independently of the Assistant
  page. Navigate away, reload or ask in another chat while replies are pending.
- Show per-conversation progress and cancel only the selected reply. Retain
  partial answers and tab drafts, with duplicate-send protection for retries.
- Add migration 10 for durable generation status, engagement-scoped access,
  deletion safeguards and private recovery. Interrupted server jobs retain
  messages and are never automatically resent to the provider.

### Unread assistant replies

- Show unread reply badges on conversations and a total in the current
  engagement's Assistant navigation, including when working in other sections.
- Keep read receipts per account across reloads. Mark only loaded replies in
  the visible conversation read; background tabs and pending replies stay distinct.
- Add migration 11 and include read receipts in private recovery and deletion
  cleanup without changing existing messages.
