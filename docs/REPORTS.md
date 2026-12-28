# Report workspace

Open **Delivery → Reports** in an engagement. Choose technical or executive content,
a client-facing or internal audience, branding, included findings, and evidence.
Technical reports include descriptions and references; executive reports focus on
impact and remediation. Both use the same finding selection and immutable snapshot.
Organization, report title, footer, and accent color are configurable. Arbitrary HTML
or external resources are not accepted as branding.

**Client-facing** excludes engagement and finding notes. **Internal** can explicitly
include those notes. Neither mode automatically detects secrets written into finding
text, captions, or screenshots: review the chosen content before delivery. Credentials
and chat history are not report content.

Automatic evidence selection chooses the latest active redacted derivative for each
original when producing client reports, without including older redactions alongside
it. Internal reports include active linked evidence. Custom selection includes exactly
the checked evidence, including originals if deliberately chosen. Evidence must belong
to an included finding. Missing or altered evidence blocks generation; disable evidence
or repair it before proceeding. A zero-finding report is valid.

Use **Check readiness** to validate scope, client details, finding completeness/status,
and selected evidence availability and integrity. Editorial omissions are warnings;
evidence failures block generation. Readiness does not substitute for a human review.

**Preview** creates a saved revision when no revision is selected. **Generate Report**
always creates a new revision from current controls. Preview, Markdown, HTML and PDF
then read that same revision, including frozen evidence bytes and metadata. **Version
history** selects existing revisions without regenerating them. Later finding edits,
evidence removal, template changes, or branding changes cannot alter those files.

A different engagement editor or administrator can approve a revision or request
changes, with a comment. Review records are append-only, associated with that exact
revision, and retain reviewer identity and time. The latest decision is shown alongside
prior decisions. Sign-off does not rewrite the immutable report or constitute a digital
signature. A revised report needs a new review; older reviews remain attached to their
original version. Legacy revisions without a recorded author must be regenerated
before independent review is available.

Private recovery backups include report revisions and review records. Legacy transfer
packages are incomplete recovery artifacts; use the documented private recovery tool
when preserving full history.

Legacy clients that ask the GET preview endpoint to generate a first report or apply
`excluded_ids` must send the session's `X-CSRF-Token` header and a trusted Origin when
present. Without it the request is rejected before creating a revision. Reading an
existing revision, including the latest saved preview, remains a read-only GET and
does not require a CSRF header. New integrations should use POST to generate, then
GET with the returned revision ID to preview or download.
