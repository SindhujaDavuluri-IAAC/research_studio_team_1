# 3.0TD tariff what-if, 5 showcase buildings (8 Dec 2026)

Modelled what-if, not shown on the website (UI defaults and exported files unchanged). Made with `python -m step08_compare_investment.tariff_whatif --md ../UI/dec8-tariff-whatif.md` (13 s); runs in `Pipeline/data/roi_whatif/`.

| Building (default run) | VAT | Tariff | Mean price EUR/kWh | Energy bill without solar EUR/yr | Power term EUR/yr | Own-use savings EUR/yr | NPV EUR (option) | Discounted payback | NPV vs PVPC |
|---|---|---|---|---|---|---|---|---|---|
| CEP9 (Institut Quatre Cantons) (`cep9_legal_fee0`) | pays 21% | PVPC 2.0TD price | 0.182 | 19,750 | not modelled | 2,641 | 38,132 (B) | 10 y | - |
| | | 3.0TD | 0.123 | 13,405 | 2,424 | 1,575 (-40%) | 23,800 (B; margin 0.020-0.005: 26,504 to 22,449) | 14 y | -38% |
| A160 (`a160__closed_base_legal_hourly`) | deducts | PVPC 2.0TD price | 0.157 | 124,404 | not modelled | 25,594 | 143,112 (B) | 10 y | - |
| | | 3.0TD | 0.112 | 88,304 | 14,389 | 16,113 (-37%) | 15,641 (B; margin 0.020-0.005: 42,668 to 2,128) | 22 y | -89% |
| P180 (`p180__closed_base_legal_hourly`) | deducts | PVPC 2.0TD price | 0.157 | 142,421 | not modelled | 15,804 | 104,891 (B) | 8 y | - |
| | | 3.0TD | 0.112 | 101,094 | 16,483 | 9,907 (-37%) | 25,604 (B; margin 0.020-0.005: 43,150 to 16,831) | 17 y | -76% |
| Escola Pere IV (`esc_pereiv__closed_base_legal_hourly`) | pays 21% | PVPC 2.0TD price | 0.193 | 24,810 | not modelled | 7,921 | 87,028 (B) | 9 y | - |
| | | 3.0TD | 0.134 | 17,262 | 3,691 | 4,991 (-37%) | 47,640 (B; margin 0.020-0.005: 55,443 to 43,738) | 12 y | -45% |
| Escola Bogatell (`esc_bogatell__closed_base_legal_hourly`) | pays 21% | PVPC 2.0TD price | 0.193 | 26,822 | not modelled | 9,573 | 130,242 (B) | 10 y | - |
| | | 3.0TD | 0.134 | 18,663 | 4,022 | 6,173 (-36%) | 84,529 (B; margin 0.020-0.005: 93,703 to 79,942) | 12 y | -35% |

All money in this table includes each building's taxes: electricity tax 5.11269632% (Ley 38/1992; the temporary 0.5% of RDL 7/2026 ignored) and VAT 21% (Ley 37/1992) for buildings that cannot deduct it (schools, fire station, social services, homes; ASSUMPTION that the public bodies are final consumers). Offices deduct VAT. So the PVPC rows differ from the website, which shows PVPC before tax: website NPV CEP9 30,543, A160 126,375, P180 94,555, Escola Pere IV 64,264, Escola Bogatell 102,732 EUR.
3.0TD energy price = hourly spot (the tool's typical year) + retailer margin 0.010 EUR/kWh (ASSUMPTION; range 0.005-0.020) + the period's 2026 tolls and charges (CNMC Res. 18 Dec 2025, BOE-A-2025-26348; Orden TED/1524/2025, BOE-A-2025-26705; via vedraerp.es). Periods: CNMC Circular 3/2020 art. 7.2. Self-consumption avoids the energy price and the toll (RD 244/2019 art. 17.1; Ley 24/2013 art. 9.5); the power term does not change with solar and is shown only for the bill (ASSUMPTION: contracted power = the highest hourly demand in each period).
Own-use savings: year 1, option shown. Options B, C and B+C come from step 06/07 runs priced with PVPC; their host savings are scaled by the 3.0TD / PVPC price ratio of option A's self-used hours (ASSUMPTION). Guest sales, exports (0.05 EUR/kWh, range 0.03-0.07) and the homes' PVPC 2.0TD are unchanged.
Modelled, not measured: synthetic demand profiles and the tool's typical price year.
