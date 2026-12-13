# /hub - Open the Internship Hub

The Internship Hub is a local web interface over this workspace: a **Today** view (agenda, KPIs, suggested next command), a **Board** (tracker kanban: drag a card to change its status), **Discover** (`/rank`'s shortlist with one-click `/apply` commands), **Deadlines** (program watchlist and calendar export), **Network** (referral contacts) and **Prep** (practice heatmap and weakest topics).

It runs entirely on this machine (`127.0.0.1` only), never calls Claude and never touches the network. Its buttons copy a slash command for the user to paste back here.

## Step 1: Start it

Tell the user to run this in a **separate terminal** from the repo root, because it keeps running until Ctrl+C:

> **Windows:** run these tools as `python`, not `python3`. A python.org install ships no `python3`, so that name reaches the Microsoft Store alias, which either exits 49 with no output (#669) or starts a separate Store Python without the packages `pip` installed (such as pypdf). `.claude/settings.json` allows both spellings.

```bash
python3 tools/internship_hub.py --open
```

It prints the URL (default `http://127.0.0.1:8765/`) and opens it in the browser. `--port <N>` picks another port when 8765 is busy.

Do not start it yourself in this session - a long-running server would block the conversation.

## Step 2: What writes where

- Board drags change only the `status` column of `job_search_tracker.csv`. For stage details, archives and follow-ups, still run `/outcome <company>` - the Hub reminds the user.
- Deadlines, Network and Prep forms write `internships/watchlist.csv`, `internships/contacts.csv` and `internships/prep_log.csv` through `tools/internship_data.py`, the same validation the CLI uses.
- All of these files are personal data and gitignored.
