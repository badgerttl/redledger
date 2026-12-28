# Evidence library

Open **Work → Evidence** in an engagement. Existing finding and asset attachments
appear in the library after the additive migration; original bytes remain unchanged.
New uploads accept PNG, JPEG, GIF, WebP and PDF up to 50 MB. Images are validated
and limited to 40 million pixels.

Each item retains its caption, capture date, SHA-256 integrity hash and linked
findings. You can attach one item to several findings in the same engagement.
Downloads verify the saved hash; a missing or changed file produces an explicit
error. The library also displays integrity failures. Capture dates are user-supplied
metadata, not proof of when a file was created. Legacy items use their recorded
upload date when no capture date exists.

For a static image, enter a rectangle in original image pixels and choose
**Create redacted copy**. The new PNG contains opaque black replacement pixels
and no original metadata; the original remains independently downloadable.
Create further redactions from that copy for more than one area. Inspect the
result before selecting it for a client report. Automated rectangle redaction
is intentionally limited to static images; PDFs and animated images require
separately reviewed redaction outside the application.

**Archive evidence** (including Remove in legacy attachment views) hides the item
from active attachment lists and new report selection. It does not erase the file.
Use **Include archived evidence → Restore to library** to bring it back. Deleting
an individual finding or asset removes its links while preserving evidence at the
engagement level. Explicitly deleting the entire engagement removes its evidence.
Previously generated report revisions retain their own evidence snapshots.

Private recovery backups include originals, derivatives, links and metadata.
Legacy engagement transfer packages explicitly omit the complete evidence library
and its provenance; use the private recovery procedure for complete restoration.
Sanitized sharing summaries contain no evidence. Viewer memberships can inspect
and download authorized evidence; only editors and administrators can change it.
