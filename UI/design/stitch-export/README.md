# Google Stitch handoff

This folder contains current screen captures for manual import into the [Roofscapes Stitch project](https://stitch.google.com/projects/15516450235999637621):

- `owner-homepage.png` — homepage with the Barcelona 3D city map and building chooser
- `owner-roof.png` — A160 roof potential
- `owner-sharing.png` — A160 sharing
- `owner-investment.png` — A160 investment
- `research-roof-comparison.png` — installed panels compared with modelled layouts
- `research-production-demand.png` — hourly solar and building-demand comparison
- `research-investment.png` — ROI and investment sensitivity comparisons
- `research-ai-models.png` — research AI/model information

Regenerate screenshots from the project root with:

```powershell
.venv\Scripts\python.exe UI/design/export_stitch_previews.py
```

The captures include the live 3D map and are ready for import. This session does not have a Stitch upload connector, so they have not been added to the external project. Current editable screen references are in `../stitch-reference/`.
