# Phase 4 release implementation plan

Status: Phase 3 accepted; implementation and local release checks complete. The pinned
AMD64 image, clean hash-locked backend suite, offline guide verification and cache
tests pass. See ROADMAP.md for final acceptance status and BUILD.md for maintained
commands. [Native ARM64/AMD64 CI and backend/browser integration passed](https://github.com/badgerttl/redledger/actions/runs/52213809245). This original plan records
the intended commit scope; no production data or deployment was inspected or
changed during implementation.

## Verified starting point

- Branch: `improve/redledger-phased-hardening`.
- Existing user changes remove hard-coded ARM64 `FROM` platforms and pin the WSTG
  downloader to revision `2f6c30465d53ee790910cac7244038a85a1ebd67`. Preserve both,
  including fully qualified `docker.io/library/` image names.
- Docker 29.10.2 and buildx 0.39.1 are available. The default BuildKit 0.35.2 builder
  advertises AMD64/386 only. ARM64 execution is not currently available locally.
- Frontend has a committed npm lockfile, Vite 8.4.6, and plugin-react 6.4.0. Their
  installed package metadata requires Node `^20.19.0 || >=22.12.0`.
- Most Python runtime requirements remain unpinned. Test requirements pin pytest
  and pypdf but inherit the unpinned runtime inputs.
- The image runs as root, uses mutable Node/Python tags, runs `npm install`, and
  resolves apt/Python packages against changing repositories. No health check.
- The bundled WSTG guide tree is already tracked (112 files). The prebuild script
  trusts file counts and can fetch missing content. Runtime refresh writes into
  the application source tree and currently uses upstream `master`.
- Existing FastAPI tests isolate `DATA_DIR`. Existing browser scripts test the
  production frontend served through FastAPI, require a synthetic-only opt-in,
  and cover 1440px/390px. Playwright is currently installed outside the repository.
- No CI workflow directory exists yet. `/api/health` already exists.

## Commit 1: reproducible dependency and documentation inputs

1. Resolve, test, and commit all direct/transitive Python runtime and test pins.
   Use hash-checked lock inputs covering Python 3.12 wheels for AMD64 and ARM64;
   do not copy a development environment's unrelated packages into the lock.
   Document the lock regeneration command and review dependency changes.
2. Keep npm's lockfile authoritative and use `npm ci`. Pin Playwright as a dev
   dependency and expose the existing browser checks through npm scripts.
3. Make ordinary builds offline with respect to guide content: verify a committed
   file inventory with SHA-256 values, checklist/index consistency, and source
   revision metadata. Missing or changed expected inputs fail clearly.
4. Keep the existing downloader as an explicit maintenance command. Preserve its
   pinned revision and caller headers. Updating guides becomes a deliberate
   content/manifest commit, rather than a side effect of every frontend build.
5. Preserve runtime guide refresh by writing its cache under `DATA_DIR`, with
   bundled read-only content as fallback. Use the same explicit source revision
   for refresh; surface network errors and retain usable cached content. Test
   cache paths and fallback with synthetic files and mocked HTTP only.

Acceptance: clean `npm ci` and production build do not download documentation;
manifest mismatch fails; locked Python installation works for each target image;
the existing guides API remains usable with an unwritable application directory.

## Commit 2: container hardening and architecture support

1. Pin Node and Python multi-platform image index digests after verifying their
   AMD64/ARM64 manifests and Node compatibility. Keep a documented update process.
   Use the native build platform for the frontend stage where appropriate.
2. Pin the Debian release and apt snapshot/date used for runtime PDF libraries.
   Install only the runtime libraries proven necessary for WeasyPrint. Retain
   required fonts so PDF rendering is consistent. Record exact installed package
   versions as a release artifact.
3. Add a fixed unprivileged runtime identity. Keep code owned by root/read-only;
   writable paths are `DATA_DIR` and temporary storage. Use restrictive umask,
   no bytecode writes, and a health check against the existing HTTP health route.
4. Set Compose least-privilege defaults: loopback mapping retained, capabilities
   dropped, no-new-privileges, read-only root filesystem where verified, temporary
   writable mount, configurable runtime UID/GID for existing bind mounts.
   Keep the single-container architecture and SELinux-compatible mount behavior.
5. Do not recursively change ownership of existing data automatically. Document
   how operators inspect ownership and select a matching UID/GID; explain setup
   for a new private data directory separately. Remove broad `chmod a+rwX` advice.
6. Build/run AMD64 against a new temporary synthetic volume; verify login,
   authenticated report/PDF generation, evidence uploads, private backup/restore,
   health, non-root UID, and successful restart with retained synthetic records.
7. Build and run ARM64 on a native CI runner (preferred), or an explicitly isolated
   emulation runner. Do not install privileged binfmt handlers on this shared host
   merely to claim local cross-platform coverage. Publish nothing without release
   authorization; local builds and CI definitions are enough for review.

Acceptance: each architecture completes the same application-entry-point smoke
checks. Distinguish reproducible pinned inputs from byte-for-byte image identity;
only claim identical outputs if measured. Record image platform, digest, package
inventory, runtime UID, and smoke-test results.

## Commit 3: migration and CI gates

1. Extend the migration test to start from an actual pre-change synthetic schema,
   not just the newest schema with an old record. Run application startup twice;
   assert all legacy IDs/content/files remain, all migration versions appear once,
   and a newer unsupported version fails without mutating existing records.
2. Include Phase 3 lifecycle/history/evidence/review models in backup round-trip
   fixtures. Test restored records, protected credentials, original evidence,
   immutable old reports, and sign-off through the actual authenticated app.
3. Add CI backend job with Python/PDF dependencies, locked installation, and the
   complete pytest suite. No real credentials, providers, or engagement fixtures.
4. Add frontend job with locked Node/npm inputs, documentation verification,
   production build, a temporary synthetic FastAPI server, and Playwright checks
   at desktop/narrow sizes. Capture failure screenshots/logs without secrets;
   always tear down only the processes and temporary directories created by CI.
5. Add AMD64/ARM64 native-runner image build/smoke matrix, with permissions limited
   to reading source and no publish credentials. Pin reusable actions by commit
   and document how to update them. Use separate opt-in release publishing later.
6. Run clean-install and existing-schema upgrade/recovery paths. Keep acceptance
   statuses truthful when hosted CI has not yet executed; committed workflows are
   not evidence of a successful remote run.

## Commit 4: synthetic demonstration and operator documentation

1. Provide an explicit synthetic demo command that targets a newly created
   directory or explicitly selected synthetic server. Never seed automatically
   into the default data directory. Make duplicate invocation safe and obvious.
2. Seed named fictional engagements and assets under `.invalid`, findings across
   severity/status, remediation owners/dates, fabricated notes and evidence,
   report revisions, and reviewer workflow. Do not add offensive automation.
3. Capture desktop and narrow screenshots from that demo. Store only reviewed
   synthetic screenshots in `docs/images/`; no tokens, passwords, or real data.
4. Rewrite README around accurate setup/authentication, architecture, useful UI
   screenshots, workflow links, and local/OIDC choices. Remove obsolete claims:
   ARM64-only Dockerfile, plaintext credential storage, complete legacy transfer,
   and unqualified password-free startup.
5. Add a short walkthrough and upgrade/deployment guide with private recovery
   before migration, restored-copy validation, key retention, binding/proxy
   options, least-privilege volume ownership, and downgrade limitations. Link
   existing SECURITY/RECOVERY and Phase 3 report/evidence documentation.
6. Update changelog and ROADMAP with executed checks, known limits, and release
   commands. No production deployment or publication is part of these commits.

## Remaining constraints

- ARM64 runtime coverage requires a suitable runner; the local builder currently
  cannot provide it. AMD64 verification can proceed without that dependency.
- Container registry, package-index, and snapshot-network availability must be
  checked during implementation; no image digests or hashes are invented here.
- Existing bind-mount ownership is deliberately unknown because production data
  has not been inspected. The release must support an operator-selected UID/GID.
- Phase 3 schema fields and tests are still evolving. Final migration, recovery,
  demo, and browser fixtures must use the accepted Phase 3 API, not duplicate it.
- No additional user decision is needed to implement this plan after Phase 3;
  inaccessible external runners or registries should be reported precisely.
