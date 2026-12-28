# RedLedger improvement roadmap

Work branch: `improve/redledger-phased-hardening`. Existing user changes to Dockerfile,
Compose and WSTG download script are preserved. Use synthetic fixtures only.

## Phase 1 — correctness and data protection (in progress)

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
- [ ] Separate private recovery backups from explicitly sanitized sharing.
- [ ] Authentication, engagement authorization, secret protection, restricted CORS,
  audit events, explicit opt-in AI data sharing; preserve loopback default.
- [ ] Phase acceptance: API, UI, restore and authorization tests pass; limitations
  documented before beginning Phase 2.

## Phase 2 — UI and UX (pending Phase 1)

- [ ] Status dashboard: scope/timeline/severity/readiness/remediation/activity.
- [ ] Engagement, Work, Delivery and Reference/Settings navigation; direct Scope;
  URL-synchronized engagement context.
- [ ] Responsive density, accessible controls and loading/empty/error states.
- [ ] Split-pane findings, persistent filters/views/columns, bulk actions, keyboard
  navigation and unsaved-change protection.
- [ ] Acceptance: desktop and narrow browser tests; dedicated views retained.

## Phase 3 — engagement lifecycle (pending)

- [ ] Remediation ownership/dates/tickets/disposition/retest/results/evidence/history.
- [ ] Evidence library: captions/dates/hashes/redacted derivatives, original retention.
- [ ] Report workspace: templates/branding/readiness/sign-off/history/content audience.
- [ ] Acceptance: lifecycle, evidence retention and report audience integration tests.

## Phase 4 — engineering and release (pending)

- [ ] Versioned additive migrations and tested upgrade/restore procedures.
- [ ] Deterministic AMD64/ARM64 non-root images, health checks and permissions.
- [ ] Backend/frontend CI covering parity, restore, authorization, retention and UI.
- [ ] Synthetic demo, screenshots, walkthrough, README, changelog and deployment docs.
- [ ] Acceptance: clean installation and existing-database upgrade tests; both image
  architectures verified; no real engagement data in artifacts.

## Current validation and remaining risks

- Backend suite: report exclusion parity with real PDF text extraction, immutable
  revisions and evidence, zero findings, cross-engagement revision lookup,
  recovery round trip and restored API download, corruption rejection, missing
  files, path remapping, legacy import compatibility and rollback, opt-in AI,
  CORS defaults and SPA directory boundaries.
- Frontend: production Vite build; Chromium functional checks at 1440px/390px.
  Browser script requires an explicitly isolated synthetic application.
- Dependencies: npm installation reported 46 advisories (1 critical, 37 high,
  7 moderate, 1 low). Triage and upgrades remain required before acceptance.
- Existing full-width sidebar obstructs narrow layouts; Phase 2 is still gated.
- Identity model clarification requested: local accounts, OIDC, or both. Account
  provisioning and ownership migration must be settled before authorization work.
- Private legacy transfer remains incomplete; Settings now states omissions and
  points to complete private recovery. Sanitized sharing is still pending.
- Recovery archives contain secrets and must remain private; encryption/secret
  migration and comprehensive audit events remain pending.
- User's pre-existing Compose network binding override is unchanged. Default
  deployment security and the deployment documentation still need reconciliation.
