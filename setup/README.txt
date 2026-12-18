OMEGA 2026 — one manual step to switch on automation

1. Open .github/workflows/refresh.yml in this repository.
2. Click Edit (pencil).
3. Delete all text in the editor.
4. Paste the content of the apply/refresh.yml file (from the build chat folder).
5. Commit changes to main.

That commit starts the workflow. It runs the engine (about 15-30 s), commits
fresh data/ (index.json, days/*.json, news.json, ledger.json, performance.json),
fetches the fonts, and deploys the 5-page site to GitHub Pages.
Then it repeats every 30 minutes on its own.

Optional: Settings -> Actions -> General -> Workflow permissions ->
"Read and write permissions" (so the data commit persists between runs).
Check: Settings -> Pages -> Source = "GitHub Actions".
