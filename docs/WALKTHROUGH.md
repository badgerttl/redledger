# Five-minute synthetic walkthrough

This walkthrough uses only `backend.demo` fixtures. It does not connect to any
assessment targets or enable automated testing capabilities.

## Prepare the demonstration

Install the locked development dependencies and build the frontend as described
in the README. Pick a new directory and a synthetic password:

```bash
export REDLEDGER_DEMO_PASSWORD='Synthetic-demo-password-2026'
python -m backend.demo --synthetic-only --data-dir /tmp/redledger-demo
DATA_DIR=/tmp/redledger-demo REDLEDGER_AI_ENABLED=false \
  REDLEDGER_PUBLIC_URL=http://127.0.0.1:8766 \
  uvicorn backend.main:app --host 127.0.0.1 --port 8766
```

The demo creator reserves the new directory before importing the application and
creates every record through authenticated FastAPI routes. It refuses existing
unmarked directories. Repeating the command for a completed demo returns its
receipt without opening the database or creating duplicates. If creation was
interrupted, keep that directory for inspection and choose a new destination.

Open `http://127.0.0.1:8766`. The local accounts `demo-admin` and `demo-reviewer`
use the synthetic password you supplied. Do not use these example credentials
for a real deployment.

## 1. Understand the engagement

Sign in as `demo-admin`, open **Northstar · Application assurance (synthetic)**,
and review the dashboard. Five findings span High through Info; two have been
remediated. Scope, dates, client details, readiness and recent activity remain
visible without repeating the full asset and finding tables.

Open **Engagement → Scope**. The targets are reserved example addresses; the
rules explicitly exclude real systems. Switch to a narrow viewport to use the
navigation drawer and see the current engagement remain visible.

![Dashboard at a narrow viewport](screenshots/dashboard-mobile.png)

## 2. Triage and assign work

Open **Work → Findings** and select **Export approval needs a named owner**. The
list and detail share a split workspace on desktop. Use arrow keys between rows
and Enter to inspect one. Filter by status or severity, change visible columns,
and save a view for a later review session.

Edit its remediation owner, due date or ticket reference, then save. The history
records the change. Open **Review decisions need a durable history** to inspect a
completed retest and its verification evidence. Start an edit and navigate away
to exercise unsaved-change protection; cancel the navigation to keep your work.

## 3. Inspect evidence without losing the original

Open **Work → Evidence**. Select the original approval screen, then its redacted
copy. Both have capture metadata and integrity hashes. The original remains
independent; the derivative hides a synthetic identifier with opaque pixels.
To create another redacted copy, drag over sensitive content directly on the image.
Draw as many areas as needed, drag a box to move it, and drag its corner handles
to resize it. **Undo**, **Remove selected**, and **Clear areas** let you correct
selections. On a touch screen, draw with a finger. For keyboard use, choose **Add
area** or an existing area, then use arrows to move, Alt + arrows to resize,
Shift for larger steps, and Delete to remove. Enter a reason and choose **Create
redacted copy**. Review the resulting PNG before sharing; the original stays intact.
Unsaved selections are protected when navigating away.

Follow the linked findings and inspect the stored redaction note. Archiving hides
an item from active lists without deleting its original bytes.

## 4. Review an exact report version

Open **Delivery → Reports**. Version history contains a technical report and an
executive report. Select the executive revision, then **Preview**. Four findings
are included; the draft scheduling item is excluded. The client copy uses the
redacted evidence, and internal notes are absent.

Download Markdown, HTML or PDF from this revision. Editing a finding does not
change any of these files. Generate a new revision to include later edits. Choose
**Internal** and explicitly enable notes only when preparing an internal document.
Use **Check readiness** to review missing editorial fields or evidence problems.

![Report workspace controls and version history](screenshots/report-workspace-desktop.png)

## 5. Close the review loop

The seeded executive report already has an independent approval. To try the
workflow, generate another revision as `demo-admin`, sign out, and sign in as
`demo-reviewer`. Open that revision and approve it or request changes with a
comment. The decision is retained against the exact revision and does not alter
the report files. The author cannot sign off their own revision.

## Reproduce the screenshots

Run the demonstration server above, install Playwright's Chromium, and execute:

```bash
REDLEDGER_SYNTHETIC_TESTS=1 \
REDLEDGER_DEMO_DATA_DIR=/tmp/redledger-demo \
REDLEDGER_DEMO_PASSWORD="$REDLEDGER_DEMO_PASSWORD" \
node scripts/capture_demo.cjs
```

The script requires a completed demo receipt, a loopback URL and the expected
synthetic engagement name. It captures six desktop/narrow screenshots into
`docs/screenshots/`. Set `REDLEDGER_DEMO_URL` if using another loopback port.
The images are real browser captures of the fixture, not screenshots of user data.
