# Remediation and verification

Open a finding in the workspace or its dedicated page and choose **Edit**. The
remediation section records an owner, ISO due date, ticket reference, disposition,
retest date/result, verification notes, and selected evidence. Existing finding
statuses remain compatible: draft, confirmed, reported, and remediated.

Disposition is separate from status: open, accepted risk, false positive, or
duplicate. Retest results are pending, passed, failed, or inconclusive. Changing a
retest result does not automatically change status; the reviewer makes that choice.
A ticket reference is stored as text and does not contact an external ticket system.

Lifecycle edits, including bulk status updates, append a timestamped history entry
with the acting account ID and before/after values. Unrelated text edits and no-op
saves do not add misleading status events. History is read-only through the API;
older findings begin their history on the next lifecycle change. Deleting the
engagement or finding also deletes its lifecycle history under the existing deletion
workflow. Private recovery backups retain it.

Verification evidence must belong to the same engagement. The editor offers evidence
currently linked to the finding. Archiving evidence removes it from ordinary active
lists but preserves its bytes and existing verification references. Client-facing
report content still requires deliberate review; verification notes can contain
internal information.

The CSV includes current remediation fields. Use complete private recovery archives
to retain history, evidence associations and every newer record. Legacy engagement
transfers announce omissions and are not complete recovery backups.

Database migration 3 adds lifecycle columns without rebuilding or dropping existing
tables. Migrations remain idempotent and refuse a database from a newer release.
