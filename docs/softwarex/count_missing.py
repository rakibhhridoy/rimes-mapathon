"""
Count, for each national flood region, the assets whose raster features or
flood label fall on a missing value, using the rule of
pipeline/feature_extract.py (NaN, below -9000, the raster's nodata value, or
outside the raster). Writes <output>/missing_values.json per region, which
build_national.py reads for the manuscript's missing-value macros.

    python docs/softwarex/count_missing.py
"""

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dashboard.data.regions import region_config, region_paths  # noqa: E402
from pipeline.feature_extract import compute_centroids  # noqa: E402

REGIONS = ["north_west", "jamuna_east", "haor", "central", "west_central",
           "south_west", "eastern_plains", "chattogram_coast"]
FACILITIES = ["hospital", "school", "flood_shelter", "road", "irrigation"]


def missing(path: Path, lonlat: np.ndarray) -> np.ndarray:
    with rasterio.open(path) as src:
        xy = lonlat
        if src.crs is not None and src.crs.to_epsg() != 4326:
            tf = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
            xy = np.column_stack(tf.transform(lonlat[:, 0], lonlat[:, 1]))
        v = np.array([s[0] for s in src.sample(map(tuple, xy))], dtype=float)
        left, bottom, right, top = src.bounds
        bad = (np.isnan(v) | (v < -9000)
               | ~((xy[:, 0] >= left) & (xy[:, 0] <= right)
                   & (xy[:, 1] >= bottom) & (xy[:, 1] <= top)))
        if src.nodata is not None:
            bad |= v == src.nodata
    return bad


def main() -> None:
    for region in REGIONS:
        cfg, paths = region_config(region), region_paths(region)
        proc = paths["processed"]
        infra = compute_centroids(gpd.read_file(paths["raw"] / "infrastructure_raw.gpkg"))
        lonlat = np.column_stack([infra["lon"].values, infra["lat"].values])
        deriv = proc / "dem_derivatives"
        terrain = {"elevation": proc / "dem_reprojected.tif", "slope": deriv / "slope.tif",
                   "twi": deriv / "twi.tif", "hand": deriv / "hand.tif",
                   "flow_acc": deriv / "flow_accumulation.tif"}
        any_terrain = np.zeros(len(infra), bool)
        row = {"assets": int(len(infra))}
        for name, path in terrain.items():
            bad = missing(path, lonlat)
            row[name] = int(bad.sum())
            any_terrain |= bad
        row["terrain_any"] = int(any_terrain.sum())
        row["label"] = int(missing(proc / "flood_observed_labels.tif", lonlat).sum())
        pop = ROOT / cfg["data"]["vulnerability"]["population_path"]
        row["population_empty"] = int(missing(pop, lonlat).sum())
        row["absent_facility_types"] = [t for t in FACILITIES if t not in set(infra["asset_type"])]
        out = paths["output"] / "missing_values.json"
        out.write_text(json.dumps(row, indent=1))
        print(region, row)


if __name__ == "__main__":
    main()
