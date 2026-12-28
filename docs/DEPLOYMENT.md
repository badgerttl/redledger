# Deployment

RedLedger remains a single FastAPI/React container with SQLite and a mounted data
directory. The shipped Compose configuration binds only `127.0.0.1:8000`.

## New Docker installation

Use a non-root host account. Create a private data directory and select the
runtime UID/GID that owns it:

```bash
mkdir -m 700 data
export REDLEDGER_UID="$(id -u)" REDLEDGER_GID="$(id -g)"
read -rsp 'Initial administrator password (12+ characters): ' REDLEDGER_ADMIN_PASSWORD
export REDLEDGER_ADMIN_PASSWORD
printf '\n'
docker compose up --build -d
docker compose ps
```

Sign in at `http://localhost:8000` as `admin`. Configure accounts and engagement
memberships in Settings. After confirming access, remove the bootstrap password
from the shell or secret injection and recreate the service:

```bash
unset REDLEDGER_ADMIN_PASSWORD
docker compose up -d --force-recreate
```

Persist `REDLEDGER_UID` and `REDLEDGER_GID` in your deployment environment or a
private `.env` file using the same numeric values for later updates. Do not commit
secret configuration. The image defaults to UID/GID `10001:10001`; Compose can
run it as another non-root owner without modifying existing file ownership.

The entrypoint sets a private `umask` and fails clearly if `DATA_DIR` is not
writable. Do not solve ownership problems by granting world-write access. For
existing volumes, follow [UPGRADE.md](UPGRADE.md) before changing ownership or
permissions. Do not remove `.secrets/` to work around a startup error.

## Container restrictions and health

The runtime is non-root. Compose uses a read-only root filesystem, drops all
capabilities, enables `no-new-privileges`, and provides a temporary `/tmp` mount.
Application source and built frontend files are read-only; persisted writes go
to `/app/data`. Guide refreshes use the data-directory cache instead of modifying
the packaged documentation. Fonts are served locally without third-party font requests.

The container health check calls `/api/health` on loopback. That endpoint reports
service availability without exposing engagement records. Check startup failures
with `docker compose logs redledger`; do not paste private environment values or
recovery archives into issue reports.

## Configuration

| Variable | Purpose |
| --- | --- |
| `DATA_DIR` | SQLite, uploads, reports, scan inputs, guide cache and local keys; `/app/data` in Compose |
| `SCAN_DIR` | Existing code-review input storage, normally `/app/data/scan` |
| `REDLEDGER_UID`, `REDLEDGER_GID` | Compose runtime owner; default `10001:10001` |
| `SCAN_DIR` | Code-review upload storage; defaults to `DATA_DIR/scan`. Explicit overrides remain supported; the app user needs write access. |
| `REDLEDGER_BIND_ADDRESS` | Host port binding; defaults to `127.0.0.1` |
| `REDLEDGER_ADMIN_USERNAME` | Initial local administrator name; default `admin` |
| `REDLEDGER_ADMIN_PASSWORD` | First administrator bootstrap password, at least 12 characters; does not reset an existing account |
| `REDLEDGER_PUBLIC_URL` | Application origin; HTTPS enables Secure session cookies |
| `REDLEDGER_OIDC_ISSUER` | HTTPS identity-provider issuer |
| `REDLEDGER_OIDC_CLIENT_ID`, `REDLEDGER_OIDC_CLIENT_SECRET` | Registered OIDC application credentials |
| `REDLEDGER_ENCRYPTION_KEY` | Externally managed Fernet key; retain it for the life of encrypted data |
| `REDLEDGER_SESSION_KEY` | Externally managed session-signing material |
| `REDLEDGER_CORS_ORIGINS` | Explicit comma-separated trusted origins; no wildcard |
| `REDLEDGER_AI_ENABLED` | Explicit AI data-sharing opt-in; default `false` |
| `REDLEDGER_SEMGREP_BINARY` | Local Semgrep executable; container default `/opt/semgrep/bin/semgrep`. See [Semgrep setup](SEMGREP.md). |
| `LLM_PROXY_URL` | Configured OpenAI-compatible provider base URL; inactive without AI opt-in |
| `LM_API_TOKEN`, `LMSTUDIO_API_TOKEN` | Optional provider credentials; inject server-side through a Compose override or secret manager |
| `API_PROXY` | Vite development API target; default `http://127.0.0.1:8000` |

The OIDC callback is `<public origin>/api/auth/oidc/callback`. SSO users initially
have no access to existing engagements until an administrator assigns it. See
[SECURITY.md](SECURITY.md) for provisioning and key management.

For remote access, put a trusted TLS reverse proxy in front of the loopback
service and set `REDLEDGER_PUBLIC_URL` to its HTTPS origin. Configure trusted
origins explicitly. Only change the host binding when the deployment requires
it and network access controls are in place; do not expose plain HTTP directly.

## Optional local AI

Existing Assistant and AI-assisted workflows remain available. Enable them only
when you intend the configured provider to receive submitted messages, selected
context, and files:

```text
REDLEDGER_AI_ENABLED=true
LLM_PROXY_URL=http://host.docker.internal:1234
```

Ollama commonly uses port `11434`; LM Studio configuration varies. Inside a
container, `localhost` refers to the container. Configure the provider's reachable
address for your runtime and supply tokens through its environment or secret
manager. Disabling the flag prevents new requests but cannot recall earlier data.

## Podman

The Dockerfile uses fully qualified image names. A compatible `podman compose`
provider can use the same service definition. Rootless user namespaces may map
host IDs differently: use the runtime's keep-ID mapping or a suitably owned data
volume, then verify that the configured non-root UID can access it. SELinux hosts
use the supplied `:Z` private volume label. Avoid adding `:Z` to shared system
paths; it changes their label.

## Reproducible build inputs

Both AMD64 and ARM64 use the same Dockerfile. The Node and Python base images are
pinned by multi-platform manifest digest, Debian packages use a fixed snapshot,
Python dependencies use version-and-hash locks, and frontend dependencies use
`npm ci` with `package-lock.json`. Normal builds verify bundled WSTG files against
their manifest and do not fetch live documentation.

Build the native image locally:

```bash
docker build -t redledger:local .
```

A configured multi-platform builder can produce both architectures:

```bash
docker buildx build --platform linux/amd64,linux/arm64 \
  --output type=oci,dest=redledger-multiarch.tar .
```

This pins build inputs; it is not a claim that independent archives are
byte-identical. Architecture-specific runtime verification is tracked in
[ROADMAP.md](../ROADMAP.md) and CI. Do not treat an unexecuted CI definition as
proof that a target architecture has been tested. See [BUILD.md](BUILD.md) for
lock maintenance and the recorded build-validation limits.

Dependency and guide updates are explicit maintenance work: update locks and
base digests, review upstream changes, then run backend/browser tests and both
image builds. `npm --prefix frontend run guides:update` intentionally fetches
upstream guide content; normal `build` verifies the committed snapshot offline.

## Local development

Use Python 3.12, Node 22, and the locked development commands in the README. Host
PDF rendering also needs Pango/font libraries; the Dockerfile lists the exact
Debian packages used by the image. Build the frontend, then run the isolated demo
or supply a dedicated development `DATA_DIR` and bootstrap password before
starting `uvicorn backend.main:app --host 127.0.0.1 --port 8000`.

For Vite, set the backend's `REDLEDGER_CORS_ORIGINS=http://localhost:5173` and run
`npm --prefix frontend run dev`. Keep both services on loopback. The CI browser
runner creates its own temporary data directory and ephemeral port; it must not
be pointed at an existing engagement database.
