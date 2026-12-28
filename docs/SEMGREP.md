# Semgrep repository review

Open an engagement, then **Work → Code Review → Semgrep**. Administrators can
upload a source folder or choose one already uploaded through the AI reviewer.
Select a rule profile, adjust **Scan settings** if needed, then choose **Run
Semgrep**. Uploading alone does not start a scan. Results appear below the scanner;
history retains status, coverage, cancellation and the settings used for each run.

## Rule profiles

- **Semgrep default (recommended)** is the normal selection. It downloads the
  official `p/default` configuration on first use and caches it privately.
- **Semgrep auto** explicitly selects the official `auto` configuration. In the
  pinned CLI's registry protocol, it currently redirects to `p/default`.
  Semgrep selects applicable rules locally based on the source it analyzes.
- **Bundled offline checks** is an explicit fallback: 95 pinned njsscan
  Node/Express checks plus eight RedLedger baseline checks. It is not silently
  substituted when an official download fails.

Use **Refresh rules** to obtain a new official profile version. Otherwise scans
reuse the cached version. Counts come from the actual configuration: the official
profiles verified on 2026-12-28 contained 1,074 rules, but upstream counts can
change. History records the profile, content hash and number of rules actually
executed; configured rules are not all applicable to every repository.

The official rules are downloaded from fixed Semgrep HTTPS endpoints into
`DATA_DIR/semgrep-rules`, with size limits, hash verification and owner-only
permissions. No source, repository names, authentication tokens or metrics are
sent in the download request. Scanning then uses those local rule files with
metrics and version checks disabled. Official rule files are not redistributed
in this repository or the Docker image. Their [upstream license](https://docs.semgrep.dev/licensing)
applies to their use. See also [Semgrep rule selection](https://docs.semgrep.dev/running-rules).

For an offline deployment, download the chosen official profile before going
offline, or explicitly select the bundled profile. The bundled LGPL community
pack retains [source, license and integrity notices](../backend/semgrep_rules/community/njsscan/NOTICE.md).
The bundled profile has focused Node/Express coverage and smaller Python, Java
and PHP baselines; it is not equivalent to the official default profile.

## UI scan settings

Each run records its validated settings. The UI provides:

| Setting | Default | Allowed range |
| --- | --- | --- |
| Total timeout | 300 seconds | 60–1,800 seconds |
| Maximum file size | 1 MB | 0.25–10 MB |
| Maximum copied source | 100 MB | 10–500 MB |
| Inspected file/directory entries | 10,000 | 100–100,000 |
| Workers | 2 | 1–4 |
| Memory setting per worker | 512 MB | 256–2,048 MB |
| Include hidden directories | Off | On/off |
| Excluded directory names | Dependencies/build/cache directories | Editable list |

Git/SVN metadata is always excluded. Directory names apply at any depth. There
is no RedLedger language-extension allowlist: readable text files in the selected
scope reach Semgrep, which decides which have applicable rules. Binary files,
size omissions, directory exclusions and engine targeting skips are reported.
Repository ignore files do not override these explicit UI scope controls.

The overall timeout includes rule resolution and source snapshot preparation.
Fixed safeguards also include 40 levels of nesting, 20 MB of streamed output,
and a five-second per-rule/file engine timeout. Only one local scan runs at a
time. Larger limits require corresponding server memory and temporary storage;
for example, the default 256 MB container `/tmp` allocation may need increasing
for a 500 MB source limit. Resource exhaustion is reported, not silently hidden.

## Coverage and retention

The scanner parses an isolated temporary copy; it never executes source, installs
dependencies, invokes a build, or sends source to Ollama. No arbitrary rule URL,
shell argument or server filesystem root can be submitted through the scan API.
The shared uploaded-source library remains administrator-only. Results/history
are restricted to the engagement; viewers/editors can read them.

History distinguishes completed, partial, failed, cancelled and interrupted jobs.
It shows skipped-file reason totals and up to 200 affected paths, with a truncation
notice. Directory exclusions are recorded separately without guessing descendant
file counts. Old scans retain their original results and show unavailable details
where coverage/settings were not recorded. Start a new scan for current profiles.

Semgrep CE does not establish that an application is secure. Review findings and
use additional review for business logic and gaps in single-file analysis.
Existing results are retained across rescans, with duplicate rule/path/location/
message matches suppressed. They are not automatically promoted to report findings.
JSON import via **Tool Output → Add Output → Semgrep** remains available.

Migration 7 adds profile, settings and coverage fields without rewriting earlier
results. Complete private backups preserve scan history, cached rule versions,
results and source under the default `DATA_DIR/scan`. If `SCAN_DIR` is external,
back it up separately. Unfinished jobs become interrupted after restart/restore.
For source installation, see [runtime packaging](SEMGREP-PACKAGING.md).

## Delete scan history

Administrators can choose **Delete** on one finished entry or **Clear finished
history** for the current engagement. Clearing includes entries older than the
100 shown. Confirming permanently removes the selected history and its settings
and diagnostics. Queued and running jobs, saved results and uploaded files remain.

## Error details

Expand **Error details** on a history entry to filter by category or file.
New records keep category totals and up to 500 entries. A location appears
when supplied and matched to a relative file in the snapshot. Messages are
standardized explanations. Raw scanner messages and source excerpts are omitted.
Older entries only contain the original count. Deleting the history entry
also removes these details.

## Finding discussions and repository context

Choose the model once in **Settings → AI chat**, then expand a result and select
**Discuss finding with AI**. Select the matching uploaded repository if needed,
type any question and press **Enter** or **Send**. Use **Shift+Enter** for a new
line. No per-message preview or sharing checkbox is required. Sending shares the
attached context with the configured provider. See the [AI chat guide](AI-CHAT.md)
for shared model settings, separate assistant conversations and retention.

The initial message contains the finding location and text, a line-numbered
excerpt around the issue (up to 250 lines / 24,000 characters), and repository
paths. It does not send the entire repository upfront. The model can search
literal text, list paths and read related files as needed to trace imports,
callers, middleware and route registrations. Replies are instructed to cite
file paths and line numbers and explain uncertainty. Expand **Repository lookups**
on a reply to see which searches and reads it requested. A model supporting
OpenAI-compatible tool calls is required for these lookups; a model that does not
request tools can answer only from the initial context and conversation.

Each request includes up to three previous exchanges. Cloud-backed providers may
send content off-site. Replies may quote source and are visible to engagement
members. The shared repository library remains administrator-only. Editors may
discuss findings without repository access. Conversations belong to the individual
result; deleting scan history does not delete them. The server-level AI opt-in
remains required.

Source is snapshotted locally for each request. Current uploaded source may differ
from the scanned revision: select the matching upload and check the location.
Files are read-only; no repository code or commands execute. Symlinks, common
secret files, dependency and build directories, binary and non-UTF-8 files are
excluded. These exclusions cannot identify all secrets embedded in ordinary code;
review source before making it available to the configured provider.

Resource limits remain explicit: 20,000 files/exclusions, 100 MiB of eligible text,
1 MiB per file and directory depth 40. The initial path list includes up to 2,000
paths; the model can paginate the remainder. Reads and searches are bounded and
paginated. Each reply allows eight lookup rounds (up to four calls per round)
and approximately 160,000 characters of lookup context, then asks for a final
answer with remaining uncertainty. Oversized repositories are rejected rather
than silently treated as fully reviewed. The configured model may have a smaller
context window.

Replies render Markdown and code blocks. Finding chat requests up to 8,192 output
tokens and follows a provider-reported length limit with up to two automatic
continuations. If an answer remains incomplete, or its continuation fails, useful
partial text is retained and **Continue reply** is available. Failures before any
reply leave existing history unchanged.

Migration 8 added conversation storage to each result. Existing discussions remain
readable, and the former 20-reply cap has been removed. Deleting a finding's
conversation retains the finding; deleting the finding deletes its conversation.
Private database backups retain conversations and diagnostics. Migration 9 adds
separate topics to the main assistant while preserving its previous history.
