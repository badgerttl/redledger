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
