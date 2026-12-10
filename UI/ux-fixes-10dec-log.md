# UI fixes and UX changes, 10 Dec 2026: log

Branch `ux-fixes-10dec`, from `Breno-BRANCH` (e6ab1134). UI only: no data or pipeline reruns.

| Task | Status | What changed |
|---|---|---|
| 0. Monthly bars | Done | Each month's average-day kWh is written up the page above its bar. CEP9's paired bars carry one label per month, the modelled value. |
| 1. Map icons | Done | School, office, housing and fire station icons; a plain dot for any other type (sports centres, the incubator). Legend has the four icons in grey. Clicking an icon opens its building. No building on the list is housing or a fire station yet, so those two icons only show in the legend. |
| 2. Green box | Done | Panels and kWh a year are the big numbers; nameplate, blocks and average day below, with the tooltip. The facts row is gone. CEP9 also shows the real plant's reported figures in the same box and format. |
| 3. Screening drop-down, Roof potential | Done | The roof note goes in with it, so "Usable roof … m²" is now inside the drop-down too. CEP9's title is "How is this case study measured?". |
| 4. Drop-down under the 8,760-hour chart | Done | |
| 5. Option names | Done | New `UI/option-labels.js`: one list of names, used on every tab. |
| 6. Chart order | Done | |
| 7. Green number box | Done | Four across; 2 × 2 on narrow screens. |
| 8. Screening drop-down, Sharing | Done | CEP9's title is "How is this case study measured?". |
| 9. Day chart drop-down | Done | Sharing tab only. The same note on Energy to spare was not in the brief and stays visible. |
| 10. Why sharing can earn less | Done | The two short notes about removed partners moved in here too. |
| 11. Partner switches | Done | See "Choices" below. |
| 12. Heading on one line | Done | 1440 px and wider. |
| 13. Two texts deleted | Done | The demand scenario text is gone from Sharing as well as Investment. |
| 14. Gain or loss block deleted | Done | One message lived only there (no battery because there is no surplus, e.g. SA65). It now shows in "Compare the options". |
| 15. Break-even chart drop-down | Done | |
| 16. Install today | Done | 2026 to 2051. It also shows on screening-only buildings with money results ("all buildings except CEP9"); before, only the worked examples had this chart. |
| 17. Compare the layouts | Done | Zero line stays between 42% and 58% of the card's width. |
| 18. Linking to neighbours | Done | |
| 19. Leaving the Research tab | Done | "Change building" and the browser's Back button both go home, from every tab. |

## Choices

- **Partner switches.** The default community can be smaller than the five listed partners (Escola Pere IV: 1 of 5), so cards can start off. A card that is off shows what that partner would use and save if switched on, from the precomputed results.
- **Slider.** Removed from Sharing, because the switches reach every combination. Kept on Investment, where there are no switches; both use the same partners.
- **Screening buildings.** At most 5 partner cards, with a line counting the other members.

## Checks

- Click-through: CEP9, Escola Pere IV, Escola Bogatell, P180, A160 and CEM Bogatell (screening only); every tab, both panel types, both layouts (120 views). No console errors, no cut labels. Phone (390 px) and tablet (1024 px): no sideways scroll.
- `research_smoke.py`, `check_partner_subsets.py`, `test_local_links.py`: pass.
- `candidates_smoke.py`: updated for tasks 2, 5, 7, 10, 11 and 14, with new checks for tasks 11, 16 and 19. Everything passes except its last part, the Sharing map radar check. **That check already failed before these changes**: it times out because the headless browser draws the 3D map too slowly. With the real graphics card it is unreliable on both versions: the original code passed 2 of 4 runs, this branch 1 of 4, failing in a different place each time. The test was left as it is.
- Not run: `Pipeline/tests/test_step02_roof_source.py` (needs `laspy`, not installed here). No pipeline file changed.
