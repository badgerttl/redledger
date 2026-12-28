# Built-in Semgrep scanning

Open an engagement, then **Work → Code Review → Semgrep**. As an administrator:

1. Choose **Upload repository** and select a local source folder, or select a
   folder already uploaded through the AI code reviewer.
2. Choose **Run Semgrep**. Scan history shows progress and supports cancellation.
3. Review matches in the existing Semgrep results view below the scanner. Results
   can be grouped and filtered using the existing controls.

Uploading does not start a scan. Semgrep runs on the RedLedger server without
using Ollama. Repository code is parsed, never executed, built or installed.
The source library remains administrator-only and shared, as in the existing
AI reviewer. Results and history are restricted to the selected engagement.
Engagement viewers/editors can read results; administrators start/cancel scans.
Existing JSON import under **Tool Output → Add Output → Semgrep** remains available.

## Coverage and result handling

The bundled `redledger-baseline-v1` is an original, deliberately limited set of
review checks for Python dynamic evaluation, shell-enabled subprocess calls,
disabled TLS verification and debug mode; JavaScript/TypeScript evaluation and
HTML insertion; Java runtime command execution; and PHP evaluation. It is not a
replacement for a complete security audit or a comprehensive Semgrep ruleset.
Matches require review, and zero matches does not establish security.

No rules are downloaded during a scan. The pinned Semgrep Community Edition
runtime uses the bundled local configuration, with metrics and version checks
disabled, isolated temporary settings, and no inherited provider tokens. See
[Semgrep local configuration and metrics controls](https://docs.semgrep.dev/metrics).
Repository-provided rule files, ignore settings and executable configuration are
not used. Build/dependency directories and hidden directories are excluded.

The scanner selects `.py`, `.js`, `.jsx`, `.ts`, `.tsx`, `.java`, and `.php` files.
Limits are 10,000 inspected file/directory entries, 100 MB copied source, 1 MB per
file, 40 directory levels and five minutes per scan including snapshot preparation.
Semgrep uses two workers, a five-second per-rule/file timeout and a 512 MB
per-worker memory setting. Output is limited to 20 MB while streaming.
Only one local scan runs at a time. Larger repositories should be split into
source folders. Skipped files and parsing errors are shown in scan history;
omitted supported files cause a partial result. `partial`, `failed`, `cancelled`
and `interrupted` are distinct from completion.

Each run reads an isolated temporary snapshot, records its source hash and rule
pack, and retains status/counts in SQLite. Snapshots are deleted after execution;
uploaded source remains in the private source library. Rescans deduplicate by
rule, path, location and message. Existing review results are retained, including
when a later scan has zero matches; scan history counts describe that run.
Results are not automatically promoted into client report findings.

## Installation and recovery

The container includes the hash-locked runtime in a separate Python environment.
For a source installation, follow [Semgrep runtime packaging](SEMGREP-PACKAGING.md)
and set `REDLEDGER_SEMGREP_BINARY` to its executable. No AI opt-in is needed for
Semgrep. If the executable is missing, the UI shows it as unavailable.

Migration 6 adds `semgrep_scans` without modifying existing records. Complete
private backups retain scan history and results. Uploads under the default
`DATA_DIR/scan` are included in the private data-directory backup. If `SCAN_DIR`
is overridden outside `DATA_DIR`, back up that separate storage explicitly.
Legacy sharing exports omit scan history and list that omission. After restart
or restoration, unfinished jobs become `interrupted`; they are not auto-resumed.
