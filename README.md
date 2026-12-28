# RedLedger

**From engagement scope to a reviewed, immutable report.**

RedLedger is a self-hosted workspace for authorized security engagements. Keep
scope, assets, findings, remediation, evidence, and delivery together in one
FastAPI + React application, backed by SQLite and deployed as a single container.

![Synthetic engagement dashboard showing readiness and remediation progress](docs/screenshots/dashboard-desktop.png)

## Start locally

For a **new installation**, run from the repository root using a non-root host
account. Existing installations should follow the [upgrade guide](docs/UPGRADE.md)
first so their database, files, and recovery keys remain protected.

```bash
mkdir -m 700 data
export REDLEDGER_UID="$(id -u)" REDLEDGER_GID="$(id -g)"
read -rsp 'Initial administrator password (12+ characters): ' REDLEDGER_ADMIN_PASSWORD
export REDLEDGER_ADMIN_PASSWORD
printf '\n'
docker compose up --build -d
```

Open **http://localhost:8000** and sign in as **`admin`** with the password you
provided. The default port binding is loopback-only. Local accounts and external
OIDC/SSO can be used together; administrators assign engagement-level viewer or
editor access. Podman deployments and persistent UID/GID configuration are covered
in [deployment](docs/DEPLOYMENT.md).

There is no default production password. Bootstrap credentials create the first
administrator and do not reset an existing account. After setup, remove the
bootstrap password from the deployment environment and recreate the container.

## A workspace for the whole engagement

| Area | Capabilities |
| --- | --- |
| Engagement | Scope and rules of engagement, client details, timeline, readiness, severity and remediation summaries, activity and notes |
| Findings | Split-pane editor, Markdown, templates, CVSS, linked assets, persistent filters and saved views, configurable columns, bulk actions, keyboard navigation and unsaved-edit protection |
| Remediation | Owners, due dates, tickets, disposition, retest results, verification evidence and retained change history |
| Evidence | Central library, captions, capture times, integrity hashes, finding links and separately retained redacted copies |
| Delivery | Executive and technical reports, branding, explicit client/internal content, readiness checks, independent reviewer sign-off and immutable version history |
| Assets and credentials | Asset hierarchy, notes, tags, linked findings; encrypted and masked credential values with explicit audited reveal and support for vault references |
| Existing workflows | Tool output, Nmap XML and Burp imports, phase checklists, guides, payload references and the existing code-review workspace |
| Personalization | Existing themes, accent colors and customization; grouped navigation and responsive layouts |
| Optional AI | Concurrent assistant conversations that keep working while you navigate, engagement-wide record/source lookups, repository-aware finding chat and a shared model in Settings; disabled until explicitly enabled |

### Work through findings without losing context

![Synthetic finding list beside its detail and remediation workspace](docs/screenshots/findings-desktop.png)

The dashboard summarizes status; full tables remain in dedicated views. Findings
open beside the list on desktop and stack on narrow screens. Filters, columns and
saved views persist per account and engagement in the current browser. The
[interface design](docs/UI-DESIGN.md) uses restrained accents, a persistent workspace
header, and consistent controls across light and dark themes.

### Preserve evidence and freeze what you deliver

![Synthetic evidence library showing an original and a redacted copy](docs/screenshots/evidence-desktop.png)

Preview, Markdown, HTML and PDF use one saved revision, including the chosen
findings, exclusions, evidence bytes and metadata. Later edits cannot change an
already generated report. Empty reports are supported. Client reports exclude
internal notes and automatically prefer the latest active redacted evidence copy;
all selected text and evidence still require human review before sharing.

![Synthetic executive report preview](docs/screenshots/report-preview-desktop.png)

## Try the synthetic demonstration

The demo contains an invented Northstar engagement, five findings, remediation
history, original/redacted evidence, two report revisions and an independent
review. It makes no network scans and uses documentation-only targets.

With the Python environment installed, use a **new directory**:

```bash
export REDLEDGER_DEMO_PASSWORD='Synthetic-demo-password-2026'
python -m backend.demo --synthetic-only --data-dir /tmp/redledger-demo
DATA_DIR=/tmp/redledger-demo REDLEDGER_AI_ENABLED=false \
  REDLEDGER_PUBLIC_URL=http://127.0.0.1:8766 \
  uvicorn backend.main:app --host 127.0.0.1 --port 8766
```

Open **http://127.0.0.1:8766** and sign in as `demo-admin` or `demo-reviewer` with
the synthetic password above. The frontend must be built first. The command
refuses existing unmarked directories; rerunning a completed demo preserves it
without duplicating records. Follow the [five-minute walkthrough](docs/WALKTHROUGH.md).
All screenshots in this repository come from that isolated fixture.

## Data protection and recovery

All persisted state lives under `DATA_DIR`: SQLite, uploads, scan inputs, legacy
report files and local recovery keys. Current report revisions are stored in
SQLite. Keep the data directory private and retain `.secrets/` with its database.
For stronger separation, inject encryption and session keys from a secret manager.

Use [private recovery backups](docs/RECOVERY.md) for complete database and file
recovery. They include accounts, memberships, notes, chat history, report versions,
review records and future tables. Restores validate manifests and integrity and
write only to a new destination.

Settings keeps **legacy engagement transfer** separate from a complete recovery
backup and explicitly lists its omissions. **Sanitized summary** exports contain
allowlisted aggregate counts only. Private archives, selected-content reports and
sanitized summaries serve different purposes.

See [security and account setup](docs/SECURITY.md) for authentication, authorization,
key management, audit events and AI data sharing. AI requires both
`REDLEDGER_AI_ENABLED=true` and `LLM_PROXY_URL`; configuring a provider alone does
not enable it. The Assistant can answer from the active engagement’s scope,
findings, uploaded tool outputs, notes and associated repository source. See
[engagement context and its limits](docs/AI-CHAT.md#engagement-context).

## Develop and test

Use Python 3.12 and Node 22. Dependency locks and bundled guide checks keep normal
builds independent of live documentation downloads. Fonts are bundled locally.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r backend/requirements-build.lock
python -m pip install --no-build-isolation --require-hashes -r backend/requirements-test.lock
npm --prefix frontend ci
npm --prefix frontend run build
python -m pytest backend/tests -q
(cd frontend && npx --no-install playwright install --with-deps chromium)
python scripts/test_browser.py
```

The backend tests and browser runner create isolated synthetic databases. Browser
checks cover desktop and narrow navigation, findings, lifecycle, evidence, report
parity/workspaces, account workflows and error recovery through the running app.
For interactive frontend development, run `npm --prefix frontend run dev` and
configure `REDLEDGER_CORS_ORIGINS=http://localhost:5173` on the loopback backend;
`API_PROXY` controls the Vite API target.

## Documentation

- [Walkthrough and screenshot reproduction](docs/WALKTHROUGH.md)
- [Deployment, configuration and container builds](docs/DEPLOYMENT.md)
- [Upgrade and rollback](docs/UPGRADE.md)
- [Private recovery](docs/RECOVERY.md) and [security](docs/SECURITY.md)
- [Remediation](docs/LIFECYCLE.md), [evidence](docs/EVIDENCE.md) and [reports](docs/REPORTS.md)
- [AI chat, shared model settings and separate conversations](docs/AI-CHAT.md)
- [Themes, port hints and phase-guide customization](docs/CUSTOMIZATION.md)
- [Changelog](CHANGELOG.md) and [implementation roadmap](ROADMAP.md)

### Local Semgrep review

Upload a repository in **Code Review → Semgrep**, then run official `p/default`, `auto`, or cached offline checks
and review results with durable scan history and cancellation. The container
includes the pinned runtime; no AI provider is required. See
[Semgrep scanning and coverage](docs/SEMGREP.md).
