# AI conversations

Choose the shared model once in **Settings → AI chat → Chat model**, then select
**Save chat model**. The engagement assistant, asset assistant and finding
discussions use that setting. Model selection is no longer a step in each chat.
An administrator manages this application setting. **Refresh models** reloads the
list from the configured provider.

AI still requires the server administrator to set `REDLEDGER_AI_ENABLED=true`
and configure `LLM_PROXY_URL`. The provider may be local or cloud-backed. Sending
a message shares its conversation context with that provider; provider retention
rules apply. Disabling AI on the server stops new AI requests.

## Separate conversations in the assistant

Open an engagement's **Assistant** and choose **New chat** for a new topic. Type a
message and press **Enter** or **Send**; use **Shift+Enter** for a new line. Each
conversation has its own saved history, so a new topic does not clear another.
The first message supplies a title, and the rename control lets you change it.

Use the conversation list to return to a topic. On narrow screens it scrolls
horizontally beside New chat; on desktop it scrolls vertically. The assistant
fits the available window height, with scrolling contained in the conversation
and topic list while the composer stays visible. The selected conversation is
reflected in the URL, so a link or reload can return to it. Drafts are retained
in this browser tab while navigating between topics and sections.

Sending saves your question immediately and starts a background reply. You can
leave Assistant, reload the page, or choose **New chat** and ask another question
while the first conversation is still working. Return to a conversation to see
its latest progress and saved reply. Each conversation permits one pending reply;
different conversations can run concurrently. The configured provider determines
whether model requests execute together or wait in its own queue.

Finished replies show an **Unread** badge in the conversation list. The
**Assistant** navigation item shows the number of unread replies in the current
engagement, including while you work in another section. Open a conversation in
a visible browser tab and view its latest messages to mark loaded replies read.
If you scroll up to read older messages, new replies stay unread until you return
to the bottom. Simply listing chats or
leaving a background tab open does not mark them read. Read status belongs to
your account, persists across reloads, and does not clear another member's badges.

**Stop** cancels only the selected conversation's pending reply and preserves
the question and any partial answer. Failed requests also retain the question
and partial text. If the application server restarts, unfinished replies are
marked interrupted rather than silently disappearing or being sent again.

Deleting a conversation removes only that conversation and its messages, after
confirmation. Other chats remain. Conversation access follows the engagement's
existing permissions: viewers can read; editors and administrators can write.
Histories are shared with authorized engagement members.

Existing assistant history appears as **Previous conversation** after upgrade.
Migration 9 adds conversation records and a message-to-conversation link without
rewriting original message IDs, content or timestamps. Legacy chat API routes
continue to address the previous conversation. Complete private recovery backups
preserve all conversations; legacy engagement transfer ZIPs remain incomplete.
Migration 10 adds background reply records without changing existing messages.
Migration 11 adds per-account read receipts; saved replies remain unchanged.
Older replies initially appear unread because earlier versions did not record
who had viewed them; opening each conversation clears its badge for your account.

## Engagement context

The main Assistant shows **Engagement context connected**. Ask questions directly:
“What is in scope?”, “Which hosts expose HTTPS in the uploaded Nmap scan?”,
“Summarize open high-severity findings”, or “What routes exist in this project?”
There is no additional context-selection or confirmation step before sending.

The model starts with a compact inventory of the current engagement. It uses
read-only, paginated list/search/read tools for relevant details instead of
receiving the entire database upfront. Supported records include engagement
information and rules, written and structured scope, assets and ports, engagement
and asset notes, findings and their notes/history, linked labels, imported tool
outputs, Semgrep results and scan diagnostics, saved AI review results and retained
inline source, checklists, activity, evidence metadata, report text and reviews,
and credential metadata without secret values. Replies are instructed to cite
record labels and application links. The UI shows when lookups are running.

Repository source is also available to administrators when a repository is
associated with the engagement through a Semgrep scan or an AI code-review job
whose saved file path is inside the upload library. The model can list files,
search source and read line-numbered excerpts to follow route registrations,
imports, mount prefixes and middleware. A merely uploaded, unscanned repository
is not implicitly associated; run its scan/review in the engagement first.
Source access remains administrator-only because the upload library is shared.
The separate asset assistant and legacy generic chat endpoint retain their
existing behavior.

### Coverage and limits

All record queries are scoped to the active engagement. The server rechecks
account/membership access during lookups. Other conversations, unrelated
engagements, authentication records, credential secret values, private recovery
records and quarantine data are excluded. Evidence is metadata-only: captions,
integrity hashes and redaction relationships do not establish image contents.
Binary evidence, PDF bytes and arbitrary filesystem files are not inspected.
Imported text can contain sensitive information; sending permits the configured
provider to receive relevant engagement text and associated source.

The assistant sees retained data, not missing original bytes. Existing Nmap
imports retain at most 50,000 characters of raw XML; their parsed assets and
port summaries are separately available. Older imports may therefore be incomplete.
Current uploaded source may differ from the scan. Symlinks, binaries, common
secret files and dependency/build directories are excluded from source snapshots.
Source snapshots permit up to 100 MiB of text per question, 1 MiB per file,
20,000 files/exclusions per repository and depth 40; no code executes.

Use a model supporting OpenAI-compatible tool calls. Unsupported requests return
a clear model-selection error rather than pretending records were consulted.
Each answer allows 12 lookup rounds and 48 executed lookups in total, with
larger parallel batches accepted within that total budget, and approximately
180,000 characters of conversation plus retrieved context. Long supplied history
is reduced to a 120,000-character allowance with a notice; saved history is not
removed. Model context limits may be smaller. Requests asking for “all” records
or routes must paginate until complete or explicitly disclose incomplete coverage.
Responses stream as they arrive, allow 8,192 output tokens, and can request up to
two continuations when the provider reports a length limit. Provider accuracy
and honest completeness reporting still need human review.

This capability uses existing engagement records and requires no database migration.

## Discuss an individual finding

Expand a Semgrep result and choose **Discuss finding with AI**. Select the matching
uploaded repository when source context is needed, then ask your question. For
example: “Which endpoint reaches this handler, and where is it registered?”
Press **Enter** or **Send** directly. There is no required preview or sharing
checkbox before each message. **Conversation context** explains what is attached.

The initial model context contains the finding, its location, an excerpt from the
affected source file, repository paths and recent conversation history. The model
can search and read related files as needed to trace imports, callers, middleware
and route registrations. It does not receive the entire repository upfront and
cannot execute repository code. Expand **Repository lookups** on a reply to see
the searches and file reads it requested.

The shared uploaded-repository library remains administrator-only. Editors can
chat about findings without repository access. Replies may quote source and are
visible to engagement members. Uploaded source may differ from the version used
for the scan; select the matching repository and verify the reported location.
See [Semgrep source-context limits](SEMGREP.md#finding-discussions-and-repository-context)
for exclusions, lookup budgets and model requirements.

## Replies and long answers

Replies render Markdown, including inline code and fenced code blocks with copy
controls. Long code blocks scroll horizontally instead of being clipped.

Finding discussions request up to 8,192 output tokens per model response. If the
provider reports `finish_reason: length`, RedLedger automatically requests up to
two continuations and retains the combined answer. If it is still incomplete,
or a continuation fails after useful text has arrived, the partial answer is
retained and **Continue reply** lets you ask for the rest. Provider output and
context limits still apply; the app cannot infer truncation when a provider
incorrectly reports a completed response.

Finding discussions no longer stop after 20 replies. Saved history is retained;
up to three previous exchanges are included in each new finding request, so long
conversations may need a reminder of earlier details. The engagement assistant
fits its outgoing history to the configured context budget and reports when older
messages are left out.

## Asset assistant

The asset assistant uses the same model selected in Settings. It sends your
message and its chat history directly. Its optional asset-context checkbox adds
asset details, linked finding summaries, credential metadata without secret
values, and notes. This checkbox is not required to send a message. Leave it off
when that additional context is unnecessary.

Provider failures include a content-free diagnostic code (such as
`provider_timeout`, `provider_empty_reply` or `provider_invalid_json`). Server
logs record only that classification, never prompts, lookup arguments or raw
provider errors. Valid lookup batches larger than four no longer fail the answer.
