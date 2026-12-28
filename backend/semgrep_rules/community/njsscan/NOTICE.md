# njsscan community rules

Unmodified YAML rules from [Ajin Abraham / OpenSecurity's njsscan](https://github.com/ajinabraham/njsscan),
pinned at commit [7cf982f07d1b04f32951b532e296b705ba370a46](https://github.com/ajinabraham/njsscan/tree/7cf982f07d1b04f32951b532e296b705ba370a46)
(2026-10-27). Upstream identifies its license as LGPL version 3 or later.
The original LICENSE is preserved alongside the GPL version 3 text incorporated
by that license in COPYING-GPL-3.0. These files retain their upstream license;
they are not relicensed as RedLedger code. The source form of every included
rule is distributed here, with original messages and metadata intact.

The selection contains 95 rules in 60 files from njsscan/rules/semantic_grep.
Positive control-presence rules under good/ are excluded because they describe
protections rather than problems. The non-Semgrep pattern matcher and separate
missing-control engine are not bundled. manifest.json records upstream paths
and SHA-256 checksums. Five files explicitly attributed to Semgrep rules are excluded pending independent license provenance. No included rule content has been modified.

Coverage includes Node/Express SQL and NoSQL injection, XSS, SSRF, traversal,
deserialization, process execution, JWT configuration, cookies and headers,
XML processing, redirects, and Electron configuration. These rules are not a
complete audit, cross-file analysis, or an Angular-specific pack. Review matches
in context. The original RedLedger baseline supplies additional language checks.

Verify bytes offline with `python3 backend/scripts/verify_semgrep_rules.py`.
Syntax validation uses pinned Semgrep 1.190.0 and local configuration only.
No application source is needed for validation.
Use the verifier's `--smoke` option with `REDLEDGER_SEMGREP_BINARY` set to the
pinned CLI to compile all rules and check invented JS and TypeScript fixtures.
The unchanged JavaScript language declarations also match TypeScript in this
engine: SQL, SSRF, traversal, command injection, and XSS detections were verified
for both extensions in a network-disabled, non-root container. The fixtures are
never executed. Avoid `semgrep --validate` for offline checks: its metachecks
attempt to retrieve remote rules even when the supplied configuration is local.

To reproduce, download the exact upstream commit archive, copy only manifest-listed
upstream_path files to their path destinations without modification, preserve
the license texts, and run the verifier. Updates require a source/license review,
updated manifest and counts, and CLI validation. Do not substitute similarly named
Semgrep Registry rules: their licensing differs.
