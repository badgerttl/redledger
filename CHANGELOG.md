# Changelog

## Unreleased

- Fix excluded findings reappearing in HTML and PDF report downloads.
- Store append-only report revisions with frozen Markdown, HTML, PDF and source
  metadata. Downloads may select a revision; existing Markdown artifacts remain
  available when no revision exists.
- Allow reports with no findings. Preview creates a frozen revision that downloads
  reuse; generating again creates a new revision.
- Sanitize rendered Markdown, escape HTML fields and restrict PDF resource loading.
