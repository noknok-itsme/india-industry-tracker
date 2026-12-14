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

## Weekly AI research suggestions

The optional AI research pipeline is isolated from the original collector:

- `scripts/ai_research.py` reads recent `data/news.json` items and existing `data/curated.json` context.
- It submits at most 20 unique, public article URLs per Gemini request and enables Gemini URL Context so the model can retrieve the supplied webpages and PDFs.
- The script checks Gemini's URL retrieval metadata and only accepts sources explicitly reported as successfully retrieved. If fewer than two articles are retrieved, it skips publishing suggestions.
- Some websites block automated retrieval, require login, or use paywalls. Those articles are not bypassed and cannot be treated as read.
- It writes only `data/ai_suggestions.json`; it never edits the manually curated or automatically collected news files.
- `.github/workflows/ai-research.yml` runs weekly (Sunday 07:53 IST) and can also be started manually from Actions.
- Suggestions include evidence links, a confidence label and a validation checklist. They are proposals, not verified facts.
- The workflow opens/updates a pull request for human review. Merge the PR only after checking the sources and claims. The workflow does not merge suggestions automatically.

### Enable the AI workflow

1. Create a Gemini API key in [Google AI Studio](https://aistudio.google.com/apikey).
2. Add it under Settings → Secrets and variables → Actions as repository secret `GEMINI_API_KEY`.
3. In Settings → Actions → General → Workflow permissions, keep **Read and write permissions** enabled.
4. In the same settings page, enable **Allow GitHub Actions to create and approve pull requests**. This lets the workflow open a review PR; it does not merge or approve it.
5. Open Actions → Weekly AI industry research → Run workflow to test it. Check the run logs and review PR.

The AI workflow uses a separate suggestions dataset and branch. The existing news collector, `data/news.json`, and `data/curated.json` remain separate and are not modified by the AI script.
