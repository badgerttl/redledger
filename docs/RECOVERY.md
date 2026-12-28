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
scan_jobs, scan_job_files, semgrep_results, semgrep_scans, chat_messages, chat_threads,
chat_runs, chat_thread_reads, report_revisions,
auth_users, auth_sessions, engagement_members, audit_events, login_throttle and
schema_migrations.
Associations: finding_asset, finding_tool_output, asset_tag, finding_tag,
tool_output_tag, note_tag, credential_asset.

Files: local `.secrets/` recovery keys, SQLite database, uploads (evidence and attachments), legacy reports,
persisted scan files and other DATA_DIR files. Report revisions include rendered
PDF/HTML/Markdown and their source snapshots in SQLite. Dependency caches and
built frontend assets are deployment inputs, not engagement data.

Assistant questions and partial replies live in `chat_messages`; `chat_runs`
retains their generation status. Restored pending replies are marked interrupted
on startup and are not automatically sent to the provider again.

The existing engagement export/import is a separate legacy transfer format and
is not a full private recovery backup. Never treat its ZIP as sanitized sharing:
it contains secrets. Its incomplete record coverage remains tracked in ROADMAP.

Externally injected encryption/session keys are not stored in DATA_DIR and must
be recovered from the external secret manager. Restore preserves all tables,
including accounts and memberships; revoke old sessions after disaster recovery.

## Legacy orphan records

Migration 5 preserves records whose asset or chat context no longer exists in
`retention_quarantine`. This prevents a later SQLite ID reuse from exposing old
chat, notes, or credential associations to a different engagement. Original
table names, keys, complete row values, reasons and timestamps are retained;
ambiguous live associations are removed or detached in the same transaction.
Evidence files and retained credential, finding and tool-output content are not
deleted. Startup logs only the count quarantined, never record contents.

The quarantine has no ordinary API/export surface. A complete private recovery
backup includes it automatically. Administrators should inspect a private
restored copy and establish original ownership from independent records before
manually restoring a relationship; do not assign records solely because an ID
now exists. This migration cannot reliably recognize IDs that were already
reused before the upgrade. It does not guess ownership or silently discard those
historical records. Existing databases should be privately backed up before
upgrade, as described above.

### Restoring for a container mount

The physical restore directory and the path seen by the running application can
be different. When restoring on the host for the standard `/app/data` container
mount, pass both paths explicitly:

```bash
python -m backend.recovery restore --archive /private/redledger.zip \
  --destination /private/new-redledger-data --runtime-data-dir /app/data
```

The destination must be new. The restore verifies the archived files at that
physical location, then stores `/app/data/...` references for the future container.
Mount that directory at `/app/data` and set its runtime UID/GID as described in
[deployment](DEPLOYMENT.md). Do not start a host process with this directory as
`DATA_DIR`; its stored paths intentionally target the container mount. Without
`--runtime-data-dir`, file references use the physical destination as before.

Restored originals, redacted derivatives, verification references and reviewer
sign-offs are covered by the application-entry recovery tests. A failed engagement
deletion transaction preserves its evidence files; file cleanup begins only after
the database deletion commits.
