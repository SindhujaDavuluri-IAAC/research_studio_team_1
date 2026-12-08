# Daria's clarification: Barcelona electricity data, 2025

Source: Daria's message shared by Sindhu on 2 December 2026. Daria confirms the
cleaned Open Data BCN postcode electricity dataset is based on **real measured
Barcelona data**. The separate A160 neighbour hourly-demand model uses a Swiss
source; it is not the source of the Barcelona postcode measurements. This note
records her description; units, precise time-basis and file-level lineage still
need confirmation before using the data as absolute building demand.

For her 2025 cleaning Daria reports:

- Removed the unknown time slot and “Not specified” sector, together under 0.5%.
- Removed 9 January (doubled values); 26 June, 30 August and 7 September
  (near-zero values); and 3 April (residential data missing).
- Removed 7–20 August residential values due to an apparent data error.
- Kept the 28 April blackout because it was a real event.
- For small missing postcode-level days, used per-day averages in her analysis;
  whether and how missing values were filled in the distributed file is not yet
  established.
- From 24 September part of services was relabeled as industry. Daria used
  data through 23 September for cross-sector comparisons and all available
  data for residential analysis, subject to the excluded observations above.
- Found no duplicate or empty cells in her checked data.

These are postcode/sector aggregates, not individual CEP9 meters or directly
observed building-level hourly profiles. Excluded and missing observations must
not be silently treated as zero or as full-year coverage. Don't compare the
post-23-September services and industry labels as a consistent sector series.
The GoiEner-derived shape workflow remains separate from the Swiss-based A160
neighbour model; neither establishes measured CEP9 hourly demand.
