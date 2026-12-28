# RedLedger improvement roadmap

Work branch: `improve/redledger-phased-hardening`. Existing user changes to Dockerfile,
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

## Phase 2 — UI and UX (in progress)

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
- Dependencies: patched Vite/editor/router and transitive inputs; npm audit reports
  zero advisories. Build/runtime/browser checks pass.
- Existing full-width sidebar obstructs narrow layouts; this is the first Phase 2 fix.
- Identity model selected by the user: both local accounts and OIDC/SSO. Implemented
  with administrator provisioning, viewer/editor memberships and no email linking.
- Private legacy transfer remains incomplete and announces omissions. Complete
  recovery is offline; sanitized sharing deliberately contains aggregate counts only.
- Recovery archives contain keys/secrets and must remain private. External key
  management is supported; a local key beside the DB does not protect volume theft.
- Compose now defaults to loopback with an explicit REDLEDGER_BIND_ADDRESS override.
  Existing registry and documentation-download edits remain preserved.
- OIDC is verified against a synthetic signed-token provider, not a real deployment.
