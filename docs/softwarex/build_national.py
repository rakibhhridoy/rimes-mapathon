"""
Write the SoftwareX manuscript's national-partition table from pipeline outputs.

Like docs/build_numbers.py for the other documents, nothing here is typed by
hand: each row reads a region's validation, benchmark and label-comparison
files, so rerunning a region and this script updates the table.

    python docs/softwarex/build_national.py     # -> docs/softwarex/national.tex,
                                                #    docs/figures/fig_national.pdf
                                                #    and the chain figure's counts

The chain figure's national counts (docs/figures/chain_d3/counts_national.json)
are written here too; render them with `node render.mjs --national` and
`rsvg-convert -f pdf -o ../fig_chain_national.pdf chain_national.svg`. The
SoftwareX chart (Fig. 1) is drawn by `node render.mjs --softwarex` and
`rsvg-convert -f pdf -o ../fig_chain_softwarex.pdf chain_softwarex.svg`.

Where a region has run `tuning-check` and `s1-sensitivity`, the Tune* and Sens*
macros and docs/figures/fig_s1_sensitivity.pdf are written as well.
"""

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dashboard.data.regions import REGION_CONFIGS, region_paths  # noqa: E402

OUT = Path(__file__).with_name("national.tex")
TABLE = Path(__file__).with_name("national_table.tex")
PARTITION = ROOT / "configs" / "national" / "partition.yaml"
CHAIN = ROOT / "docs" / "figures" / "chain_d3"
UNIONS = ROOT / "data" / "shared" / "geoboundaries" / "BGD_ADM4.geojson"
DISTRICTS = ROOT / "data" / "shared" / "geoboundaries" / "BGD_ADM2.geojson"
FIGURE = ROOT / "docs" / "figures" / "fig_national.pdf"
SPREAD_FIGURE = ROOT / "docs" / "figures" / "fig_spread.pdf"
SENS_FIGURE = ROOT / "docs" / "figures" / "fig_s1_sensitivity.pdf"

# Okabe-Ito colours, which stay distinct for colour-blind readers, one per
# flood region; the landslide region is grey and hatched.
REGION_COLOURS = ["#E69F00", "#56B4E9", "#009E73", "#F0E442",
                  "#0072B2", "#D55E00", "#CC79A7", "#44AA99"]


def event_windows(partition: dict) -> int:
    """Distinct Sentinel-1 event windows over every region of the partition."""
    from pipeline.cli import _load_config

    windows = set()
    for region in partition:
        _, _, config = REGION_CONFIGS[region]
        for event in _load_config(str(ROOT / config))["sentinel1"]["events"]:
            windows.add((event["start"], event["end"]))
    return len(windows)


def event_years(partition: dict) -> tuple[int, int]:
    """First and last year of the Sentinel-1 events behind the labels."""
    from pipeline.cli import _load_config

    years = [int(event["start"][:4])
             for region in partition
             for event in _load_config(str(ROOT / REGION_CONFIGS[region][2]))["sentinel1"]["events"]]
    return min(years), max(years)


def write_chain_counts(partition: dict, assets: int) -> None:
    """The chain figure's counts for the national partition."""
    counts = json.loads((CHAIN / "counts.json").read_text())
    n_windows = event_windows(partition)
    counts.update({
        "regions": len(partition), "assets": assets, "events": n_windows,
        "events_label": f"{n_windows} event windows",
        "unions": len(_json(UNIONS)["features"]),
    })
    (CHAIN / "counts_national.json").write_text(json.dumps(counts, indent=2) + "\n")


COUNTRIES = ROOT / "data" / "shared" / "naturalearth" / "ne_10m_admin_0_countries.geojson"
MAP_EXTENT = (88.0, 92.75, 20.55, 26.7)     # lon, lat limits of the national maps


def map_furniture(ax, plt, neighbours, scale_at=((MAP_EXTENT[0] + MAP_EXTENT[1]) / 2, 20.8), arrow_at=(92.35, 25.95),
                  ticks=True):
    """Neighbouring countries, a lon/lat graticule, a north arrow and a scale bar,
    for a map drawn in geographic coordinates."""
    import numpy as np

    lon0, lon1, lat0, lat1 = MAP_EXTENT
    neighbours.plot(ax=ax, facecolor="#ececec", edgecolor="#b0b0b0", linewidth=0.3, zorder=0)
    ax.set_facecolor("#f7fbff")                       # sea and anything outside land
    ax.set_xlim(lon0, lon1)
    ax.set_ylim(lat0, lat1)
    ax.set_aspect(1 / np.cos(np.radians((lat0 + lat1) / 2)))
    if ticks:
        ax.set_xticks([89, 90, 91, 92], [rf"{v}\textdegree E" for v in (89, 90, 91, 92)])
        ax.set_yticks([21, 22, 23, 24, 25, 26], [rf"{v}\textdegree N" for v in range(21, 27)])
        ax.tick_params(labelsize=6, length=2, pad=1.5)
        ax.grid(color="#9e9e9e", lw=0.25, ls=(0, (2, 2)), zorder=0.5)
    else:
        ax.set_xticks([]); ax.set_yticks([])
    for side in ax.spines.values():
        side.set_linewidth(0.5)
    # north arrow: a filled half and an open half, with N above
    x, y = arrow_at
    ax.annotate("", xy=(x, y + 0.45), xytext=(x, y), zorder=5,
                arrowprops=dict(arrowstyle="-|>,head_width=0.25,head_length=0.5",
                                color="black", lw=0.8))
    ax.text(x, y + 0.5, r"\textbf{N}", ha="center", va="bottom", fontsize=7, zorder=5)
    # scale bar of 100 km, two 50 km segments, at the bar's own latitude
    # centred across the map, in the open sea below the 21 N line, labels under the bar
    xc, y0 = scale_at
    deg = 50 / (111.32 * np.cos(np.radians(y0)))
    x0 = xc - deg
    for i, fc in enumerate(("black", "white")):
        ax.add_patch(plt.Rectangle((x0 + i * deg, y0), deg, 0.07, facecolor=fc,
                                   edgecolor="black", lw=0.4, zorder=5))
    for i, label in ((0, "0"), (1, "50"), (2, "100")):
        ax.text(x0 + i * deg, y0 - 0.04, label, ha="center", va="top", fontsize=5.5, zorder=5)
    ax.text(x0 + 2 * deg + 0.06, y0 + 0.035, "km", ha="left", va="center", fontsize=5.5, zorder=5)


def location_inset(fig, rect, countries, bangladesh):
    """Bangladesh, in red, within South Asia."""
    ax = fig.add_axes(rect)
    countries.plot(ax=ax, facecolor="#e0e0e0", edgecolor="#9e9e9e", linewidth=0.2)
    bangladesh.plot(ax=ax, facecolor="#c0392b", edgecolor="#c0392b", linewidth=0.3)
    ax.set_xlim(66, 100); ax.set_ylim(5, 37)
    ax.set_aspect(1 / 0.94)
    ax.set_facecolor("#f7fbff")
    ax.set_xticks([]); ax.set_yticks([])
    ax.text(78.5, 21.5, "India", ha="center", va="center", fontsize=7, color="#555555", style="italic")
    ax.annotate("Bangladesh", xy=(90.2, 22.9), xytext=(88.0, 15.5), ha="center", va="center",
                fontsize=7, color="#c0392b", fontweight="bold",
                arrowprops=dict(arrowstyle="-", color="#c0392b", lw=0.5, shrinkA=1, shrinkB=1))
    for side in ax.spines.values():
        side.set_linewidth(0.5)
    return ax


def _countries():
    import geopandas as gpd
    from shapely.geometry import box

    world = gpd.read_file(COUNTRIES)[["ADM0_A3", "geometry"]]
    asia = gpd.clip(world, box(60, 0, 105, 40))
    asia["geometry"] = asia.geometry.simplify(0.05)
    near = gpd.clip(world, box(85, 18, 95, 29))
    near = near[near["ADM0_A3"] != "BGD"]
    near["geometry"] = near.geometry.simplify(0.005)
    return asia, near, asia[asia["ADM0_A3"] == "BGD"]


def _json(path: Path) -> dict:
    with open(path) as handle:
        return json.load(handle)


def region_row(region: str, name: str) -> dict:
    out = region_paths(region)["output"]
    validation = _json(out / "validation_metrics.json")
    benchmark = _json(out / "benchmark.json")["summary"]
    labels = _json(out / "label_comparison.json")["summary"]["observed_minus_proxy"]
    assets = len(_json(out / "risk_ranked_assets.geojson")["features"])
    meta = _json(out / "pipeline_metadata.json")
    boosting = benchmark["gradient_boosting"]
    return {
        "key": region, "name": name, "assets": assets,
        "rate": meta["label_positive_rate"],
        "auc": boosting["auc_mean"], "sd": boosting["auc_sd"],
        "observed": validation["assets_vs_observed"]["held_out_blocks"]["auc_roc"],
        "gain": labels["mean"], "ahead": labels["seeds_observed_ahead"], "seeds": labels["n_seeds"],
        "graph": benchmark["graph_vs_best_baseline"]["auc_difference_mean"],
        **threshold_fields(out),
    }


def threshold_fields(out: Path) -> dict:
    """Precision, recall and F1 at the calibration-block threshold, and the
    covariate test, when those stages have been run for the region."""
    fields = {}
    path = out / "threshold_metrics.json"
    if path.exists():
        t = _json(path)
        s = t["summary"]
        fields |= {
            "share": sum(r["test_positive_rate"] for r in t["per_seed"]) / len(t["per_seed"]),
            "precision": s["gradient_boosting"]["precision"]["mean"],
            "recall": s["gradient_boosting"]["recall"]["mean"],
            "f1": s["gradient_boosting"]["f1"]["mean"], "f1_sd": s["gradient_boosting"]["f1"]["sd"],
            "twi_auc": s["twi_only"]["auc_roc"]["mean"], "twi_f1": s["twi_only"]["f1"]["mean"],
            "rf_auc": s["random_forest"]["auc_roc"]["mean"],
            "lr_auc": s["logistic_regression"]["auc_roc"]["mean"],
        }
    path = out / "prediction_spread.json"
    if path.exists():
        p = _json(path)
        fields |= {"spread_splits": p["n_splits"], "spread_min": p["min_predictions"],
                   **{f"spread_{k}": v for k, v in p["summary"].items()}}
    path = out / "covariate_ablation.json"
    if path.exists():
        c = _json(path)["summary"]
        fields |= {"cov_gain": c["auc_difference_mean"], "cov_p": c["p_value"],
                   "cov_ahead": c["seeds_covariates_ahead"], "cov_seeds": c["n_seeds"]}
        if "variants" in c:
            fields["xy_gain"] = c["variants"]["+xy_coordinates"]["auc_difference_mean"]
            for name in ("ndvi_dry", "clay", "rain_annual"):
                fields[f"{name}_gain"] = c["variants"][f"+{name}"]["auc_difference_mean"]
    path = out / "tuning_check.json"
    if path.exists():
        t = _json(path)["models"]
        for kind, short in (("gradient_boosting", "gb"), ("random_forest", "rf")):
            m = t[kind]
            fields |= {f"tune_{short}_diff": m["test_auc_difference_mean"],
                       f"tune_{short}_p": m["p_value"],
                       f"tune_{short}_ahead": m["seeds_tuned_ahead"],
                       f"tune_{short}_distinct": m["distinct_settings_chosen"],
                       f"tune_{short}_calib_gain": m["calib_auc_gain_mean"]}
    path = out / "s1_sensitivity.json"
    if path.exists():
        fields["sens"] = _json(path)["variants"]
    return fields


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def make_spread_figure(rows: list[dict]) -> None:
    """(a) per-asset spread of held-out probability over the block assignments;
    (b) how often an asset's flag holds when the training blocks change."""
    import geopandas as gpd
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    plt.rcParams.update({"text.usetex": True, "font.family": "serif", "font.size": 8,
                         "axes.linewidth": 0.6, "xtick.major.width": 0.6,
                         "ytick.major.width": 0.6})
    districts = gpd.read_file(DISTRICTS)
    # about 200 m, invisible at print size; the full outlines make an 8 MB file
    districts["geometry"] = districts.geometry.simplify(0.002)
    fig = plt.figure(figsize=(390 / 72, 3.9))
    ax_map = fig.add_axes([0.075, 0.16, 0.36, 0.76])
    ax_bar = fig.add_axes([0.66, 0.25, 0.33, 0.67])

    map_furniture(ax_map, plt, _countries()[1])
    districts.plot(ax=ax_map, facecolor="#f2f2f2", edgecolor="#bdbdbd", linewidth=0.2, zorder=1)
    lon, lat, sd = [], [], []
    for r in rows:
        d = np.load(region_paths(r["key"])["output"] / "prediction_spread.npz")
        ok = np.isfinite(d["sd"])
        lon.append(d["lon"][ok]); lat.append(d["lat"][ok]); sd.append(d["sd"][ok])
    lon, lat, sd = map(np.concatenate, (lon, lat, sd))
    order = np.argsort(sd)              # widest spreads drawn last, on top
    points = ax_map.scatter(lon[order], lat[order], c=sd[order], s=0.15, cmap="magma_r",
                            vmin=0, vmax=0.3, linewidths=0, rasterized=True, zorder=2)
    bar = fig.colorbar(points, cax=fig.add_axes([0.11, 0.065, 0.29, 0.022]),
                       orientation="horizontal", extend="max")
    bar.set_label("standard deviation of held-out probability", fontsize=7)
    bar.ax.tick_params(labelsize=6.5)
    fig.text(0.005, 0.925, r"\textbf{a}\enspace Spread of each asset's score",
             fontsize=8.5, va="bottom")

    y = list(range(len(rows)))[::-1]
    for yi, r in zip(y, rows):
        t, f = 100 * r["spread_share_flag_consistent"], 100 * r["spread_fixed_share_consistent"]
        ax_bar.plot([t, f], [yi, yi], color="#bdbdbd", lw=1.2, zorder=1)
        ax_bar.plot(t, yi, "o", ms=4.5, mfc="white", mec="black", mew=0.7, zorder=2)
        ax_bar.plot(f, yi, "o", ms=4.5, color="#3b0f70", mec="black", mew=0.4, zorder=3)
    ax_bar.set_yticks(y, [rf"{i}\enspace {r['name']}" for i, r in enumerate(rows, start=1)])
    ax_bar.set_xlim(35, 100)
    ax_bar.set_xlabel(r"assets whose flag never changes (\%)")
    ax_bar.grid(axis="x", color="#e5e5e5", lw=0.5)
    ax_bar.set_axisbelow(True)
    ax_bar.spines[["top", "right"]].set_visible(False)
    ax_bar.legend(handles=[
        plt.Line2D([], [], marker="o", ls="none", mfc="white", mec="black", ms=4.5,
                   label="threshold from calibration blocks"),
        plt.Line2D([], [], marker="o", ls="none", color="#3b0f70", mec="black", ms=4.5,
                   label="fixed share of assets")],
        loc="upper center", bbox_to_anchor=(0.4, -0.16), ncol=2, fontsize=6.5, frameon=False)
    ax_bar.set_title(r"\textbf{b}\enspace Stability of the flag", loc="left", fontsize=8.5)

    fig.savefig(SPREAD_FIGURE, bbox_inches="tight", pad_inches=0.02, dpi=400)
    plt.close(fig)
    print(f"{SPREAD_FIGURE}")


def make_sensitivity_figure(rows: list[dict]) -> None:
    """Labels and held-out ranking under each Sentinel-1 change-detection setting:
    (a) share of assets whose label changes, (b) rank correlation of the held-out
    scores with those of the model trained on the published labels."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"text.usetex": True, "font.family": "serif", "font.size": 8,
                         "axes.linewidth": 0.6, "xtick.major.width": 0.6,
                         "ytick.major.width": 0.6})
    variants = rows[0]["sens"]
    names = [n for n, v in variants.items() if not v["default"]]
    names = ([n for n in names if variants[n]["variant"]["polarisation"] == "VV"]
             + [n for n in names if variants[n]["variant"]["polarisation"] == "VH"])
    n_vv = sum(variants[n]["variant"]["polarisation"] == "VV" for n in names)

    def label(n):
        v = variants[n]["variant"]
        return (f"{v['polarisation']} ${v['water_threshold_db']:g}$ / "
                f"${abs(v['backscatter_drop_db']):g}$")

    fig, axes = plt.subplots(2, 1, figsize=(390 / 72, 4.4), sharex=True)
    panels = (("assets_changed_share", 100, r"assets relabelled (\%)",
               r"\textbf{a}\enspace Labels against the published labels"),
              ("rank_correlation_with_reference", 1, r"rank correlation",
               r"\textbf{b}\enspace Held-out ranking against the published model"))
    xs = list(range(len(names)))
    for ax, (key, scale, ylab, title) in zip(axes, panels):
        for i, r in enumerate(rows):
            vals = [scale * (r["sens"][n][key]["mean"] if isinstance(r["sens"][n][key], dict)
                             else r["sens"][n][key]) for n in names]
            ax.plot([x + (i - (len(rows) - 1) / 2) * 0.07 for x in xs], vals, "o", ms=3.2,
                    color=REGION_COLOURS[i], mec="black", mew=0.3,
                    label=rf"{i + 1}\enspace {r['name']}")
        ax.axvline(n_vv - 0.5, color="#bdbdbd", lw=0.6)
        ax.set_ylabel(ylab)
        ax.grid(axis="y", color="#e5e5e5", lw=0.5)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_title(title, loc="left", fontsize=8.5)
    axes[1].set_xticks(xs, [label(n) for n in names], rotation=55, ha="right", fontsize=6.5)
    axes[1].set_xlabel("polarisation, water threshold (dB) / drop below the dry season (dB)")
    axes[0].legend(loc="upper left", bbox_to_anchor=(1.0, 1.02), fontsize=6.5, frameon=False)
    fig.savefig(SENS_FIGURE, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print(f"{SENS_FIGURE}")


def sensitivity_macros(rows: list[dict]) -> list[str]:
    """Ranges over regions and settings, VV grid and VH apart, default excluded."""
    def collect(pol, key, sub=None):
        out = []
        for r in rows:
            for v in r["sens"].values():
                if v["default"] or v["variant"]["polarisation"] != pol or key not in v:
                    continue
                out.append(v[key][sub] if sub else v[key])
        return out

    lines = [f"\\newcommand{{\\SensSettings}}{{{len(rows[0]['sens']) - 1}}}"]
    for pol in ("VV", "VH"):
        changed = collect(pol, "assets_changed_share")
        csi = collect(pol, "cells_csi_vs_published")
        rho = sorted(collect(pol, "rank_correlation_with_reference", "mean"))
        delta = collect(pol, "auc_published_labels_minus_reference", "mean")
        own = collect(pol, "auc_own_labels", "mean")
        lines += [
            f"\\newcommand{{\\Sens{pol}ChangedMin}}{{{100 * min(changed):.1f}}}",
            f"\\newcommand{{\\Sens{pol}ChangedMax}}{{{100 * max(changed):.1f}}}",
            f"\\newcommand{{\\Sens{pol}CSIMin}}{{{min(csi):.2f}}}",
            f"\\newcommand{{\\Sens{pol}RhoMin}}{{{rho[0]:.2f}}}",
            f"\\newcommand{{\\Sens{pol}RhoMedian}}{{{rho[len(rho) // 2]:.2f}}}",
            f"\\newcommand{{\\Sens{pol}DeltaAUCMin}}{{{min(delta):.3f}}}",
            f"\\newcommand{{\\Sens{pol}DeltaAUCMax}}{{{max(delta):.3f}}}",
            f"\\newcommand{{\\Sens{pol}OwnAUCMin}}{{{min(own):.3f}}}",
            f"\\newcommand{{\\Sens{pol}OwnAUCMax}}{{{max(own):.3f}}}",
        ]
        p = collect(pol, "auc_published_labels_minus_reference", "p_value")
        sig = [d for d, q in zip(delta, p) if q < 0.05]
        lines += [
            f"\\newcommand{{\\Sens{pol}Cases}}{{{len(delta)}}}",
            f"\\newcommand{{\\Sens{pol}Significant}}{{{len(sig)}}}",
            f"\\newcommand{{\\Sens{pol}SignificantLower}}{{{sum(d < 0 for d in sig)}}}",
        ]
    # VV settings within 1 dB of the default in both thresholds.
    near = []
    for r in rows:
        for v in r["sens"].values():
            var = v["variant"]
            if (not v["default"] and var["polarisation"] == "VV"
                    and abs(var["water_threshold_db"] + 16) <= 1
                    and abs(var["backscatter_drop_db"] + 3) <= 1):
                near.append(v)
    lines += [
        f"\\newcommand{{\\SensNearChangedMax}}{{{100 * max(v['assets_changed_share'] for v in near):.1f}}}",
        f"\\newcommand{{\\SensNearRhoMin}}{{{min(v['rank_correlation_with_reference']['mean'] for v in near):.2f}}}",
    ]

    # Regions whose ranking moves most (lowest VV rank correlation), and
    # whether they are also the regions with the rarest floods.
    def min_rho(r):
        return min(v["rank_correlation_with_reference"]["mean"] for v in r["sens"].values()
                   if not v["default"] and v["variant"]["polarisation"] == "VV")

    low = sorted(rows, key=min_rho)[:3]
    rarest = sorted(rows, key=lambda r: r["share"])[:3]
    top = max(rows, key=lambda r: r["share"])
    lines += [
        f"\\newcommand{{\\SensLowRhoRegions}}{{{_join([r['name'] for r in low])}}}",
        f"\\newcommand{{\\SensLowRhoShareMin}}{{{100 * min(r['share'] for r in low):.1f}}}",
        f"\\newcommand{{\\SensLowRhoShareMax}}{{{100 * max(r['share'] for r in low):.1f}}}",
        f"\\newcommand{{\\SensLowRhoAreRarest}}{{{'yes' if {id(r) for r in low} == {id(r) for r in rarest} else 'NO'}}}",
        f"\\newcommand{{\\SensTopShareRegion}}{{{top['name']}}}",
        f"\\newcommand{{\\SensTopShareRhoMin}}{{{min_rho(top):.2f}}}",
        f"\\newcommand{{\\SensTopShare}}{{{100 * top['share']:.1f}}}",
    ]
    return lines


def tuning_macros(rows: list[dict]) -> list[str]:
    """Tuned minus fixed held-out AUC over the regions, per model."""
    import math

    from pipeline.tuning import GRIDS

    size = {k: math.prod(len(v) for v in g.values()) for k, g in GRIDS.items()}
    words = {9: "nine", 18: "eighteen"}
    lines = [f"\\newcommand{{\\TuneGridGB}}{{{size['gradient_boosting']}}}",
             f"\\newcommand{{\\TuneGridRF}}{{{words.get(size['random_forest'], size['random_forest'])}}}"]
    for short in ("gb", "rf"):
        d = [r[f"tune_{short}_diff"] for r in rows]
        S = short.upper()
        lines += [
            f"\\newcommand{{\\Tune{S}DiffMin}}{{{min(d):.3f}}}",
            f"\\newcommand{{\\Tune{S}DiffMax}}{{{max(d):.3f}}}",
            f"\\newcommand{{\\Tune{S}Significant}}{{{sum(r[f'tune_{short}_p'] < 0.05 for r in rows)}}}",
            f"\\newcommand{{\\Tune{S}PMin}}{{{min(r[f'tune_{short}_p'] for r in rows):.2f}}}",
            f"\\newcommand{{\\Tune{S}Better}}{{{sum(x > 0 for x in d)}}}",
            f"\\newcommand{{\\Tune{S}DistinctMin}}{{{min(r[f'tune_{short}_distinct'] for r in rows)}}}",
            f"\\newcommand{{\\Tune{S}DistinctMax}}{{{max(r[f'tune_{short}_distinct'] for r in rows)}}}",
            f"\\newcommand{{\\Tune{S}CalibGainMax}}{{{max(r[f'tune_{short}_calib_gain'] for r in rows):.3f}}}",
        ]
        # The region with the largest gain, and the range over the others.
        top = max(rows, key=lambda r: r[f"tune_{short}_diff"])
        rest = [r[f"tune_{short}_diff"] for r in rows if r is not top]
        lines += [
            f"\\newcommand{{\\Tune{S}TopRegion}}{{{top['name']}}}",
            f"\\newcommand{{\\Tune{S}TopSD}}{{{top['sd']:.3f}}}",
            f"\\newcommand{{\\Tune{S}RestMin}}{{{min(rest):.3f}}}",
            f"\\newcommand{{\\Tune{S}RestMax}}{{{max(rest):.3f}}}",
        ]
    return lines


def write_table(rows: list[dict]) -> None:
    """Held-out skill of the default model by region, beside its baselines."""
    def f(v, d=3):
        return "--" if v is None else f"{v:.{d}f}"

    def signed(v):
        return "--" if v is None else f"{v:+.3f}"

    lines = [
        "% Written by docs/softwarex/build_national.py from the pipeline outputs; do not edit.",
        "\\begin{tabular}{@{}lrccccccccrr@{}}",
        "\\toprule",
        " & & \\multicolumn{4}{c}{Default model (gradient boosting)} & RF & LR & "
        "\\multicolumn{2}{c}{Wetness index} & \\multicolumn{2}{c}{$\\Delta$AUC when added} \\\\",
        "\\cmidrule(lr){3-6}\\cmidrule(lr){7-7}\\cmidrule(lr){8-8}\\cmidrule(lr){9-10}\\cmidrule(l){11-12}",
        "Region & Floods (\\%) & AUC & Precision & Recall & F1 & AUC & AUC & AUC & F1 & "
        "Covariates & Coordinates \\\\",
        "\\midrule",
    ]
    for i, r in enumerate(rows, 1):
        lines.append(
            f"{i} {r['name']} & {100 * r['share']:.1f} & {f(r['auc'])} $\\pm$ {f(r['sd'])} & "
            f"{f(r['precision'])} & {f(r['recall'])} & {f(r['f1'])} $\\pm$ {f(r['f1_sd'])} & "
            f"{f(r['rf_auc'])} & {f(r['lr_auc'])} & {f(r['twi_auc'])} & {f(r['twi_f1'])} & "
            f"{signed(r.get('cov_gain'))} & {signed(r.get('xy_gain'))} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    TABLE.write_text("\n".join(lines) + "\n")


def make_figure(partition: dict, landslide: list[str], rows: list[dict]) -> None:
    """(a) the partition on a map; (b) each region's AUC on held-out blocks and
    against observed floods; (c) the AUC won by training on radar labels."""
    import geopandas as gpd
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    # LaTeX sets the text, so the figure reads in the article's own typeface
    plt.rcParams.update({"text.usetex": True, "font.family": "serif", "font.size": 8,
                         "axes.linewidth": 0.6, "xtick.major.width": 0.6,
                         "ytick.major.width": 0.6})
    districts = gpd.read_file(DISTRICTS)
    districts["geometry"] = districts.geometry.simplify(0.002)
    region_of = {d: r for r, spec in partition.items() for d in spec["districts"]}
    region_of.update({d: "cht" for d in landslide})
    districts["region"] = districts["shapeName"].map(region_of)
    regions = districts.dissolve(by="region").reset_index()
    asia, near, bangladesh = _countries()

    order = list(partition)
    colour = dict(zip(order, REGION_COLOURS))
    # Drawn at the article's text width (390 pt), so it prints unscaled and its
    # labels keep their size. The map, in longitude and latitude with its
    # graticule, north arrow and scale bar, fills the top row beside the
    # location inset and the key; the charts share the bottom row.
    height = 6.0
    fig = plt.figure(figsize=(390 / 72, height))
    ax_map = fig.add_axes([0.075, 0.47, 0.42, 0.48])
    ax_auc = fig.add_axes([0.555, 0.10, 0.255, 0.27])
    ax_gain = fig.add_axes([0.845, 0.10, 0.135, 0.27], sharey=ax_auc)

    map_furniture(ax_map, plt, near)
    for _, unit in regions.iterrows():
        if unit["region"] == "cht":
            gpd.GeoSeries([unit.geometry]).plot(ax=ax_map, facecolor="#d9d9d9", edgecolor="#8c8c8c",
                                                 hatch="////", linewidth=0.3, zorder=2)
        else:
            gpd.GeoSeries([unit.geometry]).plot(ax=ax_map, facecolor=colour[unit["region"]],
                                                 edgecolor="white", linewidth=0.5, zorder=2)
    districts.boundary.plot(ax=ax_map, color="white", linewidth=0.15, zorder=3)
    for i, region in enumerate(order, start=1):
        point = regions.loc[regions["region"] == region].geometry.iloc[0].representative_point()
        ax_map.annotate(rf"\textbf{{{i}}}", (point.x, point.y), ha="center", va="center", fontsize=7.5,
                        zorder=4, bbox=dict(boxstyle="circle,pad=0.18", fc="white", ec="none", alpha=0.9))
    inset = location_inset(fig, [0.60, 0.70, 0.30, 0.25], asia, bangladesh)
    inset.set_title("Location in South Asia", fontsize=7, loc="left", pad=2)
    key = [Patch(facecolor=colour[r], edgecolor="white", label=rf"{i}\enspace {rows[i - 1]['name']}")
           for i, r in enumerate(order, start=1)]
    key.append(Patch(facecolor="#d9d9d9", edgecolor="#8c8c8c", hatch="////",
                     label="Hill Tracts (landslide)"))
    key.append(Patch(facecolor="#ececec", edgecolor="#b0b0b0", label="neighbouring countries"))
    key_legend = fig.legend(handles=key, loc="upper left", bbox_to_anchor=(0.595, 0.665), frameon=False,
               fontsize=6.5, handlelength=1.4, labelspacing=0.45)
    fig.text(0.005, 0.955, r"\textbf{a}\enspace National partition", fontsize=8.5, va="bottom")

    y = list(range(len(rows)))[::-1]
    labels = [rf"{i}\enspace {r['name']} ({r['assets']:,})" for i, r in enumerate(rows, start=1)]
    for yi, r, region in zip(y, rows, order):
        ax_auc.errorbar(r["auc"], yi, xerr=r["sd"], fmt="o", color=colour[region], ms=4.5,
                        mec="black", mew=0.4, ecolor="black", elinewidth=0.7, capsize=2)
        ax_auc.plot(r["observed"], yi, marker="D", ms=4, mfc="white", mec="black", mew=0.7, ls="none")
    ax_auc.axvline(0.5, color="#999999", lw=0.6, ls=":")
    ax_auc.set_xlim(0.45, 1.0)
    ax_auc.set_xticks([0.5, 0.6, 0.7, 0.8, 0.9])
    ax_auc.set_yticks(y, labels)
    ax_auc.set_xlabel("AUC")
    ax_auc.grid(axis="x", color="#e5e5e5", lw=0.5)
    ax_auc.set_axisbelow(True)
    ax_auc.legend(handles=[
        plt.Line2D([], [], marker="o", color="black", mfc="#bbbbbb", ms=4.5, lw=0.7,
                   label=r"held-out blocks, mean $\pm$ standard deviation"),
        plt.Line2D([], [], marker="D", color="black", mfc="white", ms=4, ls="none",
                   label="against observed floods")],
        loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, fontsize=6.5, frameon=False)
    ax_auc.set_title(r"\textbf{b}\enspace Skill on unseen ground", loc="left", fontsize=8.5)

    for yi, r, region in zip(y, rows, order):
        ax_gain.barh(yi, r["gain"], color=colour[region], edgecolor="black", lw=0.4, height=0.6)
        ax_gain.text(r["gain"] + 0.008, yi, f"{r['ahead']}/{r['seeds']}", va="center", fontsize=6.5)
    ax_gain.axvline(0, color="black", lw=0.6)
    ax_gain.set_xlim(0, 0.27)
    ax_gain.set_xticks([0, 0.1, 0.2])
    ax_gain.set_xlabel(r"AUC gain")
    ax_gain.tick_params(axis="y", left=False, labelleft=False)
    ax_gain.grid(axis="x", color="#e5e5e5", lw=0.5)
    ax_gain.set_axisbelow(True)
    ax_gain.set_title(r"\textbf{c}\enspace Radar labels", loc="left", fontsize=8.5)
    for ax in (ax_auc, ax_gain):
        ax.spines[["top", "right"]].set_visible(False)

    # Centre panels b and c, with their tick labels, under the top row (map, inset and
    # key), which sets the cropped width, and centre the legend under the pair.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    to_fig = fig.transFigure.inverted()
    def span(artists):
        boxes = [a.get_tightbbox(renderer).transformed(to_fig) for a in artists]
        return min(b.x0 for b in boxes), max(b.x1 for b in boxes)
    top = span([ax_map, inset, key_legend])
    auc_legend = ax_auc.get_legend()
    auc_legend.set_visible(False)
    bottom = span([ax_auc, ax_gain])
    auc_legend.set_visible(True)
    dx = (top[0] + top[1]) / 2 - (bottom[0] + bottom[1]) / 2
    for ax in (ax_auc, ax_gain):
        box = ax.get_position()
        ax.set_position([box.x0 + dx, box.y0, box.width, box.height])
    pos = ax_auc.get_position()
    centre = (top[0] + top[1]) / 2
    auc_legend.set_bbox_to_anchor(((centre - pos.x0) / pos.width, -0.2), transform=ax_auc.transAxes)

    fig.savefig(FIGURE, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print(f"{FIGURE}")


def main() -> None:
    config = yaml.safe_load(PARTITION.read_text())
    partition = config["flood"]
    rows = [region_row(region, spec["name"]) for region, spec in partition.items()]
    n_districts = sum(len(spec["districts"]) for spec in partition.values())
    total = sum(r["assets"] for r in rows)
    # how far the graph network trailed the best model, as positive gaps
    gaps = [-r["graph"] for r in rows]

    lines = [
        "% Written by docs/softwarex/build_national.py from the pipeline outputs; do not edit.",
        f"\\newcommand{{\\NatRegions}}{{{len(rows)}}}",
        f"\\newcommand{{\\NatDistricts}}{{{n_districts}}}",
        f"\\newcommand{{\\NatAssets}}{{{total:,}}}",
        f"\\newcommand{{\\NatGraphGapMin}}{{{min(gaps):.3f}}}",
        f"\\newcommand{{\\NatGraphGapMax}}{{{max(gaps):.3f}}}",
        f"\\newcommand{{\\NatAUCMin}}{{{min(r['auc'] for r in rows):.3f}}}",
        f"\\newcommand{{\\NatAUCMax}}{{{max(r['auc'] for r in rows):.3f}}}",
    ]
    import re
    import subprocess

    collected = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"],
                               cwd=ROOT, capture_output=True, text=True).stdout
    tests = int(re.search(r"(\d+) tests? collected", collected).group(1))
    lines.append(f"\\newcommand{{\\NatTests}}{{{tests}}}")
    first, last = event_years(partition)
    lines += [f"\\newcommand{{\\NatEventWindows}}{{{event_windows(partition)}}}",
              f"\\newcommand{{\\NatEventFirst}}{{{first}}}",
              f"\\newcommand{{\\NatEventLast}}{{{last}}}"]
    # missing values, from count_missing.py (one file per region)
    miss = [(r, _json(region_paths(r["key"])["output"] / "missing_values.json")) for r in rows]
    if all(m for _, m in miss):
        empty = [(100 * m["population_empty"] / m["assets"], r["name"]) for r, m in miss]
        lines += [
            f"\\newcommand{{\\NatMissTerrain}}{{{sum(m['terrain_any'] + m['label'] for _, m in miss)}}}",
            f"\\newcommand{{\\NatMissFacilityRegions}}{{{sum(bool(m['absent_facility_types']) for _, m in miss)}}}",
            f"\\newcommand{{\\NatPopEmptyMin}}{{{min(empty)[0]:.0f}}}",
            f"\\newcommand{{\\NatPopEmptyMax}}{{{max(empty)[0]:.0f}}}",
        ]
    if all("f1" in r for r in rows):
        rf_lead = [r["rf_auc"] - r["auc"] for r in rows]
        lines += [
            f"\\newcommand{{\\NatFOneMin}}{{{min(r['f1'] for r in rows):.2f}}}",
            f"\\newcommand{{\\NatFOneMax}}{{{max(r['f1'] for r in rows):.2f}}}",
            f"\\newcommand{{\\NatTWIFOneMin}}{{{min(r['twi_f1'] for r in rows):.2f}}}",
            f"\\newcommand{{\\NatTWIFOneMax}}{{{max(r['twi_f1'] for r in rows):.2f}}}",
            f"\\newcommand{{\\NatTWIAUCMin}}{{{min(r['twi_auc'] for r in rows):.2f}}}",
            f"\\newcommand{{\\NatTWIAUCMax}}{{{max(r['twi_auc'] for r in rows):.2f}}}",
            f"\\newcommand{{\\NatShareMin}}{{{100 * min(r['share'] for r in rows):.0f}}}",
            f"\\newcommand{{\\NatShareMax}}{{{100 * max(r['share'] for r in rows):.0f}}}",
            f"\\newcommand{{\\NatRFLeadMin}}{{{min(rf_lead):.3f}}}",
            f"\\newcommand{{\\NatRFLeadMax}}{{{max(rf_lead):.3f}}}",
            f"\\newcommand{{\\NatRFAhead}}{{{sum(d > 0 for d in rf_lead)}}}",
            f"\\newcommand{{\\NatRFWithinSD}}{{{sum(abs(d) < r['sd'] for d, r in zip(rf_lead, rows))}}}",
        ]
        # Logistic regression: regions where it scores above the default.
        lr_ahead = [(r["lr_auc"] - r["auc"], r) for r in rows if r["lr_auc"] > r["auc"]]
        top_lr = max(lr_ahead, key=lambda t: t[0]) if lr_ahead else (0.0, {"name": "--"})
        lines += [
            f"\\newcommand{{\\NatLRAhead}}{{{len(lr_ahead)}}}",
            f"\\newcommand{{\\NatLRAheadWithinSD}}{{{sum(d < r['sd'] for d, r in lr_ahead)}}}",
            f"\\newcommand{{\\NatLRLeadMax}}{{{top_lr[0]:.3f}}}",
            f"\\newcommand{{\\NatLRTopRegion}}{{{top_lr[1]['name']}}}",
        ]
    if all("xy_gain" in r for r in rows):
        lines += [
            f"\\newcommand{{\\NatCovGainMin}}{{{min(r['cov_gain'] for r in rows):.3f}}}",
            f"\\newcommand{{\\NatCovGainMax}}{{{max(r['cov_gain'] for r in rows):.3f}}}",
            f"\\newcommand{{\\NatCovSignificant}}{{{sum(r['cov_p'] < 0.05 for r in rows)}}}",
            f"\\newcommand{{\\NatXYGainMin}}{{{min(r['xy_gain'] for r in rows):.3f}}}",
            f"\\newcommand{{\\NatXYGainMax}}{{{max(r['xy_gain'] for r in rows):.3f}}}",
            f"\\newcommand{{\\NatCovBeatsXY}}{{{sum(r['cov_gain'] > r['xy_gain'] for r in rows)}}}",
            # coordinates' gain as a share of the three layers' gain, over all regions
            f"\\newcommand{{\\NatXYSharePct}}{{{100 * sum(r['xy_gain'] for r in rows) / sum(r['cov_gain'] for r in rows):.0f}}}",
            f"\\newcommand{{\\NatNDVILargest}}{{{sum(max(('ndvi_dry', 'clay', 'rain_annual'), key=lambda k: r[k + '_gain']) == 'ndvi_dry' for r in rows)}}}",
            f"\\newcommand{{\\NatRainLargest}}{{{sum(max(('ndvi_dry', 'clay', 'rain_annual'), key=lambda k: r[k + '_gain']) == 'rain_annual' for r in rows)}}}",
            f"\\newcommand{{\\NatClayGainMax}}{{{max(r['clay_gain'] for r in rows):.3f}}}",
            f"\\newcommand{{\\NatClayNegative}}{{{sum(r['clay_gain'] < 0 for r in rows)}}}",
        ]
        use = [r["name"] for r in rows if r["cov_p"] < 0.05 and r["cov_gain"] > r["xy_gain"]]
        lines += [f"\\newcommand{{\\NatCovUseCount}}{{{len(use)}}}",
                  f"\\newcommand{{\\NatCovUseRegions}}{{{_join(use)}}}"]
        write_table(rows)
    if all("twi_auc" in r for r in rows):
        # per-region skill for the comparison with published studies
        for r in rows:
            k = r["key"].replace("_", "")
            lines += [f"\\newcommand{{\\NatAUC{k}}}{{{r['auc']:.3f}}}",
                      f"\\newcommand{{\\NatSD{k}}}{{{r['sd']:.3f}}}",
                      f"\\newcommand{{\\NatTWIAUC{k}}}{{{r['twi_auc']:.2f}}}"]
    if all("spread_splits" in r for r in rows):
        def pct(key, fn):
            return f"{100 * fn(r[key] for r in rows):.0f}"
        lines += [
            f"\\newcommand{{\\NatSpreadSplits}}{{{rows[0]['spread_splits']}}}",
            f"\\newcommand{{\\NatSpreadMinPred}}{{{rows[0]['spread_min']}}}",
            f"\\newcommand{{\\NatSpreadScoredMin}}{{{pct('spread_share_scored', min)}}}",
            f"\\newcommand{{\\NatSpreadConsistentMin}}{{{pct('spread_share_flag_consistent', min)}}}",
            f"\\newcommand{{\\NatSpreadConsistentMax}}{{{pct('spread_share_flag_consistent', max)}}}",
            f"\\newcommand{{\\NatSpreadAlwaysMin}}{{{pct('spread_share_always_given_ever', min)}}}",
            f"\\newcommand{{\\NatSpreadAlwaysMax}}{{{pct('spread_share_always_given_ever', max)}}}",
            f"\\newcommand{{\\NatSpreadTopSDMin}}{{{min(r['spread_sd_median_top_decile'] for r in rows):.2f}}}",
            f"\\newcommand{{\\NatSpreadTopSDMax}}{{{max(r['spread_sd_median_top_decile'] for r in rows):.2f}}}",
            f"\\newcommand{{\\NatSpreadMedianPred}}{{{min(r['spread_median_predictions'] for r in rows):.0f}--{max(r['spread_median_predictions'] for r in rows):.0f}}}",
        ]
        if all("spread_fixed_share_consistent" in r for r in rows):
            lines += [
                f"\\newcommand{{\\NatSpreadFixedConsistentMin}}{{{pct('spread_fixed_share_consistent', min)}}}",
                f"\\newcommand{{\\NatSpreadFixedConsistentMax}}{{{pct('spread_fixed_share_consistent', max)}}}",
                f"\\newcommand{{\\NatSpreadFixedAlwaysMin}}{{{pct('spread_fixed_share_always_given_ever', min)}}}",
                f"\\newcommand{{\\NatSpreadFixedAlwaysMax}}{{{pct('spread_fixed_share_always_given_ever', max)}}}",
            ]
        make_spread_figure(rows)
    if all("tune_gb_diff" in r for r in rows):
        lines += tuning_macros(rows)
    if all("sens" in r for r in rows):
        lines += sensitivity_macros(rows)
        make_sensitivity_figure(rows)
    OUT.write_text("\n".join(lines) + "\n")
    write_chain_counts(partition, total)
    make_figure(partition, config["landslide"]["cht"]["districts"], rows)
    print(f"{OUT}: {len(rows)} regions, {n_districts} districts, {total:,} assets")


if __name__ == "__main__":
    main()
