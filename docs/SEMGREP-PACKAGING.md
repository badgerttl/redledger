# Semgrep runtime packaging

The container includes Semgrep Community Edition **1.190.0** in the separate
`/opt/semgrep` virtual environment. Application Python dependencies remain in
their existing environment. `REDLEDGER_SEMGREP_BINARY` points to
`/opt/semgrep/bin/semgrep`; local development may point it to another installation
of the pinned version. Installing the CLI does not enable scheduled scans or
download rules.

`backend/requirements-semgrep.in` pins the CLI and
`backend/requirements-semgrep.lock` pins every transitive dependency with hashes.
Docker and CI install with `--require-hashes --only-binary=:all:`. Updating the
lock requires Python 3.12 and pip-tools 7.7.0:

```sh
pip-compile --allow-unsafe --generate-hashes \
  --output-file=backend/requirements-semgrep.lock backend/requirements-semgrep.in
python3 -m venv /tmp/redledger-semgrep
/tmp/redledger-semgrep/bin/python -m pip install --only-binary=:all: \
  --require-hashes -r backend/requirements-semgrep.lock
REDLEDGER_SEMGREP_BINARY=/tmp/redledger-semgrep/bin/semgrep \
  python3 scripts/test_semgrep_runtime.py
```

The pinned release provides Linux AMD64 and ARM64 wheels requiring glibc 2.34 or
newer; the pinned Debian Bookworm runtime supplies glibc 2.36. All ARM64
dependencies have been verified downloadable against the lock. Native execution
is tested by the respective CI runner; local AMD64 verification does not imply
ARM64 execution has passed.

The container runs as UID/GID 10001. The CLI environment is root-owned and
unwritable by that user. Docker sets metrics and automatic version checks off;
the scan runner must additionally use isolated settings/log paths and explicit
local rule files. `scripts/test_semgrep_runtime.py` exercises a harmless temporary
Python fixture and local rule without Git metadata. The native image CI runs
this check with network disabled, a read-only root filesystem, temporary writable
storage, and all capabilities dropped. Git is not required for this invocation
with `--no-git-ignore`.

The Semgrep CLI is distributed under LGPL-2.1-or-later; its wheel includes license
metadata. Review upstream licensing when redistributing modified versions.
Release and compatibility references: [PyPI 1.190.0](https://pypi.org/project/semgrep/1.190.0/),
[upstream prerequisites](https://docs.semgrep.dev/prerequisites), and
[source and license](https://github.com/semgrep/semgrep/tree/v1.190.0).
