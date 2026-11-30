"""
Sensitivity of the flood labels and the model to the Sentinel-1 change detection.

The published masks mark water where VV backscatter during the flood is below
-16 dB and at least 3 dB below the dry-season median. Both numbers are
choices. This module re-maps every configured event over a grid of the two
thresholds, and in VH polarisation, builds the flood labels from each variant
with the region's own rule, and asks two questions:

1. How far do the labels move?  Share of in-country 100 m label cells and of
   assets that change class, and the critical success index of each
   variant's flooded cells against the published ones.
2. Does the model move with them?  The default gradient-boosted model is
   refitted on each variant's labels over the benchmark's block assignments
   and scored on the held-out blocks, against the variant's own labels and
   against the published labels, and its held-out ranking is compared with
   the ranking of the model trained on the published labels.

    python -m pipeline.cli -c <config> s1-sensitivity --map     # Earth Engine
    python -m pipeline.cli -c <config> s1-sensitivity           # labels + refits

Outputs: <output>/s1_sensitivity/<variant>/s1_flood_frequency.tif and
<output>/s1_sensitivity.json. The published masks and labels are untouched.
"""

import copy
import json
import logging
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

DEFAULT = {"polarisation": "VV", "water_threshold_db": -16.0, "backscatter_drop_db": -3.0}

# VV grid around the published thresholds. VH is darker over water and land
# alike, by about 6-8 dB, so its absolute threshold sits lower; three values
# span the range used in the SAR flood-mapping literature.
VARIANTS = (
    [{"polarisation": "VV", "water_threshold_db": w, "backscatter_drop_db": d}
     for w in (-15.0, -16.0, -17.0, -18.0) for d in (-2.0, -3.0, -4.0)]
    + [{"polarisation": "VH", "water_threshold_db": w, "backscatter_drop_db": -3.0}
       for w in (-20.0, -22.0, -24.0)]
)


def variant_name(v: dict) -> str:
    return (f"{v['polarisation'].lower()}_{abs(v['water_threshold_db']):g}db"
            f"_drop{abs(v['backscatter_drop_db']):g}")


def is_default(v: dict) -> bool:
    return all(v[k] == DEFAULT[k] for k in DEFAULT)


def map_variants(cfg: dict, out_root: Path, variants=VARIANTS) -> dict:
    """Map each variant's flood-frequency layer in Earth Engine.

    Only the frequency layer is downloaded, since the labels come from it;
    a variant already on disk is skipped, so an interrupted run resumes.
    """
    from pipeline.sentinel1 import download_image, flood_frequency, init_ee

    ee = init_ee(cfg)
    s1_cfg = cfg.get("sentinel1", {})
    events = s1_cfg["events"]
    aoi = ee.Geometry.Rectangle(cfg["aoi"]["bbox"])
    scale = s1_cfg.get("export_scale_m", 100)
    done = {}
    for v in variants:
        name = variant_name(v)
        path = out_root / name / "s1_flood_frequency.tif"
        if path.exists():
            done[name] = path
            continue
        vcfg = copy.deepcopy(cfg)
        vcfg["sentinel1"].update(v)
        frequency, _, diagnostics = flood_frequency(ee, vcfg, aoi, events)
        counts = {e: {k: x.getInfo() for k, x in d.items()} for e, d in diagnostics.items()}
        empty = [e for e, d in counts.items() if not d["scenes_during"] or not d["scenes_baseline"]]
        if empty:
            raise RuntimeError(f"{name}: no {v['polarisation']} scenes for {empty}")
        logger.info(f"{name}: mapping {len(events)} events")
        download_image(ee, frequency.multiply(100).toByte(), aoi, scale, path)
        (path.parent / "variant.json").write_text(json.dumps(
            {"variant": v, "scene_counts": counts, "scale_m": scale}, indent=2))
        done[name] = path
    return done


def _labels_on_grid(cfg: dict, processed_dir: Path, freq_path: Path):
    """The region's label rule applied to a frequency layer, on the label grid."""
    import rasterio

    from pipeline.data_ingest import _resample_to_ref, flood_threshold_pct

    with rasterio.open(processed_dir / "dem_derivatives" / "twi.tif") as src:
        shape, transform, crs = src.shape, src.transform, src.crs
    freq = _resample_to_ref(str(freq_path), shape, transform, crs)
    n_events = len(cfg["sentinel1"]["events"])
    rule = (cfg["data"].get("labels", {}) or {}).get("min_events", 1)
    return (freq >= flood_threshold_pct(rule, n_events)), (shape, transform, crs)


def _sample(grid: np.ndarray, grid_meta, coords) -> np.ndarray:
    """Grid values at lon/lat points, sampled as the feature extraction samples labels."""
    from rasterio.io import MemoryFile

    from pipeline.feature_extract import sample_raster_at_points

    shape, transform, crs = grid_meta
    profile = {"driver": "GTiff", "height": shape[0], "width": shape[1], "count": 1,
               "dtype": "float32", "crs": crs, "transform": transform, "nodata": -9999}
    with MemoryFile() as mem:
        with mem.open(**profile) as dst:
            dst.write(grid.astype(np.float32), 1)
        return sample_raster_at_points(mem.name, coords)


def run_s1_sensitivity(cfg: dict, processed_dir: Path, raw_dir: Path, output_dir: Path,
                       infra_path: Path, seeds=None, variants=VARIANTS) -> dict:
    import geopandas as gpd

    from pipeline.benchmark import (SEEDS, _fit_predict, _metrics, _tabular_models,
                                    corrected_p_value)
    from pipeline.country import foreign_mask
    from pipeline.feature_extract import compute_centroids, extract_features, project_coords
    from pipeline.graph_build import spatial_block_split_three
    from scipy.stats import spearmanr

    seeds = seeds or SEEDS
    out_root = output_dir / "s1_sensitivity"
    infra = gpd.read_file(str(infra_path))
    X, coords, y_pub, _ = extract_features(cfg, infra, processed_dir)
    X = np.ascontiguousarray(X, dtype=np.float32)
    y_pub = np.ascontiguousarray(y_pub).astype(int)
    points = compute_centroids(infra)
    coord_list = list(zip(points["lon"], points["lat"]))

    published, meta = _labels_on_grid(cfg, processed_dir, raw_dir / "s1_flood_frequency.tif")
    home = ~foreign_mask(cfg, published.shape, meta[1], meta[2])
    # The published label raster must come back from the published frequency.
    y_check = (_sample(published, meta, coord_list) > 0.5).astype(int)
    if not np.array_equal(y_check, y_pub):
        raise RuntimeError("published labels do not reproduce from s1_flood_frequency.tif")

    labels = {}
    for v in variants:
        path = out_root / variant_name(v) / "s1_flood_frequency.tif"
        if not path.exists():
            raise FileNotFoundError(f"{path} missing; run with --map first")
        grid, _ = _labels_on_grid(cfg, processed_dir, path)
        labels[variant_name(v)] = (v, grid, (_sample(grid, meta, coord_list) > 0.5).astype(int))

    coords_m = project_coords(np.asarray(coords), cfg["aoi"]["crs"])
    block_m = cfg["graph"].get("block_size_m", 10_000)
    train_ratio = cfg["graph"].get("train_split", 0.8)
    splits = []
    for seed in seeds:
        tr, _, te = spatial_block_split_three(coords_m, train_ratio=train_ratio,
                                              block_size_m=block_m, seed=seed)
        splits.append((seed, tr.numpy().astype(bool), te.numpy().astype(bool)))

    def fit(y, seed, train, test):
        return _fit_predict("gradient_boosting", _tabular_models(seed)["gradient_boosting"],
                            X, y, train, test, seed)

    reference = {}
    for seed, train, test in splits:
        if len(np.unique(y_pub[test])) > 1:
            reference[seed] = fit(y_pub, seed, train, test)

    results = {}
    for name, (v, grid, y_v) in labels.items():
        g, p = grid[home], published[home]
        both = int((g & p).sum())
        entry = {
            "variant": v, "default": is_default(v),
            "cells_flooded_share": float(g.mean()),
            "cells_changed_share": float((g != p).mean()),
            "cells_csi_vs_published": both / max(int((g | p).sum()), 1),
            "assets_flooded_share": float(y_v.mean()),
            "assets_changed_share": float((y_v != y_pub).mean()),
            "per_seed": [],
        }
        for seed, train, test in splits:
            if seed not in reference or len(np.unique(y_v[test])) < 2 \
                    or len(np.unique(y_v[train])) < 2:
                continue
            s = reference[seed] if entry["default"] and np.array_equal(y_v, y_pub) \
                else fit(y_v, seed, train, test)
            entry["per_seed"].append({
                "seed": seed, "n_test": int(test.sum()), "n_train": int(train.sum()),
                "auc_own_labels": _metrics(y_v[test], s)["auc_roc"],
                "auc_published_labels": _metrics(y_pub[test], s)["auc_roc"],
                "auc_reference": _metrics(y_pub[test], reference[seed])["auc_roc"],
                "rank_correlation_with_reference": float(spearmanr(s, reference[seed])[0]),
            })
        rows = entry["per_seed"]
        if rows:
            for key in ("auc_own_labels", "auc_published_labels",
                        "rank_correlation_with_reference"):
                vals = np.array([r[key] for r in rows])
                entry[key] = {"mean": float(vals.mean()),
                              "sd": float(vals.std(ddof=1)) if len(vals) > 1 else None}
            diff = np.array([r["auc_published_labels"] - r["auc_reference"] for r in rows])
            entry["auc_published_labels_minus_reference"] = {
                "mean": float(diff.mean()),
                "p_value": corrected_p_value(diff, [r["n_test"] / r["n_train"] for r in rows])}
        results[name] = entry
        logger.info(f"{name}: assets changed {entry['assets_changed_share']:.1%}, "
                    f"AUC own {entry.get('auc_own_labels', {}).get('mean', float('nan')):.3f}, "
                    f"rank rho {entry.get('rank_correlation_with_reference', {}).get('mean', float('nan')):.3f}")

    out = {"default": DEFAULT, "label_rule_min_events":
           (cfg["data"].get("labels", {}) or {}).get("min_events", 1),
           "n_events": len(cfg["sentinel1"]["events"]), "seeds": list(seeds),
           "variants": results}
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "s1_sensitivity.json").write_text(json.dumps(out, indent=2))
    logger.info(f"Wrote {output_dir / 's1_sensitivity.json'}")
    return out
