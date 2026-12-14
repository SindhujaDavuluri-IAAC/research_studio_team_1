# UX fixes, 14 Dec 2026

Five website tasks on branch `ux-fixes-14dec`, one commit each.

## Task 1: Research pipeline, steps 6 and 7 swapped (display only)

- `UI/research.html` lines 83-84: the order is now 5 Building demand, 6 Sharing partners, 7 Prices, 8 Investment, and the `pipe-n` numbers are updated. Each card keeps its folder name (`step07_share_energy`, `step06_prices_and_battery`). No `Pipeline/` folder was renamed.
- Line 76: the card-head note now reads "nine steps in `Pipeline/`; folder numbers are the code names".
- Line 152: the same swap in the old file list (`06 Sharing partners`, `07 Prices`). It now sits in the "Files and folders behind it" drop-down.
- Line 537: "the demand and price models (step 5 and step 7)", since Prices is now step 7. A search of `UI/` found no other list of the nine steps.

## Task 2: "Where the buildings are" shows CEP9 only

- `UI/research.html` line 214: the eyebrow reads "Institut Quatre Cantons (CEP9)", and the `#s1-casepick` case picker is removed.
- `UI/app.js` `siteMap` (line 377 onwards): it draws only the case where `case === "cep9"`. The picker buttons and the A160 legend line are gone. The 100 m ring, the dashed-outline legend row and the cadastral records table (CEP9 rows) are unchanged.
- A160 is untouched everywhere else.

## Task 3: owner view toggle groups left-aligned

- `UI/owner.css` line 259:
  - `.layout-picker` changes from `justify-content:center` to `flex-start`.
  - `.layout-picker .hourly-control` changes from `align-items:center` to `flex-start`.
- `UI/owner.css` line 63: `.ew-note` changes from `text-align:center` to `left`.
- No other control-group rule in `owner.css` or `owner.js` centred a group. The remaining `align-items:center` rules centre items vertically within a row. The text inside the `#seg-wp` and `#seg-orient` buttons stays centred.
- Checked on all 4 tabs for Escola Pere IV (desktop and 500 px) and for CEP9 (desktop).

## Task 4: quieter limitation note

- `UI/owner.css` line 62: `.hypo-note` no longer has the yellow background, gold border or brown text. It is now `color:#758b7d`, `font-size:12px`, `line-height:1.5`, `padding:0`, with `margin:0 0 16px` kept. The text is unchanged.
- It is used in `index.html` (roof, sharing and investment notes) and `hourly-charts.js` ("Not run yet"). All of them now read as quiet grey text.
- `UI/owner.css` line 65: `.pvgis-note` (purple, PVGIS-only roofs) shares the `hypo-note` class. It now carries its own padding, border and font, so its look is unchanged. It isn't yellow, so it is out of scope.
- No other note on the 4 tabs used the yellow colours.

## Task 5: system architecture graphic

- **Reference image:** `UI/design/system-architecture-pdf-p6.png` isn't in the repo, so the graphic follows the written box spec.
- **Markup:** `UI/research.html` lines 89-137, in the pipeline card under the step list.
  - The graphic, "How the system fits together", has legend chips for Data, Models, AI beta, Analysis and Output.
  - Its boxes a-n and the three items (localised storage, share nearby, grid export) are HTML in a 4-column CSS grid, with icons from one inline SVG sprite.
  - A note on solid and dashed arrows sits under it.
- **File list:** the old four-column list is kept in a collapsed "Files and folders behind it" drop-down (line 138).
- **Arrows:** a new file, `UI/arch-graphic.js`, loaded after `app.js`, draws them.
  - It reads the boxes' positions and draws elbow arrows into one SVG overlay, on load, on resize (ResizeObserver) and after the fonts load.
  - AI beta arrows are dashed in #4a6fa5; the others are 1.5 px #70887a.
- **Styles:** `UI/research-theme.css` from line 144, under `/* 14 Dec 2026: system architecture graphic */`, with the category colours as specified.
  - Below 860 px the columns stack (Data, Models, Results, Analysis, Output), the SVG is hidden and a "↓" sits between groups.
  - This also covers the embedded Research view, at 600-860 px.
- **Accessibility:** the wrapper has `role="img"` and an `aria-label` that describes the flow in sentences. The box text stays real text.

## Checks

- **Syntax:** Node isn't installed on this machine, so `app.js`, `arch-graphic.js` and `owner.js` were compiled in headless Chrome (`new Function`). All three are fine.
- **Tests:** `py -m pytest UI/tests -q` gives 50 passed (`test_local_links`, `test_no_step_words`). `py UI/tests/research_smoke.py` passed on desktop and mobile.
- **Console:** no errors on `index.html`, `research.html` (1440 and 500 px), Escola Pere IV (all 4 tabs, 1440 and 500 px) or CEP9 (all 4 tabs).
