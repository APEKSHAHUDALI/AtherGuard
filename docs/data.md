# Data sources and licences

AetherGuard downloads every input from its public source; nothing under `data/` is committed. Each run records every
downloaded file with its source, URL and licence in a local manifest (`manifests/data_manifest.jsonl`, git-ignored).

| Source | Used for | Terms |
|---|---|---|
| NASA IMERG (GPM) | Daily and half-hourly rain | NASA open data (Earthdata login) |
| NOAA GFS | Forecast rain | Public domain |
| ECMWF IFS open data | Forecast rain and ensemble | CC BY 4.0 |
| IMD gridded and real-time rainfall | Rain, confidence cross-check | IMD data terms; verify before redistribution |
| NOAA GHCN-Daily | Rain gauges | Public domain |
| CHIRPS v2.0 | Historical rain | See chc.ucsb.edu/data/chirps |
| NASA POWER / MERRA-2 | Historical soil wetness | NASA open data |
| Open-Meteo archive, ERA5 / ERA5-Land | Case-study point series | CC BY 4.0 (Open-Meteo; Copernicus Climate Change Service) |
| Copernicus DEM GLO-90 | Terrain | Free with attribution (ESA / Copernicus) |
| ESA WorldCover, SoilGrids, OpenStreetMap roads | Static inputs | CC BY 4.0; CC BY 4.0; ODbL |
| NASA Global Landslide Catalog, COOLR, NSIDC High Mountain Asia | Landslide records | NASA / NSIDC terms |
| LHASA v2 landslide nowcast | Benchmark | NASA open data (GES DISC); cite Stanley et al. 2021 |
| GeoNames, OpenStreetMap Nominatim | Place names, geocoding | CC BY 4.0, credit GeoNames; ODbL, credit "© OpenStreetMap contributors" |
| geoBoundaries | District boundaries | ODbL (India), public domain (Nepal), CC BY 3.0 (Bhutan) |

The Nepal BIPAD register has no stated licence: its rows stay on the machine that downloaded them and are never
committed. A number that depends on them is shown beside the licence-clean number and labelled, and adoption decisions
rest on the licence-clean records.

A NASA Earthdata login in `~/_netrc` (Windows) or `~/.netrc` (entry for `urs.earthdata.nasa.gov`) is needed for the IMERG
downloads and to re-download the NASA and NSIDC landslide catalogs; every other source is open.
