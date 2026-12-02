# Google Stitch handoff

This folder is the upload-ready preview set for the current site:

- `owner-roof.png` — A160 roof potential
- `owner-sharing.png` — A160 sharing
- `owner-investment.png` — A160 investment
- `research-production-demand.png` — hourly solar and building-demand comparison
- `research-ai-models.png` — research AI/model information

Regenerate screenshots from the project root with:

```powershell
.venv\Scripts\python.exe UI/design/export_stitch_previews.py
```

Google Stitch: https://stitch.google.com/?pli=1. The Stitch upload connector is not available in this Codex session, so these previews are prepared locally for import; no external project was modified. Current editable screen references are in `../stitch-reference/`.
