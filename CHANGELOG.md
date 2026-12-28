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
