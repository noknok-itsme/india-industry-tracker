# India Industry Tracker (auto-updating)

- `data/curated.json` – entries you write by hand (schemes, amounts, your gap/idea notes)
- `data/news.json` – collected automatically by `scripts/update.py`
- `feeds.json` – RSS sources; add a feed = one line (`category`, `sector` or `"auto"`)
- `keywords.json` – keyword lists used to guess the sector for general feeds
- `.github/workflows/update.yml` – runs the script every 6 hours and commits changes
- `index.html` – the frontend (reads both JSON files)

## Setup
1. Push this folder to a new GitHub repo.
2. Settings → Actions → General → Workflow permissions: **Read and write**.
3. Actions tab → "Update tracker data" → **Run workflow** once to test.
4. Settings → Pages → deploy from branch `main`, folder `/ (root)`.

## Run locally
    python scripts/update.py
    python -m http.server 8000   # open http://localhost:8000

## Add a source
Append to `feeds.json`, e.g. a Google News query:
`https://news.google.com/rss/search?q=India+drone+policy+when:7d&hl=en-IN&gl=IN&ceid=IN:en`
