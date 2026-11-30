"""
Does tuning the hyperparameters change the held-out skill?

The models run with fixed settings (gradient boosting: 300 iterations,
learning rate 0.1, scikit-learn defaults otherwise; random forest: 300 trees,
minimum leaf of 5). Tuning them on the test blocks would leak the test into
the model, so this check tunes on the calibration blocks, which lie in their
own 10 km blocks and are used by neither training nor testing: for each block
assignment every setting of a small grid is fitted on the training blocks,
the one with the highest AUC on the calibration blocks is kept, and the kept
setting and the fixed one are scored on the same test blocks. The paired AUC
difference is tested with the corrected resampled t-test, as elsewhere.

    python -m pipeline.cli -c <config> tuning-check   # -> <output>/tuning_check.json
"""

import itertools
import json
import logging
from collections import Counter
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

GRIDS = {
    "gradient_boosting": {
        "learning_rate": (0.03, 0.1, 0.3),
        "max_iter": (100, 300, 600),
        "max_leaf_nodes": (15, 31, 63),
        "min_samples_leaf": (20, 50),
    },
    "random_forest": {
        "min_samples_leaf": (1, 5, 20),
        "max_features": ("sqrt", 0.5, 1.0),
    },
}
FIXED = {
    "gradient_boosting": {"learning_rate": 0.1, "max_iter": 300,
                          "max_leaf_nodes": 31, "min_samples_leaf": 20},
    "random_forest": {"min_samples_leaf": 5, "max_features": "sqrt"},
}


def _make(kind: str, params: dict, seed: int):
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier

    if kind == "gradient_boosting":
        return HistGradientBoostingClassifier(random_state=seed, **params)
    return RandomForestClassifier(n_estimators=300, class_weight="balanced", n_jobs=-1,
                                  random_state=seed, **params)


def _fit_score(kind, params, X, y, train, score_on, seed):
    from sklearn.utils.class_weight import compute_sample_weight

    model = _make(kind, params, seed)
    if kind == "gradient_boosting":
        model.fit(X[train], y[train], sample_weight=compute_sample_weight("balanced", y[train]))
    else:
        model.fit(X[train], y[train])
    return model.predict_proba(X[score_on])[:, 1]


def run_tuning_check(cfg: dict, processed_dir: Path, output_dir: Path, infra_path: Path,
                     seeds=None, kinds=("gradient_boosting", "random_forest")) -> dict:
    import geopandas as gpd
    from sklearn.metrics import roc_auc_score

    from pipeline.benchmark import SEEDS, corrected_p_value
    from pipeline.feature_extract import extract_features, project_coords
    from pipeline.graph_build import spatial_block_split_three

    seeds = seeds or SEEDS
    infra = gpd.read_file(str(infra_path))
    X, coords, y, _ = extract_features(cfg, infra, processed_dir)
    X = np.ascontiguousarray(X, dtype=np.float32)
    y = np.ascontiguousarray(y).astype(int)
    coords_m = project_coords(np.asarray(coords), cfg["aoi"]["crs"])
    block_m = cfg["graph"].get("block_size_m", 10_000)
    train_ratio = cfg["graph"].get("train_split", 0.8)

    result = {"grids": {k: {p: list(v) for p, v in GRIDS[k].items()} for k in kinds},
              "fixed": {k: FIXED[k] for k in kinds}, "seeds": list(seeds),
              "selection": "highest AUC on the calibration blocks", "models": {}}
    rows = {k: [] for k in kinds}
    for seed in seeds:
        tr, ca, te = spatial_block_split_three(coords_m, train_ratio=train_ratio,
                                               block_size_m=block_m, seed=seed)
        train, calib, test = (m.numpy().astype(bool) for m in (tr, ca, te))
        if len(np.unique(y[test])) < 2 or len(np.unique(y[calib])) < 2:
            logger.warning(f"seed {seed}: test or calibration blocks hold one class, skipped")
            continue
        for kind in kinds:
            names = list(GRIDS[kind])
            best, best_auc = None, -1.0
            for values in itertools.product(*GRIDS[kind].values()):
                params = dict(zip(names, values))
                auc = roc_auc_score(y[calib], _fit_score(kind, params, X, y, train, calib, seed))
                if auc > best_auc:
                    best, best_auc = params, auc
            fixed_calib = roc_auc_score(
                y[calib], _fit_score(kind, FIXED[kind], X, y, train, calib, seed))
            tuned_test = roc_auc_score(y[test], _fit_score(kind, best, X, y, train, test, seed))
            fixed_test = roc_auc_score(
                y[test], _fit_score(kind, FIXED[kind], X, y, train, test, seed))
            rows[kind].append({"seed": seed, "n_test": int(test.sum()),
                               "n_train": int(train.sum()), "chosen": best,
                               "calib_auc_tuned": best_auc, "calib_auc_fixed": fixed_calib,
                               "test_auc_tuned": tuned_test, "test_auc_fixed": fixed_test})
            logger.info(f"seed {seed} {kind}: fixed {fixed_test:.3f}, tuned {tuned_test:.3f} {best}")

    for kind, r in rows.items():
        if not r:
            continue
        diff = np.array([x["test_auc_tuned"] - x["test_auc_fixed"] for x in r])
        calib_gain = np.array([x["calib_auc_tuned"] - x["calib_auc_fixed"] for x in r])
        chosen = Counter(json.dumps(x["chosen"], sort_keys=True) for x in r)
        result["models"][kind] = {
            "n_seeds": len(r),
            "test_auc_fixed_mean": float(np.mean([x["test_auc_fixed"] for x in r])),
            "test_auc_tuned_mean": float(np.mean([x["test_auc_tuned"] for x in r])),
            "test_auc_difference_mean": float(diff.mean()),
            "test_auc_difference_sd": float(diff.std(ddof=1)) if len(diff) > 1 else None,
            "seeds_tuned_ahead": int((diff > 0).sum()),
            "p_value": corrected_p_value(diff, [x["n_test"] / x["n_train"] for x in r]),
            "calib_auc_gain_mean": float(calib_gain.mean()),
            "distinct_settings_chosen": len(chosen),
            "most_chosen": json.loads(chosen.most_common(1)[0][0]),
            "most_chosen_count": chosen.most_common(1)[0][1],
            "per_seed": r,
        }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "tuning_check.json").write_text(json.dumps(result, indent=2))
    logger.info(f"Wrote {output_dir / 'tuning_check.json'}")
    return result
