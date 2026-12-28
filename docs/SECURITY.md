# Authentication, access and private data

The default deployment remains a single loopback-bound container. Authentication
is required for API access, including reports and attachment downloads. Do not
publish plain HTTP directly to a network. For remote access, terminate TLS at a
trusted reverse proxy and configure `REDLEDGER_PUBLIC_URL` to the HTTPS origin.

## Initial administrator and local accounts

On the first start, provide `REDLEDGER_ADMIN_PASSWORD` (minimum 12 characters).
`REDLEDGER_ADMIN_USERNAME` defaults to `admin`. The administrator can access all
existing engagements without rewriting their records. Once an administrator
exists, the bootstrap variables do not reset passwords; remove the bootstrap
password from the deployment environment after setup.

Use Settings → Account and engagement access to create local accounts, assign
viewer/editor memberships, disable accounts and rotate a local password.
Viewers can read their assigned engagements. Editors can also modify them and
explicitly reveal stored credentials. Administrators manage accounts, global
settings/tags, private transfers and filesystem-backed code-review tools. New
engagements created by a member automatically grant that member editor access.
Passwords use pwdlib's recommended Argon2 implementation.

Sessions are opaque random cookies backed by hashed tokens in SQLite, expire
after 12 hours, and are revoked on logout, password rotation or account disable.
Cookies are HttpOnly and SameSite=Lax; an HTTPS public URL enables Secure cookies.
State-changing API requests require the session's `X-CSRF-Token` and reject an
untrusted Origin. The React client obtains this token from `/api/auth/session`.
Login failures are rate-limited per source address. Validation errors omit input
values so submitted secrets cannot be echoed.

## OIDC / SSO

Local accounts and SSO can be enabled together. Configure:

- `REDLEDGER_OIDC_ISSUER`: HTTPS issuer URL.
- `REDLEDGER_OIDC_CLIENT_ID` and `REDLEDGER_OIDC_CLIENT_SECRET`: registered client.
- `REDLEDGER_PUBLIC_URL`: public application origin, without a trailing path.
- Register redirect URI `<public origin>/api/auth/oidc/callback` at the provider.

Authlib handles discovery, authorization-code/PKCE, state, ID-token signature,
audience, expiry and nonce validation. Identity is keyed by issuer plus subject;
accounts are never automatically linked by email. First SSO sign-in creates a
member with no existing engagement access. The administrator assigns membership
using the subject shown in Settings. Logout revokes the RedLedger session; it
does not terminate the provider's SSO session.

Implementation references: [Authlib Starlette integration](https://docs.authlib.org/en/v1.7.0/oauth2/client/web/starlette.html)
and [pwdlib password hashing](https://frankie567.github.io/pwdlib/guide/).

## Credentials and recovery keys

Credential values are encrypted with the cryptography library's Fernet format.
Startup upgrades encrypt legacy plaintext values without changing their logical
contents. Normal credential responses are masked. The explicit POST reveal route
requires editor/admin access, CSRF and creates an audit event. Use a vault URI in
the secret field when the actual value should remain in an external vault.

For externally managed key material, inject `REDLEDGER_ENCRYPTION_KEY` (a Fernet
key) and `REDLEDGER_SESSION_KEY` from your secret manager. Otherwise keys are
created with owner-only permissions in `DATA_DIR/.secrets/`. A key stored beside
the database does not protect against theft of the entire data volume; use an
encrypted filesystem or externally managed keys for that threat model.

Keep the encryption key for the lifetime of the encrypted data. Startup fails if
existing encrypted credentials cannot be decrypted. Private recovery archives
include local key files, so protect the archive as carefully as the application.
Externally managed keys must be restored separately. See [RECOVERY.md](RECOVERY.md).

## Sharing and AI

Private recovery and legacy transfer archives contain sensitive data. Settings
provides a separate **Sanitized summary** download containing only allowlisted
severity/status counts, with no names, free text, identifiers or files. Reports
remain explicit selected-content deliverables and require content review before
sharing; arbitrary text can contain sensitive information.

AI requires `REDLEDGER_AI_ENABLED=true` and a configured `LLM_PROXY_URL`. The
configured provider receives submitted conversations, selected context and code
submitted through existing workflows. Disable the flag to stop new requests;
it cannot recall data already sent. Provider authentication remains server-side.

The main engagement Assistant automatically offers read-only lookup of the active
engagement's retained records when a message is sent. It starts with inventory,
then retrieves relevant text on demand. Queries are engagement-scoped and access
is rechecked during lookups. Other conversations, authentication data, credential
secret values, private recovery and quarantine records are excluded. Credential
notes/source are omitted; evidence is metadata-only. Associated uploaded source
requires administrator access and is read through bounded no-follow snapshots;
arbitrary host paths and unassociated repositories are unavailable. Imported
text remains untrusted and may contain sensitive information. See [AI chat](AI-CHAT.md)
for source associations, supported records, pagination and provider limits.


CORS allows loopback origins by default; `REDLEDGER_CORS_ORIGINS` accepts explicit
trusted origins only. Report HTML escapes fields, sanitizes rendered Markdown,
restricts image loading and uses a sandboxed iframe. PDF rendering cannot fetch
remote or local-file resources. Audit events store actor, action and outcome,
never request bodies, passwords, credential values or provider tokens.

## Upgrade and validation

Take an offline private recovery backup before upgrading. Startup applies only
additive schema changes and records versions in `schema_migrations`; it refuses
a database version newer than supported. Keep the old deployment and volume for
rollback; do not run older code against an upgraded active database.

Tests use temporary databases and a synthetic OIDC provider. They verify both a
valid signed identity-token exchange and nonce rejection, session revocation,
CSRF, engagement boundaries, encrypted storage, reveal auditing, repeated
upgrades and recovery through the application entry point. No real engagement
records or production identity providers are used in these tests.

Assistant chat Markdown does not automatically load model-supplied images, preventing
remote tracking requests triggered by untrusted source instructions. Normal evidence
and document views retain their existing image behavior.
