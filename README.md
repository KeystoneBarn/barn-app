# Barn Home

A real, standalone barn management app — replaces the Claude-artifact prototype.
Real SQLite database, real login roles, real file storage for photos, and its
own web address once deployed.

## What's different from the prototype

| Prototype (Claude artifact)              | This app                                  |
|-------------------------------------------|--------------------------------------------|
| Browser storage, tied to one Claude chat | SQLite database file (`data/barn.db`)      |
| "Owner Area" — a show/hide toggle        | Real password-gated Owner role             |
| Photos stored as base64 text             | Real files in `uploads/`                    |
| Single Mickey-only data model            | All 9 horses have their own full data model |
| Only works inside claude.ai              | Runs anywhere, its own URL when deployed    |

Every feature from the prototype is here: Homepage (weather/pasture note, meds
due, staff whiteboard, voice log, search, all-horse calendar), per-horse pages
(Quick Add, Feed/Med Schedule, Trend chart, Passport + Tack, Timeline,
per-horse Calendar, Owner Area, AI analysis, Log with edit/delete).

## Running it locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Opens at `http://localhost:8501`. First time you tap **🔒 Owner**, you'll be
asked to set a real password (there's a default placeholder password that
only works before that first setup — this closes automatically once you set
your own).

## Turning on the AI features (Analyze trends, Voice log)

These call Claude's API directly, so they need an API key:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
streamlit run app.py
```

Or add it to `.streamlit/secrets.toml`:
```toml
ANTHROPIC_API_KEY = "sk-ant-..."
```

Without a key, every other feature works fine — those two buttons just show a
plain message instead of crashing.

## Appointment briefs (vet, farrier, chiro, etc.)

The home page has a **🩺 Upcoming Appointments** card that shows briefs for
the next 3 weeks. The briefs live in ClickUp, on each appointment task in
the 🐴 Horse Health Log (All Horses) list. The app only reads them, so they
never go stale.

- A brief shows here only once its ClickUp **Brief status** field is set to
  **Approved**. Drafts stay hidden.
- The brief is the `## Brief` section of the task description (or the whole
  description if there's no such heading).
- **Vendor links:** signed in as Owner, open a brief and copy its brief-only
  link (`?brief=…&k=…`). Add it to the end of the app's web address and text
  it to the vendor. That link shows only that one brief, with no sign-in, and
  can't be edited to open anything else.

Add these to Settings > Secrets (or as environment variables):
```toml
CLICKUP_API_TOKEN = "pk_..."   # ClickUp > Settings > Apps > API Token
BRIEF_LINK_SECRET = "any long random phrase"   # signs vendor links
```

## Deploying so your staff can reach it from their phones

**Streamlit Community Cloud (free, easiest):**
1. Push this folder to a GitHub repo (can be private).
2. Go to share.streamlit.io, sign in, click "New app," point it at the repo, `app.py` as the entry file.
3. In the app's Settings > Secrets, paste in `ANTHROPIC_API_KEY = "sk-ant-..."` if you want the AI features live.
4. You get a real URL like `yourapp.streamlit.app` — send that to your staff.

**Important**: Streamlit Community Cloud's filesystem resets on redeploys.
For a barn app with years of photos and records, once this is working the way
you want, the next real step is moving the database and `uploads/` folder to
something persistent (e.g., a small Postgres database + S3-style file
storage). Fine to keep running as-is for testing and early daily use — just
don't consider `data/barn.db` a permanent home for records yet.

## File overview

- `app.py` — the whole UI (Streamlit)
- `db.py` — database schema, seed data, every read/write helper function
- `data/barn.db` — the actual SQLite database (created on first run)
- `uploads/` — entry attachments, tack photos, catalog photos
