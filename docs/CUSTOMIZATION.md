# Customization

Themes and accent colors remain available in Settings. Existing port hints and
phase guides remain configurable through the source files below.

### Appearance

Settings retains dark/light mode, Crimson/Blue/Green/Slate accents, and text sizing
from 100% to 150%. Saved preferences remain in this browser. Surface and severity
colors adapt to the selected mode; accent changes preserve the neutral workspace.

Shared design tokens and controls live in `frontend/src/index.css`, with Tailwind
mappings in `frontend/tailwind.config.js`. Accent names and swatches are defined
in `frontend/src/theme/documentTheme.js`. Keep primary-button contrast at least
4.5:1 when changing colors. See [UI-DESIGN.md](UI-DESIGN.md) for the visual direction
and browser acceptance matrix.

### Port Recon Hints (`frontend/src/data/portRecommendations.js`)

The Assets view displays "Recommended Enumeration" blocks based on an asset's port summary (e.g. `22/tcp (ssh), 80/tcp (http)`). This file controls what commands are suggested.

**To add or change a port:**

1. Open `frontend/src/data/portRecommendations.js`.
2. Add or edit an entry in `PORT_RECOMMENDATIONS`. Keys are numeric port numbers (`22`, `443`, `8080`, etc.).
3. Each entry has this shape:
   - **`service`** — Short label shown in the UI (e.g. `SSH`, `HTTP`).
   - **`items`** — Array of steps; each step has a `title` (string) and `commands` (array of strings).
4. Command strings support two placeholders:
   - **`{target}`** — Replaced with the asset's hostname or IP.
   - **`{port}`** — Replaced with the port number.
5. **`SERVICE_ALIASES`** maps service names (as Nmap prints them, lowercase) to a port key. Use this if your summary includes a service name but your block is keyed only by port number (e.g. `ssh` → `22`).
6. **`GENERIC_RECOMMENDATION`** is the fallback shown when no port-specific entry matches.

After editing, run `npm run build` in `frontend/` (or let the dev server reload automatically). For Docker, rebuild the image so the updated bundle is included.

---

### Phase Guides (`backend/guides/`)

The in-app **Guides** page (`/guides`) loads Markdown files from `backend/guides/`.

- Files are named `{slug}.md`, matching the phase slugs defined in `backend/routers/phases.py`:
  `reconnaissance`, `scanning_and_enumeration`, `exploitation`, `post_exploitation`, `reporting`
- Edit any `.md` file to update wording, checklists, tooling notes, or methodology to match your org's standards.
- Content is standard Markdown and is rendered in the UI.

No frontend rebuild is needed for guide changes. With `uvicorn --reload`, saving the file is enough; otherwise restart the API process.

**To rename a phase or add a new one:** Update the `PHASES` list in `backend/routers/phases.py` (slug + display name) and add a matching `{slug}.md` under `backend/guides/`. The Guides page builds its tabs dynamically from `/api/phases`.

---
