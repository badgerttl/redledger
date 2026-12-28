# Private recovery backups

Stop the container before backup so database records and uploaded files cannot
change independently during capture. Keep recovery archives private: they contain
credentials, settings, chat messages and original evidence. Archive permissions
are owner-only; use an encrypted filesystem or established encrypted backup tool
for storage and transfer. Integrity hashes detect corruption, not a maliciously
replaced archive. Restore only trusted archives.

```sh
python -m backend.recovery backup --data-dir /path/to/data --output /safe/private.zip
python -m backend.recovery restore --archive /safe/private.zip --destination /new/data
```

Restore refuses existing destinations. Validate the restored application with
`DATA_DIR=/new/data` before switching the container's data mount. Retain the old
volume for rollback. Restore never overwrites the active database. Paths to
screenshots and persisted scan inputs are remapped to the new data directory.
Missing referenced files, external file references, symlinks, corrupted payloads,
unknown archive versions and inconsistent database inventories fail explicitly.

The version 1 private recovery format contains a SQLite backup, every regular
file under DATA_DIR, and an inventory with table row counts and SHA-256 hashes.
Every table is included automatically, including future/additional tables.

## Persisted inventory

Database tables: engagements, scopes, scope_entries, assets, notes,
finding_notes, engagement_notes, tool_outputs, screenshots, findings,
credentials, checklist_items, activity_logs, settings, tags, code_review_results,
scan_jobs, scan_job_files, semgrep_results, chat_messages, report_revisions,
auth_users, auth_sessions, engagement_members, audit_events, login_throttle and
schema_migrations.
Associations: finding_asset, finding_tool_output, asset_tag, finding_tag,
tool_output_tag, note_tag, credential_asset.

Files: local `.secrets/` recovery keys, SQLite database, uploads (evidence and attachments), legacy reports,
persisted scan files and other DATA_DIR files. Report revisions include rendered
PDF/HTML/Markdown and their source snapshots in SQLite. Dependency caches and
built frontend assets are deployment inputs, not engagement data.

The existing engagement export/import is a separate legacy transfer format and
is not a full private recovery backup. Never treat its ZIP as sanitized sharing:
it contains secrets. Its incomplete record coverage remains tracked in ROADMAP.

Externally injected encryption/session keys are not stored in DATA_DIR and must
be recovered from the external secret manager. Restore preserves all tables,
including accounts and memberships; revoke old sessions after disaster recovery.
