# Reproducible build inputs

Release builds use the committed npm lockfile (`npm ci`), hash-checked Python
runtime and build-backend locks, pinned multi-platform Node/Python image index
digests, and Debian snapshot `20261220T000000Z`. Both base indexes include Linux
AMD64 and ARM64. The frontend stage runs on the builder's native platform.

These pins make dependency and documentation inputs repeatable. Byte-identical
OCI image output has not been established; package installation metadata and
image timestamps can still differ. Refresh pinned inputs deliberately for
security updates, then run the release checks before committing the new pins.

## Local verification

```bash
python3.12 -m venv /tmp/redledger-release-check
/tmp/redledger-release-check/bin/pip install --require-hashes -r backend/requirements-build.lock
/tmp/redledger-release-check/bin/pip install --no-build-isolation --require-hashes -r backend/requirements-test.lock
/tmp/redledger-release-check/bin/python -m pytest backend/tests -q
cd frontend
npm ci
npm run build
```

`requirements-build.lock` pins setuptools/wheel and their dependency used to
build the existing `python-libnmap` source distribution without an unpinned
isolated build environment. All other runtime dependencies have hash-verified
ARM64 wheels available for Python 3.12; availability alone is not runtime testing.
The image records its installed Debian packages in
`/usr/local/share/redledger-apt-packages.txt`.

Build either platform on a compatible native builder:

```bash
docker build --platform linux/amd64 -t redledger:local .
# Run on an ARM64 builder:
docker build --platform linux/arm64 -t redledger:local .
```

The native CI matrix builds and smoke-tests both architectures.
[GitHub Actions run 1](https://github.com/badgerttl/redledger/actions/runs/52213809245) passed native ARM64 and AMD64 builds,
restart persistence, original/redacted evidence integrity, immutable report bytes,
and private backup/restore for commit `397d4175bd1955c5ed4139bf97573839f6b4be52`.
The backend/browser integration job also passed. The development host itself only
advertises AMD64/386 through BuildKit; no privileged host emulation was installed.
Rerun the native matrix after changing build or runtime inputs.

## Updating Python locks

Direct requirements are pinned in `backend/requirements.txt`; test additions
are in `backend/requirements-test.txt`. Locks were generated with Python 3.12
and pip-tools 7.7.0. Use a separate tool environment to regenerate:

```bash
python3.12 -m venv /tmp/redledger-lock-tools
/tmp/redledger-lock-tools/bin/pip install pip-tools==7.7.0
/tmp/redledger-lock-tools/bin/pip-compile --generate-hashes --allow-unsafe --output-file=backend/requirements-build.lock backend/requirements-build.txt
/tmp/redledger-lock-tools/bin/pip-compile --generate-hashes --allow-unsafe --output-file=backend/requirements.lock backend/requirements.txt
/tmp/redledger-lock-tools/bin/pip-compile --generate-hashes --allow-unsafe --output-file=backend/requirements-test.lock backend/requirements-test.txt
```

Review versions and hashes together. Validate a clean locked installation and
both architecture builds; never edit hashes to make an unexpected package pass.

## Offline documentation inputs

Ordinary frontend builds run `backend/scripts/verify_wstg.mjs`. It checks the
bundled index/checklist agreement and all 113 input hashes against
`backend/guides/wstg-manifest.json`, without network access. Missing or modified
expected files fail the build. Content comes from the existing pinned WSTG
revision `2f6c30465d53ee790910cac7244038a85a1ebd67`.

`npm run guides:update -- --force` is an explicit maintenance command. It fetches
that pinned revision and rewrites the manifest only after successful downloads.
Review and commit changed content and its manifest together. For an intentional
local guide edit, update the manifest explicitly after reviewing the edit:

```bash
node --input-type=module -e "import {updateManifest} from './backend/scripts/verify_wstg.mjs'; await updateManifest('2f6c30465d53ee790910cac7244038a85a1ebd67');"
```

The in-app administrative refresh retains its existing workflow, writing only
under `DATA_DIR/guides/wstg`. It falls back to the immutable bundled guides and
keeps previously cached content when upstream requests fail. Runtime cache data
is included in private recovery backups, independently of release build inputs.

## Sources

- [Docker reproducible builds](https://docs.docker.com/build/building/reproducible-builds/)
- [Docker multi-platform builds](https://docs.docker.com/build/building/multi-platform/)
- [Debian snapshot usage and release validity](https://snapshot.debian.org/)
