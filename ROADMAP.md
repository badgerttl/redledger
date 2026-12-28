# RedLedger improvement roadmap

Work branch: `improve/redledger-phased-hardening`. Existing user changes to Dockerfile,
Compose and WSTG download script are preserved. Use synthetic fixtures only.

## Phase 1 — correctness and data protection (in progress)

- [x] Reproduce excluded finding leakage through the FastAPI application.
- [x] Freeze selected findings, exclusions, evidence and revision metadata; serve
  preview, Markdown, HTML and actual PDF from one stored revision.
- [x] Permit empty reports; retain earlier revisions after edits and regeneration.
- [x] Escape HTML, sanitize Markdown rendering, restrict PDF resource retrieval.
- [ ] Complete evidence retention and frontend regression verification.
- [ ] Inventory every persisted table and filesystem location; round-trip all data.
- [ ] Version and validate recovery archives, enforce integrity and reject omissions.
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
