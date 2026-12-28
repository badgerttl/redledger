# RedLedger improvement roadmap

Hardening branch: `improve/redledger-phased-hardening`. UI refinement branch:
`design/professional-ui`. Existing user changes to Dockerfile,
Compose and WSTG download script are preserved. Use synthetic fixtures only.

## Phase 1 — correctness and data protection (completed; deployment setup required)

- [x] Reproduce excluded finding leakage through the FastAPI application.
- [x] Freeze selected findings, exclusions, evidence and revision metadata; serve
  preview, Markdown, HTML and actual PDF from one stored revision.
- [x] Permit empty reports; retain earlier revisions after edits and regeneration.
- [x] Escape HTML, sanitize Markdown rendering, restrict PDF resource retrieval.
- [x] Verify evidence bytes/captions survive edits and deletion; browser functional
  checks at 1440px and 390px, including load errors. Existing narrow layout needs Phase 2.
- [x] Inventory all persisted tables/files; private SQLite recovery round trip.
- [x] Versioned private recovery manifests, integrity checks, new-directory restores,
  missing-file rejection and legacy ZIP path/size validation with rollback.
- [x] Separate complete private recovery from allowlisted aggregate-only sanitized sharing.
- [x] Local/OIDC authentication, engagement authorization, secret protection, restricted CORS,
  audit events, explicit opt-in AI data sharing; preserve loopback default.
- [x] Phase acceptance: 21 backend tests, desktop/narrow browser workflows, production
  build and zero npm advisories; limitations
  documented before beginning Phase 2.

## Phase 2 — UI and UX (completed)

- [x] Status dashboard: scope/timeline/severity/readiness/remediation/activity.
- [x] Engagement, Work, Delivery and Reference/Settings navigation; direct Scope;
  URL-synchronized engagement context.
- [x] Responsive density, accessible controls and loading/empty/error states.
- [x] Split-pane findings, persistent filters/views/columns, bulk actions, keyboard
  navigation and unsaved-change protection.
- [x] Acceptance: desktop and narrow browser tests; dedicated views retained.

## Phase 3 — engagement lifecycle (completed)

- [x] Remediation ownership/dates/tickets/disposition/retest/results/evidence/history.
- [x] Evidence library: captions/dates/hashes/redacted derivatives, original retention.
- [x] Report workspace: templates/branding/readiness/sign-off/history/content audience.
- [x] Acceptance: lifecycle, evidence retention and report audience integration tests.

## Phase 4 — engineering and release (completed)

- [x] Versioned additive migrations and tested original-schema upgrades/restores.
- [x] Pinned multi-platform base images, hash-locked dependencies, offline guide
  inputs, non-root execution, read-only source, health checks and permissions.
- [x] Backend/frontend CI covering parity, restore, authorization, retention and UI.
- [x] Synthetic demo, screenshots, walkthrough, README, changelog and deployment docs.
- [x] Clean hash-locked installation: 39 backend tests; seven browser suites at
  desktop/narrow sizes; production build; zero npm advisories; self-hosted fonts.
- [x] AMD64 image: default UID and host-UID bind mounts, original/derivative evidence,
  immutable report bytes, restart and complete private backup/restore through HTTP.
- [x] Native ARM64 and AMD64 image builds and runtime verification passed in
  [GitHub Actions run 1](https://github.com/badgerttl/redledger/actions/runs/52213809245), including restart and private backup/restore.
  The feature branch was published with user approval. No production data was
  accessed, no deployment was performed, and no privileged emulation was installed.

## Current validation and remaining risks

- Backend suite: report exclusion parity with real PDF text extraction, immutable
  revisions and evidence, zero findings, cross-engagement revision lookup,
  recovery round trip and restored API download, corruption rejection, missing
  files, path remapping, legacy import compatibility and rollback, opt-in AI,
  CORS defaults and SPA directory boundaries.
- Frontend: production Vite build; Chromium functional checks at 1440px/390px.
  Browser script requires an explicitly isolated synthetic application.
- Dependencies: patched Vite/editor/router and transitive inputs; npm audit reports
  zero advisories. Build/runtime/browser checks pass.
- Phase 2 browser checks pass at 1440px and 390px: navigation, dashboard, saved
  views, columns, keyboard, bulk status, unsaved edits, and report regressions.
  Saved views are scoped to account/engagement in this browser; narrow panes stack.
- Identity model selected by the user: both local accounts and OIDC/SSO. Implemented
  with administrator provisioning, viewer/editor memberships and no email linking.
- Private legacy transfer remains incomplete and announces omissions. Complete
  recovery is offline; sanitized sharing deliberately contains aggregate counts only.
- Recovery archives contain keys/secrets and must remain private. External key
  management is supported; a local key beside the DB does not protect volume theft.
- Compose now defaults to loopback with an explicit REDLEDGER_BIND_ADDRESS override.
  Existing registry and documentation-download edits remain preserved.
- OIDC is verified against a synthetic signed-token provider, not a real deployment.

## Phase 3 acceptance

33 backend tests pass, including immutable format parity, private recovery, lifecycle
history, evidence integrity/retention, audience selection, independent sign-off,
CSRF, asset deletion reuse boundaries, future-schema refusal and orphan quarantine.
Six browser workflows pass at 1440px/390px: reports, findings/navigation, remediation,
evidence, report workspace, and mocked AI sharing. Production build passes.
Static-image rectangle redaction is supported; other formats require reviewed
redaction. Sign-off is an application review record. Already-reused historical IDs
require private operator review; unknown orphan ownership is never guessed.

## Release validation

The final AMD64 image passed health, authentication, UI, evidence integrity and all
report formats; the same bytes survived restart and a stopped-source recovery
archive restored into a new runtime path. Disposable test containers/volumes were
removed. CI uses pinned actions and separate native AMD64/ARM64 runners.
[Run 1](https://github.com/badgerttl/redledger/actions/runs/52213809245) passed all three jobs for commit
`397d4175bd1955c5ed4139bf97573839f6b4be52`: native ARM64, native AMD64, and backend/browser
integration. All four implementation phases are accepted. Deployment remains an
operator action following the private backup and restored-copy upgrade procedure.

## Professional UI refinement — completed

- [x] Create a separate branch from the tested hardening work.
- [x] Establish neutral dark/light surfaces, restrained accents and a consistent
  scale for typography, spacing, controls and status indicators.
- [x] Integrate engagement breadcrumbs and account actions into an application
  header; refine navigation, sign-in and the engagement dashboard.
- [x] Refine finding, evidence and reporting workspaces without changing their
  APIs, stored data or existing workflows.
- [x] Preserve all four accent presets, font sizing, dark/light preferences,
  keyboard navigation, unsaved protection and responsive layouts.
- [x] Production build and eight browser suites pass against isolated FastAPI;
  design matrix covers 1440px/390px in both modes, 150% text, contrast and focus.
- [x] Review and refresh synthetic desktop/mobile screenshots and document the
  visual direction in [UI-DESIGN.md](docs/UI-DESIGN.md).

The UI branch is ready for visual review. Backend behavior and database schema
are unchanged. These checks are not a comprehensive accessibility certification.

## Visual redaction refinement

- [x] Draw multiple areas directly on the image; move and resize without entering coordinates.
- [x] Provide touch and keyboard input, undo, area removal and unsaved-change protection.
- [x] Preserve originals and verify saved pixels against scaled visual selections.
- [x] Match EXIF-oriented image coordinates; regression covers original retention.
- [x] Production build, 40 backend tests and eight browser suites pass; desktop/mobile
  review includes scaled coordinates, corner resizing, touch input and exact saved pixels.

## Code-review upload correction

- [x] Reproduce the HTTP 500 using one synthetic file through the running app.
- [x] Default uploads to application data; preserve explicit `SCAN_DIR` overrides.
- [x] Return a useful error for unavailable or unwritable upload storage.
- [x] Confirm the original upload reproduction succeeds on the test instance.
- [x] All 43 backend tests and nine browser suites pass, including real folder-picker
  uploads at 1440px and 390px.

## Built-in Semgrep scanning

- [x] Reuse repository uploads and the Semgrep results view; preserve JSON import.
- [x] Provide local scan jobs, polling, cancellation and durable restart states.
- [x] Bundle pinned runtime and versioned offline baseline; isolate source snapshots.
- [x] Bound resource usage and enforce engagement/admin authorization.
- [x] Add non-destructive migration 6 and private-recovery inventory coverage.
- [x] Production build, 50 backend tests and 10 browser suites pass, including
  actual Semgrep scans at desktop/mobile sizes and private recovery retention.
- [x] Final AMD64 container passes local scan, restart and recovery smoke checks.
  ARM64 dependency wheels are verified; native execution is configured in CI and pending.
- [x] Enable Semgrep on the synthetic test instance at port 8765; retain Ollama.

Coverage and operational limits are documented in [SEMGREP.md](docs/SEMGREP.md).

## Semgrep profiles, settings and coverage

- [x] Make official `p/default` the default profile; offer explicit `auto` and
  cached bundled fallback. Never silently substitute narrower rules.
- [x] Expose rule refresh, directory scope and resource settings in the UI.
- [x] Bundle a pinned, attributed 103-rule offline fallback.
- [x] Prove additional SQL/SSRF/traversal/command/XSS detection on synthetic JS/TS.
- [x] Show actual rule execution, skip explanations and bounded affected-path lists.
- [x] Preserve older results and mark missing historical diagnostics explicitly.
- [x] Official default/auto scans pass through FastAPI on synthetic source (1,074
  configured rules; 342 applicable Python checks). All 70 backend tests and ten
  browser suites pass, as do AMD64 container restart/recovery checks.
- [x] Official profiles cached and configurable settings enabled on port 8765;
  Ollama retained. No user-uploaded repository was scanned during validation.

## Semgrep history management

- [x] Confirm individual or bulk deletion of finished entries within one engagement.
- [x] Verify administrator access and retention of active jobs, results and files.
- [x] Verify cancellation, deletion and reload at 390px and 1440px with synthetic data.

## Diagnostics and remediation discussions

- [x] Store bounded, sanitized error details with new history records and support filtering.
- [x] Retain guided remediation questions and replies separately for each review result.
- [x] Verify API scoping, provider consent and migration using synthetic fixtures.
- [x] Check filtering and guided replies at 390px and 1440px with a mock provider.

Legacy error details cannot be reconstructed. Guided questions are superseded by
the repository-aware discussion below.

## Free-form finding investigation

- [x] Replace the question selector with an open-ended question and follow-up box.
- [x] Start with the finding, affected source excerpt and repository folder paths.
- [x] Allow read-only, on-demand searches and file reads to trace related code.
- [x] Initially add source previews and per-turn consent; superseded by direct
  sending in the chat refinement below. Requests still use local source snapshots.
- [x] Preserve engagement authorization and administrator-only repository access.
- [x] Prove cross-file route tracing, symlink isolation and provider-failure retention
  through FastAPI with synthetic repositories and a mock provider.
- [x] Validate responsive chat controls at 390px and 1440px, including consent
  reset, provider-failure retry and repository lookup history.
- [x] Run all 75 backend tests and all 11 browser suites with synthetic fixtures;
  production frontend build passes.

Limitations: tool support and answer quality depend on the configured model.
Uploaded source may differ from the scanned revision. File exclusions and lookup
budgets are disclosed in the UI and [SEMGREP.md](docs/SEMGREP.md).

## Finding chat send-button correction (superseded by direct chat)

- [x] Reproduce Send staying disabled after selecting a model and typing a question.
- [x] Make Send open the context preview and explain missing confirmation instead
  of silently disabling the action; focus missing model/question/consent controls.
- [x] Preserve explicit sharing consent and drafts after provider errors.
- [x] Verify the workflow at 390px and 1440px with a synthetic browser regression.

## Direct chat and separate conversations

- [x] Share one saved **Settings → AI chat** model across engagement, asset and
  finding chats; preserve the server-level AI enable/disable control.
- [x] Send finding messages with Enter/Send without required previews or checkboxes;
  show attached-context information separately from the send action.
- [x] Render Markdown/code and preserve complete long replies: 8,192-token requests,
  two automatic length-limit continuations, retained partials and Continue reply.
- [x] Remove the 20-reply cap while retaining bounded outgoing finding context.
- [x] Add a main-assistant conversation list, New chat, rename/delete and URL selection;
  preserve independent histories and page-session drafts when switching topics.
- [x] Add migration 9 and retain original message IDs/content/timestamps in Previous
  conversation; keep legacy chat APIs compatible.
- [x] Verify thread independence, context authorization, cleanup, legacy upgrade and
  complete private recovery through five focused synthetic backend tests.
- [x] Pass all 81 backend tests and 12 browser suites; review desktop/narrow UI.
  Add and pass a composer-visibility regression after final visual review.
- [x] Update port 8765 with the additive migration, retain existing data/provider
  configuration, save a private pre-upgrade database snapshot, and verify health.

Usage and provider limits are documented in [AI-CHAT.md](docs/AI-CHAT.md).

## Assistant scroll containment

- [x] Reproduce outer main-window scrolling with a long conversation and many topics.
- [x] Remove the fixed minimum height and contain scrolling inside messages/topics.
- [x] Keep the composer visible at 1440×900, 1280×600, 390×844 and 390×640.
- [x] Pass conversation switching, history-error and general layout browser suites;
  verify the updated frontend is served on port 8765.

## Engagement-wide assistant context

- [x] Inventory engagement records and add scoped, paginated list/search/read tools.
- [x] Cover findings, Semgrep/code-review records, imported Nmap/tool data, scope,
  assets, notes, activity, checklists, evidence metadata and report text/reviews.
- [x] Add lazy source lookup for repositories associated by engagement scans/reviews;
  preserve administrator-only library access and no-follow containment.
- [x] Stream lookup progress and answers without adding preview/checkbox steps.
- [x] Verify source route tracing, associated-repository boundaries, symlink/secret
  file exclusions and source administrator access through synthetic API tests.
- [x] Pass all 91 backend tests and 13 browser suites, including desktop/narrow
  layout, streamed lookup events, partial-reply retention and blocked remote images.
- [x] Update port 8765, verify health/new endpoint/current frontend, and retain
  existing engagement data and provider configuration without a schema change.

Coverage, permissions and retained-data limits are documented in [AI chat](docs/AI-CHAT.md).

## Semgrep SQL question/provider compatibility

- [x] Reproduce the reported generic error using a valid six-call lookup batch.
- [x] Accept larger batches while preserving the 48-lookup total budget.
- [x] Verify batch handling, budget exhaustion and safe provider error codes through
  synthetic FastAPI regressions (12 focused tests).
- [x] Verify the same question with `deepseek-v4.1-flash:cloud` against 85
  synthetic findings, including richer SQL records; provider replies succeed.
- [x] Pass all 94 backend tests and deploy on port 8765.

A retry on the user engagement was requested; its result has not yet been confirmed.

## Assistant background replies and concurrent conversations

- [x] Save each question before starting generation; keep replies running after
  navigating away, switching conversations or refreshing the page.
- [x] Permit concurrent replies in separate conversations, with independent
  progress and Stop controls and one pending reply per conversation.
- [x] Retain partial replies and mark unfinished jobs interrupted after server
  restart or restored-backup startup; never automatically resend them.
- [x] Add migration 10, scoped job APIs, duplicate-send protection, deletion
  safeguards and complete private recovery coverage.
- [x] Preserve tab drafts, shared model settings, URL selection, Markdown rendering
  and the existing desktop/narrow scroll layout.
- [x] Pass all 97 synthetic backend tests and 14 browser suites, including
  navigation during generation, concurrent replies, cancellation, recovery and
  desktop/narrow scroll containment.
- [x] Update port 8765 with a private pre-migration database snapshot; verify
  health, new API routes and the current frontend while retaining provider settings.

Generation runs in the existing single server process. The configured provider
may queue concurrent requests internally. See [AI chat](docs/AI-CHAT.md).

## Unread assistant replies

- [x] Show unread reply counts on conversation tabs and the Assistant navigation
  while working elsewhere in the current engagement, including narrow layouts.
- [x] Persist read receipts per account; opening a visible, successfully loaded
  conversation clears only its displayed replies. Background tabs do not clear them.
- [x] Verify account and engagement isolation, pending versus finished replies,
  reload persistence, legacy conversations, migration, deletion and recovery.
- [x] Pass all 100 synthetic backend tests and 15 browser suites; update port 8765
  after a private database snapshot and verify health, API and frontend delivery.
