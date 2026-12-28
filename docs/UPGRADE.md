# Upgrade and rollback

Upgrade a restored copy first. Keep the original image, data directory and keys
until the upgraded application has been verified. No migration requires deleting
an existing database or recreating its engagements.

## 1. Capture a private recovery backup

Stop the application so uploaded files and SQLite records cannot change during
capture. Build the current image without starting the application or its migrations,
then run the recovery command with the same data mount and a private backup mount:

```bash
docker compose stop redledger
docker compose build redledger
mkdir -m 700 backups
docker compose run --rm --no-deps --entrypoint python \
  -v "$PWD/data:/app/data:ro,Z" \
  -v "$PWD/backups:/backups:Z" redledger \
  -m backend.recovery backup \
  --data-dir /app/data --output /backups/before-upgrade.zip
```

The configured runtime UID must be authorized to read the existing private data
and write the backup directory. Preserve the old image reference for rollback.
The source mount is read-only; overriding the entrypoint bypasses the normal
application writability check. Adjust the source mount if your deployment uses
a different data location. Do not start the new application merely to create this backup.

For a **host-run** deployment, use its original absolute data path instead:

```bash
python -m backend.recovery backup \
  --data-dir /original/host/data --output ./backups/before-upgrade.zip
```

Run backup where stored file paths resolve: a container-created database normally
references `/app/data/...`, so backing its mounted files up directly from a different
host path will correctly fail the missing/external-reference validation. If a legacy
database fails integrity checks, preserve a private offline filesystem copy before
investigating; do not bypass validation or discard records to make an archive pass.

Use a fresh archive name for each capture; existing archives are not overwritten.
The backup includes every persisted table and data file, including local keys.
Externally managed encryption/session keys must be retained separately. Treat
archives as private recovery material, never as client-sharing packages.

## 2. Restore into a new directory

For a host-run application, use a new final data path:

```bash
python -m backend.recovery restore \
  --archive ./backups/before-upgrade.zip --destination ./restored-data
```

For a container that will mount the restored directory at `/app/data`, specify
that runtime path so stored evidence and scan-file paths match the deployed mount:

```bash
python -m backend.recovery restore \
  --archive ./backups/before-upgrade.zip --destination ./restored-data \
  --runtime-data-dir /app/data
```

The destination must not exist. The physical restore location and the path seen
inside a container are different; `--runtime-data-dir` changes stored references,
not where files are extracted. Mount `./restored-data` at `/app/data` when testing
that restored copy. Do not test a container-mapped copy as a host application with
a different `DATA_DIR`; make a separate restore for that purpose.

## 3. Configure access and ownership

If this is the first authentication-enabled startup, supply
`REDLEDGER_ADMIN_PASSWORD` (12+ characters) and optionally
`REDLEDGER_ADMIN_USERNAME`. The new administrator can access existing engagements.
If an administrator already exists, bootstrap variables do not reset it.

The image now runs non-root. Select a `REDLEDGER_UID`/`REDLEDGER_GID` that can read
and write the restored volume. Existing root-owned volumes may require an
administrator to prepare ownership on the **restored copy** before it is used.
Do not grant world-write permissions or discard key files to bypass an error.
Preserve externally managed keys across the upgrade.

AI is off by default even if an old provider URL remains configured. Re-enable it
only after reviewing the data-sharing controls. Local accounts and OIDC can
coexist; configure the provider and assign engagement memberships explicitly.

## 4. Start the new release and verify

Build/start the new release against the restored copy on a separate loopback
port. Startup creates new tables, applies additive column migrations and records
the applied versions in `schema_migrations`. Repeated startup is idempotent.
Legacy plaintext credentials are encrypted; existing encrypted data is checked
against its key. A newer-than-supported schema or a missing/wrong key stops startup.

Before switching the active mount, verify sign-in and engagement membership,
existing findings/notes, evidence downloads, a saved report revision, and a new
report. Compare expected counts and keep the original backup. Run automated
regressions only against the supplied synthetic fixtures, not real engagements.
After accepting the upgrade, point the regular service at the restored volume
and retain the old volume for the agreed rollback period.

## Compatibility and retained records

Existing engagement IDs, finding workflows, themes and dedicated views are
preserved. Legacy Markdown artifacts remain downloadable; matching historical
HTML/PDF cannot be reconstructed from an old Markdown file. Generate a new
revision explicitly when those formats are needed.

The migration ledger covers report/account tables, encrypted credentials,
remediation history, evidence metadata/links and retained legacy orphan records.
Ambiguous orphan associations are preserved in private `retention_quarantine`
records rather than guessed into a different engagement. See
[RECOVERY.md](RECOVERY.md) for the ownership limitations of historical orphan data.

Migration 10 adds persistent assistant reply jobs. Existing conversations and
message IDs remain intact. Questions are saved before generation starts, and
partial replies are saved during generation. Startup marks unfinished jobs
interrupted, including jobs captured in a restored backup; it does not resend
their contents to the AI provider automatically. The application continues to
use one server process in its single-container deployment.

Migration 11 adds per-account conversation read receipts. Existing message and
reply-job records are unchanged; private recovery backups include these receipts.

Legacy engagement ZIP import remains supported and announces omitted models;
it is not a substitute for the complete private recovery archive. Reports and
review history require the latter for full restoration.

## Rollback

Stop the upgraded application. Restore the pre-upgrade private archive into
another new directory and use the matching earlier image and keys. Do not run
older code against the upgraded database or overwrite the upgraded volume in
place. Changes made after the backup are not present in that earlier snapshot;
retain the upgraded copy so they can be reviewed and recovered deliberately.
