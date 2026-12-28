# Screenshot provenance

These six PNG files are browser captures of the isolated `backend.demo` fixture.
They contain only invented Northstar data, reserved example addresses and
programmatically generated evidence. No real engagement database was accessed.

Reproduce them with `scripts/capture_demo.cjs` after following
[the synthetic walkthrough](../WALKTHROUGH.md). Desktop captures use 1600 × 1050;
the narrow dashboard uses 390 × 1000. The script checks the fixture receipt and
engagement name, requires loopback and explicit synthetic opt-in, and rejects
third-party resource requests or page errors.

Screenshots show the existing default theme with fonts served by the application.
Their timestamps reflect the fixture creation time; record content and workflow
remain fixed by `backend/demo.py`.
