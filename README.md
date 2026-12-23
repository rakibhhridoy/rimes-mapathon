# Fermium Hazard Mapper

[![tests](https://github.com/rakibhhridoy/rimes-mapathon/actions/workflows/tests.yml/badge.svg)](https://github.com/rakibhhridoy/rimes-mapathon/actions/workflows/tests.yml)
[![software DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24673945.svg)](https://doi.org/10.5281/zenodo.24673945)
[![data DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23108572.svg)](https://doi.org/10.5281/zenodo.23108572)

Open flood and landslide risk mapping for **all of Bangladesh** (formerly
SGMDI). A pipeline trains flood models on extents mapped from Sentinel-1
radar, scores every model on whole areas held out from training, and
publishes risk for each mapped OpenStreetMap asset and for every division,
district, upazila and union. A national partition of eight flood regions
covers all 61 lowland districts; a landslide model covers the Chittagong Hill
Tracts.

**Live dashboard:** <https://fermium.systems/hazmapper> — open to everyone, no sign-in.

> **This is a research prototype, not a warning service.** Scores describe
> relative susceptibility under typical monsoon conditions; they are not
> forecasts of any specific flood. For official warnings use
> [FFWC](https://www.ffwc.gov.bd) and [BMD](https://www.bmd.gov.bd); in an
> emergency dial 999.

Everything the dashboard displays comes from pipeline outputs in `data/*/output`.
Where an output is missing, the dashboard says so rather than showing a
placeholder — see `tests/test_pipeline.py::TestNoFabricatedData`.

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/rakibhhridoy/rimes-mapathon.git
cd rimes-mapathon
pip install -r requirements-lock.txt     # the exact tested versions (Python 3.11)
```

The web build and the database export also need the GDAL command-line tools
(`ogr2ogr`): `brew install gdal` on macOS, `apt install gdal-bin` on Debian
or Ubuntu. `requirements.txt` gives the minimum versions instead. On Linux without a GPU,
install torch first from the CPU index
(`pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu`).

### 2. Reproduce one region (no Earth Engine needed)

```bash
python scripts/demo.py                   # Sylhet; or --region sw_coastal
```

The demo downloads the region's archive (402 MB for Sylhet) from the data
record, checks it, runs the pipeline from terrain preprocessing to validation
on the archived inputs (the Sentinel-1 flood masks are included), and
compares the new results with the archived ones. On a laptop the pipeline
part takes about six minutes and the run needs about 3 GB of disk; an
interrupted download resumes where it stopped. From a fresh clone:

```
                              this run     archive
assets                          13,374      13,374
flood-prone share                0.147       0.147
validation AUC                   0.934       0.934
AUC vs observed floods           0.934       0.934

Reproduced: every figure agrees with the archive.
```

### 3. Download the data (optional)

Inputs and outputs of the three validation regions and the landslide region
are archived on Zenodo, one archive per region with a manifest of SHA-256
checksums and licences:

> **DOI**: [10.5281/zenodo.23108572](https://doi.org/10.5281/zenodo.23108572) (version 3, October 2026)
> All versions: [10.5281/zenodo.19233967](https://doi.org/10.5281/zenodo.19233967)

Each archive unpacks to `<region>/raw/` (inputs) and `<region>/output/`
(results); `scripts/demo.py` shows where each goes. The national regions are
rebuilt from their configuration files (step 5).

### 4. Launch the map

```bash
python scripts/build_web.py          # database + tiles + overlays, per region
uvicorn web.api:app --port 2030      # then open http://127.0.0.1:2030/
```

No pipeline execution needed — the Zenodo archive includes all pre-computed
outputs. `hazmapper.service` is the systemd unit of the public deployment and
`apps.conf` the nginx parts, including per-IP rate limits, memory caps and the
content security policy.

## Web application (fast path)

The Streamlit dashboard rebuilds its whole map on every interaction, which
ships about 17 MB of HTML each time and takes 10–20 seconds. The web
application serves the same results from a database and vector tiles instead:
first view about 2 seconds, region switch about 0.6 seconds, and panning or
filtering is instant because it happens in the browser.

```bash
python scripts/build_web.py          # database + tiles + overlays, per region
uvicorn web.api:app --port 2030      # API and front end
```

`scripts/build_web.py` reads the same pipeline outputs the dashboard reads and
writes:

| Output | What it holds |
|---|---|
| `web/data/hazmapper.sqlite` | assets, administrative summaries, every metrics file, and an FTS5 search index |
| `web/data/tiles/<region>/*.pmtiles` | assets and hotspots as vector tiles |
| `web/data/tiles/admin/<hazard>_<level>.pmtiles` | divisions, districts, upazilas and unions with each hazard's figures |
| `web/data/overlays/<region>/*.png` | the raster layers the pipeline pre-rendered |

The map draws one administrative level at a time, chosen by zoom: divisions
for the whole country, then districts, upazilas and unions. Flood areas are
coloured by the share of their assets scoring High or Very high (0.50 and
above), summed over every flood region; landslide areas by their mean
susceptibility. Clicking an area, or choosing it in the Division, District,
Upazila and Union pickers, frames it and narrows the assets and counters to
it. geoBoundaries publishes no divisions and no parent links, so
`scripts/admin_areas.py` dissolves divisions from their districts and places
every unit in its parent. After changing only that step,
`python scripts/build_web.py --areas-only` rebuilds the areas in a minute.

The left panel can also show the Department of Disaster Management's official
MRVA scenario maps (flood and storm surge depth by return period, landslide,
earthquake, tsunami and drought), drawn live from UNOSAT's map server with
their own legend and credited to it; nothing from them is stored here, and
the site's Content-Security-Policy must allow `https://unosat-geodrr.cern.ch`
in `img-src` and `connect-src`. Every fading layer has an opacity slider.
The address records the view (hazard, region, area, official map, layers and
position), so "Copy link" shares the exact map, and "Download map" saves the
visible map as a PNG with a title, legend and credits.

Tiles are PMTiles, read by the browser over HTTP range requests, so no tile
server is needed: nginx serving the file is enough. Tiles carry only the
fields the map draws with; the detail card reads the database, so nothing is
duplicated into the tiles for the sake of a popup.

The front end is plain HTML, CSS and JavaScript with MapLibre GL
(`web/static/`). Nothing is computed there: every figure comes from the API,
and every value in the API comes from a file the pipeline wrote.

### Deploying the web application

The public site at <https://fermium.systems/hazmapper/> is the web
application, run by `hazmapper.service` (uvicorn on port 2030, as a
dedicated `hazmapper` user, from a virtual environment in
`/var/www/hazmapper/.venv`). `apps.conf` holds the nginx lines it needs; on
the server they sit in the shared nginx file that serves the rest of
fermium.systems. The basemap is a white relief, Esri's shaded relief in grey with a
hillshade from elevation tiles, without imagery, roads or place names, and
the map opens fitted to every mapped asset of the region.

### Deploying an update to the public server

```bash
# Code comes from git; the database and tiles are built locally and copied.
python scripts/build_web.py
ssh root@server 'cd /var/www/hazmapper && git pull'
# The SSD stores files readable by their owner only, so the upload sets the
# owner, group and modes the hazmapper service needs instead of copying them.
rsync -a --delete --exclude '._*' --no-owner --no-group --chmod=Du=rwx,Dg=rx,Do=,Fu=rw,Fg=r,Fo= \
  web/data/ root@server:/var/www/hazmapper/web/data/
ssh root@server 'chown -R root:hazmapper /var/www/hazmapper \
  && chmod -R u=rwX,g=rX,o= /var/www/hazmapper && restorecon -R /var/www/hazmapper \
  && systemctl restart hazmapper'
```

The Streamlit dashboard in `dashboard/` still runs locally
(`streamlit run dashboard/app.py -- --config config.yaml`) and reads the
pipeline outputs directly, but it is no longer deployed.

### 5. Run the tests

```bash
pytest -q
```

Tests that need pipeline outputs or the web database skip themselves on a
fresh clone, with the reason; continuous integration runs the rest on every
push.

## Re-running the Pipeline (optional)

If you want to regenerate results from scratch instead of using pre-computed outputs:

After any re-run, rebuild the display caches the dashboard reads:

```bash
python preprocess_cache.py
```

```bash
# Full pipeline (all steps)
python -m pipeline.cli run

# Or individual steps
python -m pipeline.cli download      # Step 0: boundaries, SRTM, JRC, WorldPop, border files
python -m pipeline.cli ingest        # Step 1: OSM infrastructure
python -m pipeline.cli preprocess    # Step 2: Reproject, clip, DEM derivatives
python -m pipeline.cli features      # Step 3: Feature extraction
python -m pipeline.cli graph         # Step 4: Spatial k-NN graph
python -m pipeline.cli train         # Step 5-6: Train GNN + embeddings
python -m pipeline.cli krige         # Step 7: Kriging interpolation
python -m pipeline.cli risk          # Step 8-9: Composite risk, aggregation, ranking
python -m pipeline.cli metadata      # Pipeline confidence metrics
python -m pipeline.cli landslide     # CHT landslide susceptibility (optional)
```

## Study Area

- **National partition** (`configs/national/partition.yaml`): eight flood
  regions by flood regime, defined by their districts, covering all 61
  lowland districts; the Chittagong Hill Tracts are the landslide region.
- **Validation regions**: Rangpur & Rajshahi (`config.yaml`), Sylhet and the
  south-west coast, defined by bounding boxes; their outputs are the archived
  data.
- **CRS**: EPSG:32646 (UTM Zone 46N); **grid**: ~500 m

## Pipeline Architecture

| Step | Module | Description |
|------|--------|-------------|
| 0 | `data_download` | Download geoBoundaries, SRTM DEM, JRC water, WorldPop and the country-border files |
| 1 | `data_ingest` | Fetch OSM infrastructure via Overpass API |
| 2 | `data_ingest` | Reproject, clip, compute DEM derivatives, flood labels |
| 3 | `feature_extract` | Extract raster + spatial features at infrastructure points |
| 4 | `graph_build` | Build spatial k-NN graph (k=6) |
| 5-6 | `asset_model` | Fit the asset model (`asset_model.type`, default gradient boosting; GraphSAGE optional), calibrate, score assets |
| 7 | `kriging` | Ordinary Kriging interpolation of flood risk surface |
| 8-9 | `risk_score` | Composite risk (geometric mean of hazard, exposure, vulnerability), hotspots, ranking |

### Administrative levels

Boundaries come from **geoBoundaries gbOpen** (CC BY 4.0, redistributable):
ADM2 districts, ADM3 upazilas and ADM4 unions. Within the study area that is
21 districts, 148 upazilas and 1,339 unions, and the pipeline writes a summary
for each level.

This corrects a mislabelling: the earlier GADM files named `gadm_union.shp`
and `gadm_upazila.shp` actually held **upazilas** and **districts**
(GADM's own `ENGTYPE_3` reads "Upazilla"), so every figure previously labelled
"union" was an upazila. GADM has no union level for Bangladesh, and its licence
forbids redistribution, so it cannot ship in the open data archive either.
Unit names repeat across the country, so each unit also carries an
`admin_label` naming its parent — "Abdullahpur (Gangachara)".

### Two readings of exposure

Every cell carries two composite scores, because "where is infrastructure at
risk" and "where would people be affected" are different questions:

| Column | Exposure measured by | Tends to rank highest |
|---|---|---|
| `composite_risk` | type-weighted count of mapped assets | urban municipalities |
| `composite_risk_people` | WorldPop population density | crowded floodplain settlements |

Both appear on the union and upazila summaries (`mean_risk`,
`mean_risk_people`) and in the dashboard cards. Neither is a substitute for
the other, and the population figures come from WorldPop's *constrained*
product, which holds values only where buildings were detected — scattered
rural settlement can be missed.

### Running another region

Region configs inherit the base config with `extends:` and override only what
differs, so the shared model settings stay in one place:

```bash
python -m pipeline.cli -c configs/sylhet.yaml run
python preprocess_cache.py -c configs/sylhet.yaml
```

Each region writes to its own `data/<region>/` tree (`paths:` in the config),
and the dashboard shows a region selector once more than one has results.
DEM and surface-water tiles are derived from the bounding box, and national
datasets (WorldPop, geoBoundaries, JRC tiles) are cached once in
`data/shared/` and clipped per region.

Available regions: the national partition in `configs/national/` and
`configs/eastern_plains.yaml`, defined by `aoi.districts`; the validation
regions `config.yaml` (Rangpur & Rajshahi), `configs/sylhet.yaml` and
`configs/sw_coastal.yaml`; and `configs/cht.yaml` for landslides.

### OpenStreetMap ingestion

Assets are fetched **by bounding box, in tiles of 0.75°**, not by place name.
Querying `"<Division> Division, Bangladesh"` pulled in assets far outside the
study area — the CHT config covers the hill tracts, while Chittagong Division
reaches the coast and Cox's Bazar — and timed out on the larger divisions.
Results are clipped to the bounding box and each asset is labelled with the
district it falls in.

The main Overpass endpoint allows two connections per address and refuses the
rest outright, so failed queries are retried with a growing pause. Public
mirrors hung or refused when tested, so none is listed by default;
`data.osm.overpass_endpoints` accepts extra endpoints for deployments that
have a reliable one.

### Landslide susceptibility (Chittagong Hill Tracts)

`configs/cht.yaml` enables a landslide model that is **fitted to observed
landslides** rather than assumed:

```bash
python -m pipeline.cli -c configs/cht.yaml download
python -m pipeline.cli -c configs/cht.yaml ingest
python -m pipeline.cli -c configs/cht.yaml preprocess
python -m pipeline.cli -c configs/cht.yaml landslide
```

Mapped landslide locations come from NASA's Cooperative Open Online Landslide
Repository (COOLR); a class-weighted logistic regression is fitted to terrain
at those locations against randomly sampled background points at least 500 m
away, and validated on held-out 10 km blocks. The fitted coefficients,
inventory size and validation AUC are written to
`data/cht/output/landslide_model.json`.

This replaces a hand-picked logistic curve on slope that had never been fitted
to anything, and an "upazila" fallback that sliced the raster into horizontal
bands, labelled them with real upazila names and invented their populations
with a random number generator.

> Juang, C.S., Stanley, T.A., & Kirschbaum, D.B. (2019). Using citizen science
> to expand the global map of landslides: Introducing the Cooperative Open
> Online Landslide Repository (COOLR). *PLOS ONE* 14(7): e0218657.

### Validating against observed floods

The terrain-threshold labels are circular — TWI and HAND are model inputs as
well as the basis of the labels. Sentinel-1 sees standing water directly:

```bash
export EARTHENGINE_PROJECT=your-ee-project   # or set earthengine.project
python -m pipeline.cli sentinel1             # map flood extents for each event
# set data.labels.source: observed in config.yaml, then rerun the pipeline
python -m pipeline.cli validate              # AUC, POD/FAR/CSI vs observed
```

`validate` reports three things separately: how well model scores rank
locations that actually flooded, how well the kriged surface agrees with
observed flooding across the grid, and how closely the old proxy labels match
observed flooding. Results land in `data/output/validation_metrics.json`.

### Modelling notes

- **Sampling** — rasters are sampled in their own CRS and distances computed in
  metres. Sampling a UTM raster with lon/lat silently returns nodata for every
  point, which previously left all terrain features constant and all labels zero.
  The pipeline now aborts if a feature comes out constant or a label column has
  a single class.
- **Labels are observed floods.** Training labels come from Sentinel-1 radar
  extents of past floods (five events for Rangpur & Rajshahi, four for Sylhet,
  four cyclones on the coast), with a pixel labelled flood-prone where it
  flooded in at least two events (one on the coast, where surge floods drain
  between satellite passes). The earlier terrain-threshold proxy is a poor map
  of flooding (probability of detection 0.14 against observed floods in
  Rangpur & Rajshahi), but a model trained on it still ranks well: on the same
  test blocks it reaches AUC 0.81–0.85 against observed floods, against
  0.84–0.87 for the observed-label models on the same single split. Both
  figures come from one block assignment; across five assignments the graph
  model averages 0.795–0.849 by region with a spread of 0.02–0.04, which is
  as large as the label gain itself. The larger gain is in being able to
  validate against real floods at all.
- **The graph earns nothing.** `python -m pipeline.cli benchmark` refits the
  graph network and ordinary tabular models on the same features, assets and
  blocks, over five block assignments. Gradient boosting beats the graph
  network by 0.030 AUC in Rangpur & Rajshahi (p = 0.004, ahead on 5 of 5
  splits) and a random forest by 0.027 in Sylhet (p = 0.04); on the coast the
  models are indistinguishable. Gradient boosting is therefore the default
  (`asset_model.type`), with GraphSAGE kept as an option. The same command
  also compares training labels: observed Sentinel-1 extents beat terrain
  thresholds by 0.137 AUC in Rangpur & Rajshahi, 0.071 in Sylhet and 0.031 on
  the coast. Results land in `<output>/benchmark.json` and
  `<output>/label_comparison.json`.
- **Weights are stress-tested.** `python -m pipeline.cli sensitivity`
  recomputes the composite under other weightings. The cell ranking survives
  (Spearman 0.91–0.99 for exposure and vulnerability weights, 0.96–0.98 under
  random ±50 % perturbation), but about a fifth of the top decile changes
  places, and dropping the access distances from vulnerability moves it a lot
  (0.42–0.59). Results land in `<output>/sensitivity.json`.
- **Further held-out tests (v3.1).** Each repeats the benchmark's block
  assignments and writes a JSON file to the region's output folder.
  - `threshold-metrics`: precision, recall and F1 beside the AUC, at the
    threshold where F1 peaks on calibration blocks (`threshold_metrics.json`).
  - `covariates`, then `covariate-ablation`: fetch dry-season NDVI, topsoil
    clay and mean annual rainfall from Earth Engine, and test whether they, or
    the asset coordinates alone, raise held-out AUC (`covariate_ablation.json`).
    The layers enter a model only when listed under `data.extra_features`.
  - `prediction-spread`: refits the default model on 100 block assignments and
    reports the spread of each asset's held-out probability and how often its
    flag holds (`prediction_spread.json`, per asset in `prediction_spread.npz`).
  - `rolling-origin`: predicts each flood year from the years before it and
    scores it against the record of earlier flooding; `record-checks` relates
    record length to model skill.
  - `refresh-pvalues`: recomputes stored p-values with the corrected resampled
    t-test (Nadeau and Bengio 2003).
- **Checks on the model's own choices (v3.2).** Both reuse the benchmark's
  block assignments.
  - `s1-sensitivity --map`: re-maps every flood event in Earth Engine with VV
    water thresholds of -15 to -18 dB and backscatter drops of 2 to 4 dB, and
    with VH, rebuilds the labels and refits the default model. Reports the
    share of assets relabelled, the rank correlation of held-out scores with
    the published model and the AUC against the published labels
    (`s1_sensitivity.json`; maps in `<output>/s1_sensitivity/`).
  - `tuning-check`: tunes gradient boosting (54 settings) and the random
    forest (9) on the calibration blocks only and scores the chosen setting
    beside the fixed one on the test blocks (`tuning_check.json`).
- **Validation** — whole 10 km blocks are held out (`graph.block_size_m`), split
  between calibration and test. Neighbouring assets share terrain, so a random
  node split measures memorisation rather than skill. Metrics land in
  `data/output/gnn_metrics.json` and `validation_metrics.json`.
- **Two numbers per asset.** `flood_risk` is the raw class-weighted score and
  ranks assets; `flood_probability` is that score passed through an isotonic
  calibration fitted on the calibration blocks, with each fitted level shrunk
  by its Jeffreys estimate so that a level holding three points that all
  flooded reports about 0.88 rather than 1.00. It is an approximate
  probability that the ground floods in at least `min_events` mapped events.
  Flood prevalence differs severalfold between blocks (4 % in the Rangpur
  calibration blocks, 14 % in its test blocks), so the probability is only a
  region-wide approximation and underestimates the most flood-prone areas;
  the calibrated Brier score beats the base rate only narrowly. Never read
  the raw score as a likelihood.
- **Composite risk** is the geometric mean of the three factors, so it keeps the
  0–1 scale of its inputs. Because it is bounded by the weakest factor it rarely
  approaches 1, so cells are also assigned relative classes 1–5 by quantile
  (`risk_class`; class 0 means no mapped exposure).
- **Vulnerability** uses only components with data behind them — population
  density and distances to hospitals, shelters and roads. Components listed in
  `config.yaml` without a raster are excluded and the remaining weights
  renormalised; the applied weights are written to
  `data/output/vulnerability_weights.json`.

### Known limitations

- Radar cannot tell inundated paddy from a flood, and Sentinel-1 passes only
  every 6–12 days, so short-lived surge flooding on the coast is
  under-recorded. The two-event label threshold limits the first problem where
  the data allow it.
- Composite risk is defined only where OpenStreetMap has mapped assets (7% of
  grid cells). Sparse mapping reads as low exposure, not as low risk.
- Composite risk rises with the density of mapped assets, so urban
  municipalities rank highest. That is the intended reading for *infrastructure*
  risk, but it is not a measure of risk to people.
- Areas with no assets mapped in OpenStreetMap (250 of 1,339 unions) get no
  score at all rather than a zero, and are drawn grey on the map.

## Data Sources

| Dataset | Source | Resolution |
|---------|--------|------------|
| Infrastructure | OpenStreetMap (Overpass API) | Vector |
| DEM | SRTM 30m | 30m |
| Water occurrence | JRC Global Surface Water | 30m |
| Population | WorldPop | 100m |
| Admin boundaries | geoBoundaries gbOpen (ADM2 district, ADM3 upazila, ADM4 union) | Vector |

## Outputs

- **GeoJSON**: Ranked assets, union/upazila risk summaries, risk grid, hotspot clusters
- **CSV**: Asset rankings, admin-level summaries
- **GeoTIFF**: Kriged flood risk surface, kriging variance
- **PDF**: Situation report with top at-risk unions and assets
- **Web application**: the public map at <https://fermium.systems/hazmapper/>

### Everything in one database

```bash
python scripts/build_database.py      # -> dist/hazmapper.sqlite
```

writes every input, intermediate and output of all four regions into one
SQLite database with SpatiaLite spatial metadata, so any SQLite client reads
it and QGIS opens its geometry tables as layers. Vector layers and tables are
named `<region>_<file>` (national layers under `shared_`), metrics sit in
`metrics` as JSON that SQLite's JSON functions can query, NumPy arrays in
`arrays`, and models and reports in `files`. Rasters are rows of the
`rasters` table, with the grid described in columns (EPSG code, size, data
type, bounds, transform) and stored as losslessly compressed GeoTIFF bytes,
because SpatiaLite's own raster support is no longer maintained. The
`sources` table gives each item's source file, SHA-256 and licence. The
pipeline itself still works on files; the database is an export of them,
rebuilt after each run.

```sql
-- the validation AUC of every region, straight from the metrics
SELECT region, json_extract(json, '$.assets_vs_observed.held_out_blocks.auc_roc')
FROM metrics WHERE name = 'validation_metrics';
```

```bash
# a raster back out as a GeoTIFF, for QGIS or rasterio
python scripts/build_database.py --extract-raster sylhet_dem_srtm_30m dem.tif
```

## Documentation

- [Technical document](docs/sgmdi_technical_document.pdf): data, models,
  validation, deployment and limitations ([how it is built](docs/README.md))
- [Software article](https://doi.org/10.1016/j.softx.2026.103370) (SoftwareX,
  open access): the system as a whole
- [National partition](docs/national/README.md): regions, events and results
- Web API: interactive documentation at `/api/docs` on any running instance
- [Changelog](CHANGELOG.md)

## Citing this work

If you use this code or its outputs, please cite the article, the software
(MIT licence, see `LICENSE`; citation metadata in `CITATION.cff`) and the data
archive:

> Hasan, M. R., & Zubyer, S. (2027). Fermium Hazard Mapper: flood risk mapping
> trained on radar-observed floods and tested on held-out areas. *SoftwareX*,
> *37*, 103370. https://doi.org/10.1016/j.softx.2026.103370

> Hasan, M. R. (2026). *Fermium Hazard Mapper* (version 3.2.0) [Software].
> Zenodo. https://doi.org/10.5281/zenodo.24673945

> Hasan, M. R. (2026). *Fermium Hazard Mapper: input data and outputs for
> flood and landslide susceptibility in Bangladesh* (version 3).
> Zenodo. https://doi.org/10.5281/zenodo.23108572

## Licence

Source code: MIT (see `LICENSE`). Input datasets keep their own licences —
OpenStreetMap (ODbL), WorldPop (CC BY 4.0), JRC Global Surface Water, SRTM
(public domain) and geoBoundaries (CC BY 4.0). Attribution for
map tiles and data is shown in the dashboard.

Originally developed by Md Rakib Hasan (Fermium Systems) for the RIMES
Mapathon (ResilienceAI track, March 2026), a national competition among 60
university teams in Bangladesh, where its first version was one of 12
finalists.
