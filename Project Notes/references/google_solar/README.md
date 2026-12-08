# Google Solar API check (26 Nov 2026)

`google_solar_check.py` asks the Google Solar API (buildingInsights) for its panel layout and yearly kWh at a point, to benchmark our step 02-03 layouts (CEP9 first). It asks for your API key when it runs (or reads `GOOGLE_SOLAR_KEY`) and never saves it. Not yet run: it needs a Google Cloud key with the Solar API on. Google's result is a second opinion, not ground truth.
