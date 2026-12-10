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

## Round 2

UI only again: no data or pipeline reruns. New file `UI/type-icons.js`.

| Task | Status | What changed |
|---|---|---|
| 1. Home loading picture | Done | The logo on plain cream, fading in. It stays until the 3D city has drawn (8 seconds at most), so no blank white map shows in between. The jpg is still in `assets`, not used. |
| 2. Home markers | Done | The icon alone, green or yellow, thin white outline, 25% larger. The legend matches. |
| 3. Monthly bar labels | Done | Horizontal, 4 px above each bar. 11 px where it fits; the text shrinks on narrow cards (10 px for Escola Pere IV at 1280 px). On a phone with four-digit values the label takes two lines. |
| 4. 8,760-hour chart legend | Done | Legend row and hint 25% larger. |
| 5. All listed partners by default | Done | Two results still need a step 08 rerun; see "Step 08" below. |
| 6. One icon set | Done | Home map, legend, building list, partner cards and map panel. A map pin stands for types with no icon of their own (sports centre, civic centre, incubator). |
| 7. Partners found panel, Sharing | Done | On a phone it is hidden here, because it would cover the small map; the cards do the same job. |
| 8. Range circle, Investment | Done | Both maps draw the same circle with the same code. Sharing's had a faint fill inside the 150 m ring; removed, so both have none. |
| 9. Slider out, panel in, Investment | Partly done | Built as asked. "Share with neighbours" has no money result for some switch combinations; see "Step 08". On a phone the panel sits inside the tab. |

### Step 08: two gaps the page cannot fix

1. **No sharing money when a default partner is off.** `partner_subset_options` in `step08_financials/roi.py` only counts partners in the old default community. A combination without any of them has no "share" result: Escola Pere IV, P180 and A160 with the first partner off, and Escola Bogatell with only its 4th or 5th on. The page now shows "Not worked out for these partners", and the recommendation is picked from the options left. The Sharing tab's numbers are not affected.
2. **Break-even chart a straight line.** The combinations store the first year's money, not one value per year. With all partners on, the chart repeats year 1, so its 25-year end is too high: Escola Pere IV 207,932 instead of 179,054 euros for the published community, Escola Bogatell 343,150 instead of 293,859, A160 414,445 instead of 355,396. The break-even year (2034) and the net present values are right.

Fix: let step 08 count every listed partner and write yearly values per combination, then rerun it.

### Choices

- **Arrows.** P180 drew no arrows because its neighbours' positions are stored elsewhere in its case file; A160 used an older list. Both now draw all 5.
- **Highlights.** ArcGIS draws 8 highlight groups at most, which left the fifth partner's building uncoloured and the hover invisible. The groups were rearranged; both now show.
- **Legal, fixed (P180).** None of its listed partners are members on that route, so the switches are greyed, as on the cards.
- **Compare the layouts.** Each layout has its own top 5, so with every partner off another layout can still say "not worked out".

### Checks

- Click-through of CEP9, Escola Pere IV, Escola Bogatell, P180, A160, and CEM Bogatell, SA65 and Incubadora (screening only), at 1280 px: no console errors, nothing overlapping on the map, partner switches in step between map, cards and Investment. Phone (390 px), 1024 and 1440 px: no sideways scroll.
- `test_local_links.py`, `check_partner_subsets.py` (156 rows, 0 failed), `research_smoke.py`: pass.
- `candidates_smoke.py`: updated where it expected the old default partners, with new checks for the shared switches and the removed slider. Everything passes except the Sharing map radar check, which times out in software graphics **as it did before round 2**. Run on the real graphics card, that check passed.
