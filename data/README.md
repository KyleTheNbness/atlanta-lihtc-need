# Data

Raw files go in `raw/` and are never edited by hand. Anything derived goes in `processed/` and should be reproducible from code in `src/` or `notebooks/`.

Large files (> ~50 MB) should not be committed; add a download note here instead.

| File / source | What it is | Where to get it | In repo? |
|---|---|---|---|
| `raw/ga_2024_9pct_awards.xlsx` | Georgia DCA 2024 9% LIHTC applications, scores, award status, coordinates | Georgia DCA | Yes |
| `raw/BuildingPermits2019_2024.csv` | City of Atlanta building permits 2019-2024 (Accela), 38k records | `python src/ingest/permits.py` (ArcGIS item 655f985f43cc40b4bf2ab7bc73d2169b) | No (download script) |
| Tear Down Analysis | Single-family demolish-then-rebuild parcels 2010-2020, yearly improvement values and owners | https://services5.arcgis.com/5RxyIIJ9boPdptdo/arcgis/rest/services/Tear_Down_Analysis/FeatureServer | TODO |
| LIHTC site score | QAP-style score for any point in the Metro 11 | https://kmcalist682336.github.io/sitelineLIHTC/ | Via course tool |
| HUD LIHTC Database | All LIHTC properties, placed-in-service year | https://www.huduser.gov/portal/datasets/lihtc.html | TODO |
| National Housing Preservation Database (NHPD) | Subsidized properties and subsidy end dates | https://preservationdatabase.org/ | TODO |
| HUD CHAS | Cost burden by income, tract level | https://www.huduser.gov/portal/datasets/cp.html | TODO |
| ACS 5-year (Census) | Renters, income, rent | https://data.census.gov/ | TODO |
