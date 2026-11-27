"""Generate plots with 95% confidence intervals and summary tables from simulation CSVs.

Team member 3 maintains the plots. Team member 2 supplies the benchmark results.
"""
import argparse
import sys
from io import BytesIO
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
from scipy import stats

RESULTS = Path(__file__).resolve().parents[1] / "results"
FILES = {
    "e1": "e1_throughput_curves.csv",
    "e2": "e2_capacity_delay.csv",
    "e3": "e3_loom_vs_bun_sensitivity.csv",
    "e4": "e4_closed_loop.csv",
    "e5": "e5_special_scenarios.csv",
    "verification": "verification_summary.csv",
}
RAW_SEEDS_FILE = "raw_seed_runs.csv"
SUMMARY_TITLE = "# DES results analysis"
# Recognize the exact title of pre-translation reports when updating their output files.
LEGACY_SUMMARY_TITLE = "# Ph\u00e2n t\u00edch k\u1ebft qu\u1ea3 DES"
PARAMS = (
    "arch", "gamma", "c", "K", "s", "D", "kappa", "dist_cpu", "dist_io",
    "closed_C", "backend_limit", "heavy_prob", "heavy_mult", "routing", "think_time", "t_err",
)
METRICS = (
    "X", "R", "Pblock", "p95", "p99", "U", "X_err", "Wq", "W_cpu",
    "L_cpu", "L_io", "L_sys", "XR", "XRLittle", "p99_cpu",
)
NON_NEGATIVE = ("Pblock", "X", "X_err", "R", "Wq", "W_cpu", "p95", "p99", "L_cpu", "L_io", "L_sys", "U")
LOAD = "Arrival rate γ (req/s)"
BLOCK = "Blocking probability P_block (%)"
DPI = 240

# Use the same color for each system across all plots.
COLORS = {
    "event_loop": "#2ca02c",
    "loom": "#1f77b4",
    "bun_1": "#ff7f0e",
    "bun_1.25": "#d62728",
    "bun_1.5": "#9467bd",
    "other": "#8c564b",
}


def require(df, *columns):
    if df.empty:
        raise ValueError("no data rows")
    missing = sorted(set(columns) - set(df))
    if missing:
        raise ValueError("missing columns: " + ", ".join(missing))


def require_ci(df, *metrics):
    require(df, *(f"{m}_{s}" for m in metrics for s in ("mean", "ci_low", "ci_high")))
    for metric in metrics:
        mean, low, high = (df[metric + s] for s in ("_mean", "_ci_low", "_ci_high"))
        valid = np.isfinite(mean) & np.isfinite(low) & np.isfinite(high) & mean.between(low, high)
        if not valid.all():
            raise ValueError(f"{metric} has {(~valid).sum()} rows with missing or invalid 95% confidence intervals (at least two seeds are required)")


def mean_ci(values):
    """Compute the mean, SD and 95% Student's t interval across m independent seeds with m−1 degrees of freedom (Design.pdf, §4.4)."""
    values = pd.Series(values, dtype=float).dropna()
    m = len(values)
    if m == 0:
        return np.nan, np.nan, np.nan, np.nan
    mean = float(values.mean())
    if m == 1:
        return mean, 0.0, np.nan, np.nan
    std = float(values.std(ddof=1))
    half = float(stats.t.ppf(0.975, m - 1) * std / np.sqrt(m))
    return mean, std, mean - half, mean + half


def deduplicate_shared_pivots(frame, *, extra_keys=(), filename="", notes=None):
    """Merge baseline rows shared by two parameter sweeps when all their measurements agree."""
    keys = [k for k in (*PARAMS, *extra_keys) if k in frame]
    if not keys or not frame.duplicated(keys).any():
        return frame
    check_cols = [
        c for c in frame.columns
        if any(c == m or c == f"{m}_mean" for m in NON_NEGATIVE) and pd.api.types.is_numeric_dtype(frame[c])
    ]
    for _, grp in frame.groupby(keys, dropna=False):
        if len(grp) <= 1:
            continue
        for col in check_cols:
            vals = grp[col].dropna().to_numpy(dtype=float)
            if len(vals) > 1 and not np.allclose(vals, vals[0], rtol=1e-9, atol=1e-11):
                # Keep conflicting rows so configuration validation can report them.
                return frame
    dedup = frame.drop_duplicates(subset=keys, keep="first").reset_index(drop=True)
    if notes is not None and filename:
        n_dup = len(frame) - len(dedup)
        notes.append(
            f"{filename} contains {n_dup} duplicate baseline rows shared by parameter sweeps. "
            f"Merging matching rows leaves {len(dedup)} distinct configurations from {len(frame)} CSV rows."
        )
    return dedup


def aggregate_seeds(frame):
    keys = [k for k in ("exp_id", "scenario", *PARAMS, "level", "K_per_core", "rho_ref") if k in frame]
    if not keys or frame.seed.isna().any() or frame.duplicated(keys + ["seed"]).any():
        raise ValueError("missing or duplicate configuration/seed pairs prevent calculation of the 95% confidence interval")
    rows = []
    for _, group in frame.groupby(keys, dropna=False, sort=True):
        row = group.iloc[0][keys].to_dict()
        row["n_seeds"] = len(group)
        for metric in METRICS:
            if metric in group:
                for suffix, value in zip(("mean", "std", "ci_low", "ci_high"), mean_ci(group[metric])):
                    row[f"{metric}_{suffix}"] = value
        for col in (c for c in group if c.startswith("ana_")):
            if group[col].nunique() > 1:
                raise ValueError(f"{col} varies across seeds for the same configuration")
            row[col] = group[col].max()
        rows.append(row)
    return pd.DataFrame(rows)


def _validate_table_columns(raw):
    text_columns = {
        "exp_id", "scenario", "arch", "dist_cpu", "dist_io", "routing",
        "system", "Model", "Load_Level", "Pass_5pct", "load", "exp",
    }
    for col in raw.columns.difference(text_columns):
        raw[col] = pd.to_numeric(raw[col], errors="raise")
    for col in ("c", "s", "kappa", "gamma"):
        if col in raw:
            values = raw[col].dropna()
            valid = values.ge(0) if col == "gamma" else values.gt(0)
            if not (valid & np.isfinite(values)).all():
                bound = "≥ 0" if col == "gamma" else "> 0"
                raise ValueError(f"{col} must be finite and {bound}")
    if "arch" in raw and not raw.arch.isin(["shared", "partitioned"]).all():
        raise ValueError("arch must be shared or partitioned")


def read_csv(path, key, *, notes=None):
    raw = pd.read_csv(path)
    require(raw)
    _validate_table_columns(raw)

    frame = raw.copy()
    seeded = "seed" in raw and any(m in raw for m in METRICS)
    if seeded:
        raw = deduplicate_shared_pivots(raw, extra_keys=("seed",))
        frame = raw.copy()
    else:
        frame = deduplicate_shared_pivots(frame, filename=path.name, notes=notes)
        if "n_seeds" in frame:
            intervals = [col for col in frame if col.endswith(("_ci_low", "_ci_high"))]
            frame.loc[~frame.n_seeds.ge(2), intervals] = np.nan
    if key == "e4":
        # In a closed loop, the sink waits z after success and t_err after rejection. The benchmark uses z = 0 and t_err = 10 ms.
        suffix = "" if seeded else "_mean"
        if {"X" + suffix, "R" + suffix} <= set(frame):
            if "XR" + suffix not in frame:
                frame["XR" + suffix] = frame["X" + suffix] * frame["R" + suffix]
            if "X_err" + suffix in frame and "XRLittle" + suffix not in frame:
                t_err = frame["t_err"] if "t_err" in frame else 0.010
                think = frame["think_time"] if "think_time" in frame else 0.0
                frame["XRLittle" + suffix] = (
                    frame["XR" + suffix] + frame["X_err" + suffix] * t_err + frame["X" + suffix] * think
                )
    if seeded:
        frame = aggregate_seeds(frame)
    return frame, raw


def attach_raw_seeds(input_dir, data, raw, notes):
    """Join per-seed data from raw_seed_runs.csv when available to compute the 95% CI for X·R and run paired tests."""
    seed_path = input_dir / RAW_SEEDS_FILE
    if not seed_path.is_file():
        return
    try:
        seeds_all = pd.read_csv(seed_path)
        require(seeds_all, "exp_id", "seed")
        _validate_table_columns(seeds_all)
    except (OSError, ValueError) as err:
        notes.append(f"{RAW_SEEDS_FILE} — {err}.")
        return

    for key in ("e1", "e2", "e3", "e4", "e5"):
        if data.get(key, pd.DataFrame()).empty:
            continue
        if "seed" in raw.get(key, pd.DataFrame()):
            continue
        sub = seeds_all[seeds_all["exp_id"].astype(str).str.lower() == key].copy()
        if sub.empty:
            continue
        sub = deduplicate_shared_pivots(sub, extra_keys=("seed",))
        raw[key] = sub

        if key == "e4" and {"X", "R"} <= set(sub):
            sub["XR"] = sub["X"] * sub["R"]
            if "X_err" in sub:
                t_err = sub["t_err"] if "t_err" in sub else 0.010
                think = sub["think_time"] if "think_time" in sub else 0.0
                sub["XRLittle"] = sub["XR"] + sub["X_err"] * t_err + sub["X"] * think
            raw[key] = sub
            join_keys = [k for k in PARAMS if k in data["e4"] and k in sub]
            if join_keys and not sub.duplicated([*join_keys, "seed"]).any():
                agg_rows = []
                for _, grp in sub.groupby(join_keys, dropna=False, sort=False):
                    rec = {k: grp.iloc[0][k] for k in join_keys}
                    for m in ("XR", "XRLittle"):
                        if m in grp:
                            for sfx, val in zip(("mean", "std", "ci_low", "ci_high"), mean_ci(grp[m])):
                                rec[f"{m}_{sfx}"] = val
                    agg_rows.append(rec)
                agg_df = pd.DataFrame(agg_rows)
                drop_old = [c for c in agg_df.columns if c not in join_keys and c in data["e4"].columns]
                merged = data["e4"].drop(columns=drop_old).merge(agg_df, on=join_keys, how="left")
                if len(merged) == len(data["e4"]):
                    data["e4"] = merged


def capacity(row):
    return row["c"] / (row["s"] * (row["kappa"] if row["arch"] == "partitioned" else 1.0))


def system_style(row, idx=0):
    """Return a consistent color and sort key for the event loop, Loom and Bun."""
    arch = getattr(row, "arch", row["arch"] if isinstance(row, dict) else "shared")
    c = float(getattr(row, "c", row["c"] if isinstance(row, dict) else 1))
    kappa = float(getattr(row, "kappa", row["kappa"] if isinstance(row, dict) else 1.0))
    if arch == "shared" and c == 1:
        return COLORS["event_loop"], (0, c, 1.0)
    if arch == "shared":
        return COLORS["loom"], (1, c, 1.0)
    if np.isclose(kappa, 1.0):
        return COLORS["bun_1"], (2, c, kappa)
    if np.isclose(kappa, 1.25):
        return COLORS["bun_1.25"], (3, c, kappa)
    if np.isclose(kappa, 1.5):
        return COLORS["bun_1.5"], (4, c, kappa)
    return f"C{idx % 10}", (5, c, kappa)


def groups(df, x, *, omit=()):
    """Group configurations with matching parameters except for x, then sort by system."""
    require(df, x, "arch")
    keys = [k for k in PARAMS if k in df and k != x and k not in omit]
    varying = {k for k in keys if df[k].nunique(dropna=False) > 1}
    items = []
    for _, part in df.groupby(keys, dropna=False, sort=True):
        part = part.sort_values(x)
        row = part.iloc[0]
        if row.arch == "partitioned":
            label = "Bun"
        else:
            label = "Shared queue" if x == "c" else ("Event loop" if row.get("c") == 1 else "Loom")
        symbols = {"gamma": "γ", "kappa": "κ", "dist_cpu": "CPU", "closed_C": "C", "heavy_prob": "p(long)"}
        for k in keys:
            if k == "arch" or (k == "kappa" and row.arch == "shared"):
                continue
            if k not in varying and not (row.arch == "partitioned" and k == "kappa"):
                continue
            value = row[k]
            if k == "K" and isinstance(value, (int, float, np.number)) and value >= 10**9:
                value = "∞"
            elif k in ("D", "s", "t_err", "think_time"):
                value = f"{1000 * value:g} ms"
            elif isinstance(value, (int, float, np.number)):
                value = f"{value:g}"
            label += f" · {symbols.get(k, k)}={value}"
        if part[x].duplicated().any():
            raise ValueError(f"{label} has multiple rows at the same {x} value. Distinguish the configurations before plotting.")
        _, order = system_style(row)
        num_key = tuple(
            (0, float(row[k])) if isinstance(row[k], (int, float, np.number)) and np.isfinite(row[k])
            else (1, str(row[k]))
            for k in keys
        )
        items.append(((*order, num_key, label), label, part))
    for _, label, part in sorted(items, key=lambda item: item[0]):
        yield label, part


def capacity_ticks(ax, levels, label):
    """The dataset uses K = 10⁹ to represent an infinite buffer."""
    ax.set_xticks(range(len(levels)), ["∞" if np.isinf(v) else f"{v:g}" for v in levels])
    ax.set_xlabel(label)


def axis(ax, xlabel, ylabel):
    ax.set(xlabel=xlabel, ylabel=ylabel)
    ax.grid(alpha=0.25, linestyle="-", linewidth=0.6)
    ax.set_axisbelow(True)


def legend(ax, **kw):
    handles, labels = ax.get_legend_handles_labels()
    if handles:
        by_label = {}
        for h, l in zip(handles, labels):
            by_label.setdefault(l, h)
        defaults = dict(fontsize=8, framealpha=0.92)
        defaults.update(kw)
        ax.legend(by_label.values(), by_label.keys(), **defaults)


def curve(ax, df, x, metric, label, *, color=None, ls="-", marker="o", mfc=None, xscale=1, yscale=1):
    require(df, x, metric + "_mean")
    df = df.sort_values(x)
    xs = df[x].to_numpy(float) * xscale
    ys = df[metric + "_mean"].to_numpy(float) * yscale
    if not (np.isfinite(xs) & np.isfinite(ys)).any():
        raise ValueError(f"no rows contain finite values for both {x} and {metric}_mean")
    line, = ax.plot(
        xs, ys, linestyle=ls, marker=marker, ms=4.2, lw=1.7,
        label=label, color=color, markerfacecolor=mfc if mfc is not None else color,
    )
    low, high = metric + "_ci_low", metric + "_ci_high"
    if low in df and high in df:
        lo = df[low].to_numpy(float) * yscale
        hi = df[high].to_numpy(float) * yscale
        valid = np.isfinite(lo) & np.isfinite(hi)
        if (valid & ((lo > ys) | (hi < ys))).any():
            raise ValueError(f"the 95% CI for {metric} does not contain the mean")
        ax.fill_between(xs, lo, hi, color=line.get_color(), alpha=0.16)
        ax.vlines(xs[valid], lo[valid], hi[valid], color=line.get_color(), lw=0.95)
    return line


def knee(df):
    """Return the load just before the first step with less than 2% throughput growth."""
    ordered = df.sort_values("gamma").dropna(subset=["gamma", "X_mean"])
    x = ordered.X_mean.to_numpy()
    steps = np.flatnonzero((x[:-1] > 0) & (x[1:] < x[:-1] * 1.02))
    if len(steps):
        i = steps[0]
        return ordered.iloc[i], ordered.iloc[i + 1]
    return None


def fig1_throughput(df):
    require(df, "arch", "c", "s", "kappa", "gamma")
    require_ci(df, "X")
    fig, ax = plt.subplots(figsize=(10.2, 6.4), layout="constrained")
    limits = {}
    has_knee = False
    for i, (label, part) in enumerate(groups(df, "gamma")):
        row = part.iloc[0]
        color, _ = system_style(row, i)
        curve(ax, part, "gamma", "X", label, color=color)
        formula = "c/(κ·s)" if row.arch == "partitioned" else ("1/s" if row.c == 1 else "c/s")
        limits.setdefault(capacity(row), set()).add(formula)
        pair = knee(part)
        if pair is not None:
            has_knee = True
            start, confirm = pair
            ax.scatter(
                start.gamma, start.X_mean, s=110, marker="D", facecolors="none",
                edgecolors=color, linewidths=1.5, zorder=5,
            )
            ax.scatter(
                confirm.gamma, confirm.X_mean, s=55, marker="x",
                color=color, linewidths=1.5, zorder=5,
            )

    x_min, x_max = df.gamma.min(), df.gamma.max()
    for cap, formulas in sorted(limits.items()):
        tag = " = ".join(sorted(formulas))
        ax.axhline(cap, ls="--", color="0.45", lw=1.0, zorder=1)
        ax.annotate(
            f"Capacity {tag} = {cap:g} req/s",
            xy=(0.99, cap), xycoords=ax.get_yaxis_transform(),
            xytext=(0, 5), textcoords="offset points",
            ha="right", va="bottom", fontsize=8, color="0.28",
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.82),
        )

    g = np.array([x_min, x_max])
    ax.plot(g, 0.95 * g, ":", color="0.35", lw=1.3, label="Threshold X = 0.95·γ")

    handles, labels = ax.get_legend_handles_labels()
    if has_knee:
        handles.extend([
            Line2D([], [], ls="none", marker="D", ms=7, mfc="none", mec="0.25", mew=1.4,
                   label="Knee (< 2% growth at next load)"),
            Line2D([], [], ls="none", marker="x", ms=6.5, color="0.25", mew=1.4,
                   label="Load confirming < 2% growth"),
        ])
        labels.extend(["Knee (< 2% growth at next load)", "Load confirming < 2% growth"])
    handles.append(Line2D([], [], ls="--", color="0.45", lw=1.0, label="Theoretical CPU capacity"))
    labels.append("Theoretical CPU capacity")

    axis(ax, LOAD, "Successful throughput X (req/s)")
    ax.set_title("Figure 1. Throughput X and saturation knees by arrival rate γ (95% CI)")
    ax.legend(handles, labels, fontsize=8, framealpha=0.92, loc="upper left")
    return fig


def fig2_latency(df):
    require_ci(df, "R", "p95", "p99")
    fig, axes = plt.subplots(3, 1, figsize=(9.4, 9.2), sharex=True, layout="constrained")
    series = list(groups(df, "gamma"))
    x_max = df.gamma.max()
    show_limits = "D" in df and df.D.between(0, 0.05).all()
    for ax, metric, name in zip(axes, ["R", "p95", "p99"], ["mean", "p95", "p99"]):
        for i, (label, part) in enumerate(series):
            color, _ = system_style(part.iloc[0], i)
            curve(ax, part, "gamma", metric, label, color=color, yscale=1000)
        if show_limits and metric in ("R", "p99"):
            level = 100 if metric == "R" else 300
            ax.axhline(level, color="0.35", ls="--", lw=1.1)
            ax.annotate(
                f"{level} ms threshold",
                xy=(x_max, level), xytext=(-6, 4), textcoords="offset points",
                ha="right", fontsize=8, color="0.28",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8),
            )
        axis(ax, LOAD if metric == "p99" else "", f"R {name} (ms)")
    handles, labels = axes[0].get_legend_handles_labels()
    if show_limits:
        handles.append(Line2D([], [], ls="--", color="0.35", lw=1.1))
        labels.append("Thresholds for D ≤ 50 ms (100 ms / 300 ms)")
    fig.suptitle("Figure 2. Mean, p95 and p99 response times by arrival rate γ (95% CI)")
    fig.legend(handles, labels, loc="outside lower center", ncol=3, fontsize=8.2, frameon=True, framealpha=0.95)
    return fig


def fig3_blocking(e1, e2, notes):
    panels = []
    for df, x, source, xlabel in [
        (e1, "gamma", "e1 dataset (design E1)", LOAD),
        (e2, "K", "e2 dataset (design E4)", "Total CPU capacity K (requests)"),
    ]:
        try:
            require(df, "gamma", x, "ana_Pblock")
            exp = df[df.ana_Pblock.notna()]
            require_ci(exp, "Pblock")
            series = sweeps(exp, x) or list(groups(exp, x))
            panels.append((x, xlabel, series))
            if x == "K" and exp.gamma.nunique() > 1:
                by_load = sweeps(exp, "gamma")
                if by_load:
                    panels.append(("gamma", LOAD, by_load))
        except ValueError as err:
            notes.append(f"Figure 3, {source} — {err}.")
    if not panels:
        raise ValueError("no sweep contains both simulated and analytical Pblock values")
    fig, axes = plt.subplots(
        len(panels), 1, figsize=(10, 4.0 * len(panels)), squeeze=False, layout="constrained"
    )
    for ax, (x, xlabel, series) in zip(axes.flat, panels):
        discrete = x == "K" and any((part.K >= 10**9).any() for _, part in series)
        levels = sorted({v if v < 10**9 else np.inf for _, part in series for v in part.K}) if discrete else []
        for i, (label, part) in enumerate(series):
            color, _ = system_style(part.iloc[0], i)
            fixed, fixed_label = ("K", "K") if x == "gamma" else ("gamma", "γ")
            if fixed in part and f"{fixed_label}=" not in label:
                fval = part[fixed].iloc[0]
                fstr = "∞" if fixed == "K" and fval >= 10**9 else f"{fval:g}"
                label += f" · {fixed_label}={fstr}"
            plot_x = x
            if discrete:
                part = part.assign(position=part.K.clip(upper=10**9).replace(10**9, np.inf).map(levels.index))
                plot_x = "position"
            part = part.sort_values(plot_x)
            curve(ax, part, plot_x, "Pblock", label, color=color, yscale=100)
            ax.plot(part[plot_x], 100 * part.ana_Pblock, "x--", ms=4.5, lw=1.1, color=color)
        ax.plot([], [], "x--", color="0.35", label="Analytical (matches simulation color)")
        ax.axhline(1, color="0.35", ls=":", lw=1.2, label="1% threshold")
        axis(ax, xlabel, BLOCK)
        if discrete:
            capacity_ticks(ax, levels, xlabel)
        legend(ax)
    fig.suptitle("Figure 3. Blocking probability by arrival rate γ and capacity K (95% CI and analytical values)")
    return fig


def fig4_utilization(e1, e3, notes):
    panels = []
    for source, df in [("Load sweep (E1)", e1), ("Parameter sweep (E3)", e3)]:
        try:
            require(df, "U_mean", "gamma")
            df = df.dropna(subset=["U_mean", "gamma"])
            items = list(groups(df, "gamma"))
            if not items:
                raise ValueError("no configurations")
            if not {"U_ci_low", "U_ci_high"} <= set(df):
                notes.append(f"Figure 4, {source} — U_ci_low or U_ci_high is missing. Cells report mean U only.")
            panels.append((source, items, sorted(df.gamma.dropna().unique())))
        except ValueError as err:
            notes.append(f"Figure 4, {source} — {err}.")
    if not panels:
        raise ValueError("missing U_mean by configuration and load")

    cmap = plt.get_cmap("viridis").copy()
    cmap.set_bad("#efefef")
    sizes = [max(2.6, 0.50 * len(items) + 1.4) for _, items, _ in panels]
    max_cols = max(len(loads) for _, _, loads in panels)
    width = max(10.0, 4.3 + 0.86 * max_cols)
    cell_fs = 6.7 if max_cols >= 11 else 7.2
    fig, axes = plt.subplots(
        len(panels), 1, figsize=(width, sum(sizes)), squeeze=False,
        height_ratios=sizes, layout="constrained",
    )
    for ax, (source, items, loads) in zip(axes.flat, panels):
        matrix = np.full((len(items), len(loads)), np.nan)
        for i, (_, part) in enumerate(items):
            for row in part.itertuples():
                j = loads.index(row.gamma)
                matrix[i, j] = 100.0 * row.U_mean
                if np.isfinite(row.U_mean):
                    text = f"{100 * row.U_mean:.1f}"
                    lo, hi = getattr(row, "U_ci_low", np.nan), getattr(row, "U_ci_high", np.nan)
                    if np.isfinite(lo) and np.isfinite(hi):
                        text += f"\n[{100 * lo:.1f}, {100 * hi:.1f}]"
                    ax.text(
                        j, i, text, ha="center", va="center", fontsize=cell_fs,
                        color="white" if row.U_mean < 0.48 else "black",
                    )
        for i in range(len(items)):
            for j in range(len(loads)):
                if np.isnan(matrix[i, j]):
                    ax.text(j, i, "—", ha="center", va="center", fontsize=8, color="0.55")
        img = ax.imshow(matrix, aspect="auto", vmin=0, vmax=100, cmap=cmap, interpolation="nearest")
        ax.set(
            xticks=range(len(loads)), xticklabels=[f"{g:g}" for g in loads], xlabel=LOAD,
            yticks=range(len(items)), yticklabels=[label for label, _ in items], title=source,
        )
    fig.colorbar(img, ax=list(axes.flat), label="CPU utilization U (%)", shrink=0.82)
    fig.suptitle("Figure 4. CPU utilization by system and load. Cells show U (%) and its 95% CI.")
    return fig


def fig6_capacity(df):
    require(df, "gamma", "arch", "c", "K", "s", "kappa")
    require_ci(df, "Pblock")
    work = df.copy()
    work["q"] = (work.K / work.c).mask(work.K >= 10**9, np.inf)
    work["rho_ref"] = (work.gamma / work.apply(capacity, axis=1)).round(10)

    # E4 in Table 9 holds ρ_ref constant as c changes, so the absolute load depends on CPU capacity.
    grid = work[np.isclose(work.rho_ref, 0.95) & np.isclose(work.s, 0.001)
                & work.c.isin([1, 4, 8]) & work.q.isin([10, 100, np.inf])]
    if "D" in grid:
        grid = grid[np.isclose(grid.D, 0.050)]
    if "dist_cpu" in grid:
        grid = grid[grid.dist_cpu.eq("exp")]
    fixed = [k for k in PARAMS if k in grid and k not in ("gamma", "c", "K")]
    grid_panels = []
    for _, section in grid.groupby(fixed, dropna=False):
        if (section.groupby("c").q.nunique() >= 2).sum() >= 2:
            grid_panels.append(section)
    if grid_panels:
        fig, axes = plt.subplots(
            len(grid_panels), 1, figsize=(9.2, 3.8 * len(grid_panels)), squeeze=False, layout="constrained"
        )
        for ax, frame in zip(axes.flat, grid_panels):
            levels = sorted(frame.q.unique())
            for i, (label, part) in enumerate(sweeps(frame, "q", omit=("K", "gamma"))):
                row = part.iloc[0]
                color, _ = system_style(row, i)
                is_det = str(getattr(row, "dist_cpu", "exp")) == "det"
                if "c=" not in label:
                    label += f" · c={row.c:g}"
                curve(
                    ax, part.assign(position=part.q.map(levels.index)), "position", "Pblock",
                    label, color=color, ls="--" if is_det else "-", marker="s" if is_det else "o",
                    mfc="white" if is_det else color, yscale=100,
                )
            ax.axhline(1, color="0.35", ls=":", lw=1.2, label="1% threshold")
            row = frame.iloc[0]
            kind = f"Partitioned queues (κ={row.kappa:g})" if row.arch == "partitioned" else "Shared queue"
            cells = len(frame[["c", "q"]].drop_duplicates())
            ax.set_title(f"{kind} · ρ_ref = 0.95 · {cells}/9 combinations of c and K/c")
            axis(ax, "Capacity per core K/c (requests/core)", BLOCK)
            capacity_ticks(ax, levels, ax.get_xlabel())
            legend(ax)
        fig.suptitle("Figure 6. Blocking probability by core count c and capacity per core K/c (95% CI)")
        return fig

    k_sweeps = sweeps(work, "K", omit=("q", "rho_ref"))
    c_sweeps = sweeps(work, "c", omit=("q", "rho_ref"))
    if not k_sweeps and not c_sweeps:
        raise ValueError("Figure 6 requires at least two values of K or two values of c")

    ncols = int(bool(k_sweeps)) + int(bool(c_sweeps))
    fig, axes = plt.subplots(1, ncols, figsize=(5.8 * ncols, 4.9), squeeze=False, layout="constrained")
    col_idx = 0

    if k_sweeps:
        ax_k = axes[0, col_idx]
        col_idx += 1
        q_levels = sorted({v for _, p in k_sweeps for v in (p.K / p.c).mask(p.K >= 10**9, np.inf)})
        for i, (label, part) in enumerate(k_sweeps):
            row = part.iloc[0]
            color, _ = system_style(row, i)
            is_det = str(getattr(row, "dist_cpu", "exp")) == "det"
            q_vals = (part.K / part.c).mask(part.K >= 10**9, np.inf)
            curve(
                ax_k, part.assign(position=q_vals.map(q_levels.index)), "position", "Pblock",
                label, color=color, ls="--" if is_det else "-", marker="s" if is_det else "o",
                mfc="white" if is_det else color, yscale=100,
            )
        ax_k.axhline(1, color="0.35", ls=":", lw=1.2, label="1% threshold")
        conditions = {(p.c.iloc[0], p.gamma.iloc[0]) for _, p in k_sweeps}
        k_title = "K/c sweep (fixed c and λ per curve)"
        if len(conditions) == 1:
            c0, g0 = conditions.pop()
            k_title = f"K/c sweep (c = {c0:g}, λ = {g0:g} req/s)"
        ax_k.set_title(k_title)
        axis(ax_k, "Capacity per core K/c (requests/core)", BLOCK)
        capacity_ticks(ax_k, q_levels, ax_k.get_xlabel())
        legend(ax_k)

    if c_sweeps:
        ax_c = axes[0, col_idx]
        c_levels = sorted({int(v) if float(v).is_integer() else float(v) for _, p in c_sweeps for v in p.c})
        has_ana = False
        for i, (label, part) in enumerate(c_sweeps):
            row = part.iloc[0]
            color = COLORS["loom"] if row.arch == "shared" else system_style(row, i)[0]
            pos_part = part.assign(position=part.c.map(c_levels.index))
            curve(ax_c, pos_part, "position", "Pblock", label, color=color, yscale=100)
            if "ana_Pblock" in pos_part and pos_part["ana_Pblock"].notna().all():
                has_ana = True
                ax_c.plot(pos_part["position"], 100 * pos_part["ana_Pblock"], "x--", ms=4.5, lw=1.1, color=color)
        if has_ana:
            ax_c.plot([], [], "x--", color="0.35", label="Analytical (matching color)")
        ax_c.axhline(1, color="0.35", ls=":", lw=1.2, label="1% threshold")
        conditions = {(p.K.iloc[0], p.gamma.iloc[0]) for _, p in c_sweeps}
        c_title = "Core count sweep (fixed K and λ per curve)"
        if len(conditions) == 1:
            k0, g0 = conditions.pop()
            k_str = "∞" if k0 >= 10**9 else f"{k0:g}"
            c_title = f"Core count sweep (K = {k_str}, λ = {g0:g} req/s)"
        ax_c.set_title(c_title)
        ax_c.set_xticks(range(len(c_levels)), [f"{v:g}" for v in c_levels])
        axis(ax_c, "Number of cores / workers c", BLOCK)
        legend(ax_c)

    fig.suptitle("Figure 6. Blocking probability by capacity per core K/c and core count c (95% CI)")
    return fig


def fig8_verification(df, path):
    base_cols = [
        "Model", "n_seeds", "Sim_X", "Ana_X", "Err_X_pct",
        "Sim_Pblock", "Ana_Pblock", "Sim_L", "Ana_L", "Err_L_pct", "Pass_5pct",
    ]
    require(df, *base_cols)
    order = {"M/M/1": 0, "M/M/1/K": 1, "M/M/c": 2, "M/M/c/K": 3, "M/M/c/c": 4, "M/M/inf": 5}
    lvl_order = {"low": 0, "mid": 1, "high": 2}
    lvl_label = {"low": "Low", "mid": "Medium", "high": "High"}

    rich = {
        "Load_Level", "gamma", "c", "K", "Sim_W", "Ana_W", "Err_W_pct",
        "X_ci_low", "X_ci_high", "W_ci_low", "W_ci_high",
        "L_ci_low", "L_ci_high", "Pblock_ci_low", "Pblock_ci_high",
    } <= set(df)

    work = df.assign(
        _mord=df["Model"].map(lambda m: order.get(m, 99)),
        _lord=df["Load_Level"].map(lambda l: lvl_order.get(str(l).lower(), 99)) if "Load_Level" in df else 0,
    ).sort_values(["_mord", "_lord", "Model"])

    if not rich:
        lines = [
            "# Figure 8. Simulated and analytical results by node",
            "",
            "X is measured in req/s and L in requests (`L_IO` for `M/M/inf`, `L_CPU` for the other nodes). "
            "Probabilities and relative errors are percentages.",
            "",
            "| Node | Seeds (m) | Simulated X | Analytical X | δX (%) | Simulated P_block (%) | Analytical P_block (%) | δP_block (%) | Simulated L | Analytical L | δL (%) | Pass < 5% |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |",
        ]
        n_pass = 0
        for r in work.itertuples():
            err = f"{100 * abs(r.Sim_Pblock - r.Ana_Pblock) / r.Ana_Pblock:.3g}" if r.Ana_Pblock > 0 else "—"
            flag = str(r.Pass_5pct).lower()
            passed = {"true": "Pass", "false": "Fail"}.get(flag, "—")
            if flag == "true":
                n_pass += 1
            lines.append(
                f"| {r.Model} | {r.n_seeds:g} | {r.Sim_X:g} | {r.Ana_X:g} | {r.Err_X_pct:g} "
                f"| {100 * r.Sim_Pblock:g} | {100 * r.Ana_Pblock:g} | {err} | {r.Sim_L:g} "
                f"| {r.Ana_L:g} | {r.Err_L_pct:g} | {passed} |"
            )
        max_ex, max_el = work["Err_X_pct"].max(), work["Err_L_pct"].max()
        lines.extend([
            "",
            f"{n_pass}/{len(work)} configurations meet the `Pass_5pct` criteria (maximum δX = {max_ex:.3g}%, maximum δL = {max_el:.3g}%).",
        ])
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return

    lines = [
        "# Figure 8. Single-station simulation results and analytical predictions (Design.pdf, §9.4)",
        "",
        "Each row represents one model at one load level across `m` seeds. "
        "`X` is measured in req/s and `W` in ms (`R` for `M/M/inf`, `W_CPU` for CPU stations). "
        "`L` is measured in requests (`L_IO` for `M/M/inf`, `L_CPU` for CPU stations), and `P_block` is a percentage. "
        "The `Pass_5pct` flag requires `δX < 5%`, `δW < 5%`, `δL < 5%` and a blocking error within tolerance (`|ΔP_block| < 1` percentage point or `δP_block < 5%`).",
        "",
        r"| Model | Load (γ req/s) | (c, K) | m | Simulated X [95% CI] / Theory (δX%) | Simulated W [95% CI] / Theory, ms (δW%) | Simulated L [95% CI] / Theory (δL%) | Simulated P_block [95% CI] / Theory, % (\|ΔP_b\| in percentage points) | Result |",
        "| --- | --- | :---: | ---: | --- | --- | --- | --- | :---: |",
    ]
    n_pass = 0
    in_ci = {"X": 0, "W": 0, "L": 0, "Pblock": 0}
    for r in work.itertuples():
        flag = str(r.Pass_5pct).lower() == "true"
        if flag:
            n_pass += 1
        if r.X_ci_low - 1e-9 <= r.Ana_X <= r.X_ci_high + 1e-9:
            in_ci["X"] += 1
        if r.W_ci_low - 1e-9 <= r.Ana_W <= r.W_ci_high + 1e-9:
            in_ci["W"] += 1
        if r.L_ci_low - 1e-9 <= r.Ana_L <= r.L_ci_high + 1e-9:
            in_ci["L"] += 1
        if r.Pblock_ci_low - 1e-9 <= r.Ana_Pblock <= r.Pblock_ci_high + 1e-9:
            in_ci["Pblock"] += 1

        k_str = "∞" if r.K >= 10**9 else f"{r.K:g}"
        c_str = "∞" if r.Model == "M/M/inf" else f"{r.c:g}"
        lvl_txt = lvl_label.get(str(r.Load_Level).lower(), str(r.Load_Level))
        abs_pb_pct = 100 * abs(r.Sim_Pblock - r.Ana_Pblock)

        x_cell = f"{r.Sim_X:.2f} [{r.X_ci_low:.2f}, {r.X_ci_high:.2f}] / {r.Ana_X:.2f} ({r.Err_X_pct:.3g}%)"
        w_cell = (
            f"{1000 * r.Sim_W:.3f} [{1000 * r.W_ci_low:.3f}, {1000 * r.W_ci_high:.3f}] "
            f"/ {1000 * r.Ana_W:.3f} ({r.Err_W_pct:.3g}%)"
        )
        l_cell = f"{r.Sim_L:.3f} [{r.L_ci_low:.3f}, {r.L_ci_high:.3f}] / {r.Ana_L:.3f} ({r.Err_L_pct:.3g}%)"
        pb_cell = (
            f"{100 * r.Sim_Pblock:.3f} [{100 * r.Pblock_ci_low:.3f}, {100 * r.Pblock_ci_high:.3f}] "
            f"/ {100 * r.Ana_Pblock:.3f} ({abs_pb_pct:.3g})"
        )
        lines.append(
            f"| {r.Model} | {lvl_txt} ({r.gamma:g}) | ({c_str}, {k_str}) | {r.n_seeds:g} "
            f"| {x_cell} | {w_cell} | {l_cell} | {pb_cell} | {'Pass' if flag else 'Fail'} |"
        )

    max_abs_pb = 100 * (work["Sim_Pblock"] - work["Ana_Pblock"]).abs().max()
    lines.extend([
        "",
        f"**Results for {len(work)} configurations across {work['Model'].nunique()} models.**",
        f"- {n_pass}/{len(work)} configurations meet the `Pass_5pct` criteria. "
        f"Maximum relative errors are {work['Err_X_pct'].max():.3g}% for X, {work['Err_W_pct'].max():.3g}% for W and "
        f"{work['Err_L_pct'].max():.3g}% for L. The largest absolute P_block error is {max_abs_pb:.3g} percentage points.",
        f"- Counts of 95% CIs containing the analytical value from the CSV are X {in_ci['X']}/{len(work)}, "
        f"L {in_ci['L']}/{len(work)}, P_block {in_ci['Pblock']}/{len(work)}, W {in_ci['W']}/{len(work)}.",
    ])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def sweeps(df, factor, *, omit=()):
    """Connect configurations only when all parameters except the factor under study match."""
    if df.empty:
        return []
    return [
        (name, part.sort_values(factor))
        for name, part in groups(df, factor, omit=omit)
        if part[factor].nunique() >= 2
    ]


def _e3_design_rows(frame):
    """Identify points in the E3 design matrix in Design.pdf, Table 9 (s and D in seconds)."""
    within = (
        np.isclose(frame.gamma, 160) & np.isclose(frame.K / frame.c, 100)
        & (frame.c.eq(8) | (frame.c.eq(1) & frame.arch.eq("shared")))
        & frame.s.isin([0.0002, 0.001, 0.005]) & frame.D.isin([0.010, 0.050, 0.200])
    )
    for col, expected in {"dist_cpu": "exp", "dist_io": "exp", "closed_C": 0, "heavy_prob": 0}.items():
        if col in frame:
            within &= frame[col].eq(expected)
    if "routing" in frame:
        within &= frame.arch.eq("shared") | frame.routing.eq("random")
    if "backend_limit" in frame:
        within &= frame.backend_limit.isna() | frame.backend_limit.le(0)
    return frame[within]


def _service_sweeps(frame, factor):
    """Prefer the E3 slice covering the most architectures and measured design levels."""
    other, baseline = ("D", 0.050) if factor == "s" else ("s", 0.001)
    candidates = []
    for level, block in _e3_design_rows(frame).groupby(other):
        parts = sweeps(block, factor)
        if parts:
            systems = {(p.arch.iloc[0], p.c.iloc[0]) for _, p in parts}
            complete = {(p.arch.iloc[0], p.c.iloc[0]) for _, p in parts if p[factor].nunique() == 3}
            rank = (len(systems), len(complete), np.isclose(level, baseline))
            title = f"E3 slice, λ = 160 req/s, {other} = {1000*level:g} ms ({len(systems)}/3 systems)"
            candidates.append((rank, parts, title))
    if candidates:
        _, series, title = max(candidates, key=lambda item: item[0])
        return series, title

    series = sweeps(frame, factor)
    if not series:
        raise ValueError(f"at least two {factor} values at the same λ and {other} are required")
    loads = sorted({p.gamma.iloc[0] for _, p in series})
    load = f"λ = {loads[0]:g} req/s" if len(loads) == 1 else "λ fixed per curve"
    return series, f"available sweep, {load}"


def fig5_delay(df):
    require(df, "arch", "c", "K", "gamma", "kappa", "s", "D")
    require_ci(df, "R")
    series, load_desc = _service_sweeps(df, "D")
    fig, (latency, offset) = plt.subplots(1, 2, figsize=(11.2, 4.8), layout="constrained")
    has_wcpu = False
    for i, (name, part) in enumerate(series):
        color, _ = system_style(part.iloc[0], i)
        curve(latency, part, "D", "R", name, xscale=1000, yscale=1000, color=color)
        shift = part.copy()
        # D is constant within each configuration, so CI(R − D) = CI(R) − D.
        for suffix in ("mean", "ci_low", "ci_high"):
            shift[f"R_{suffix}"] -= shift["D"]
        curve(offset, shift, "D", "R", name, xscale=1000, yscale=1000, color=color)
        if "W_cpu_mean" in part and part["W_cpu_mean"].notna().any():
            has_wcpu = True
            offset.plot(part["D"] * 1000, part["W_cpu_mean"] * 1000, ":", lw=1.4, color=color)
    d = pd.concat([part["D"] for _, part in series]) * 1000
    latency.plot([d.min(), d.max()], [d.min(), d.max()], "--", color="0.4", label="R = D")
    if has_wcpu:
        offset.plot([], [], ":", lw=1.4, color="0.35", label="Measured CPU residence time W_CPU (matching color)")
    for ax, ylabel in [(latency, "Response time R (ms)"), (offset, "Difference R − D (ms)")]:
        axis(ax, "I/O delay D (ms)", ylabel)
        legend(ax)
    fig.suptitle(f"Figure 5. Response time by I/O delay D and comparison of R − D with CPU residence time\n{load_desc}")
    return fig


def fig_loom_vs_bun(df):
    """Compare shared queues (Spring Loom) and partitioned queues (Bun) on common axes for X, P_block and R."""
    require(df, "arch", "c", "K", "gamma", "s", "D", "kappa")
    require_ci(df, "X", "Pblock", "R")
    matched = []
    for (gamma, c, s, D), sub in df.groupby(["gamma", "c", "s", "D"], sort=True):
        if c <= 1:
            continue
        k_series = sweeps(sub, "K")
        archs = {p["arch"].iloc[0] for _, p in k_series}
        if {"shared", "partitioned"} <= archs:
            sub_k = pd.concat([p for _, p in k_series], ignore_index=True)
            matched.append(((gamma, c, s, D), sub_k))
    if not matched:
        raise ValueError("Loom (shared) and Bun (partitioned) must have matching γ, c, s and D for at least two K values")
    (gamma, c, s, D), sub = matched[0]
    discrete = (sub["K"] >= 10**9).any()
    levels = sorted({v if v < 10**9 else np.inf for v in sub["K"]}) if discrete else []

    fig, axes = plt.subplots(1, 3, figsize=(13.6, 4.7), layout="constrained")
    specs = [
        ("X", "Successful throughput X (req/s)", 1.0),
        ("Pblock", BLOCK, 100.0),
        ("R", "Mean response time R (ms)", 1000.0),
    ]
    series = list(groups(sub, "K"))
    for ax, (metric, ylabel, scale) in zip(axes, specs):
        for i, (label, part) in enumerate(series):
            row = part.iloc[0]
            color, _ = system_style(row, i)
            is_det = str(getattr(row, "dist_cpu", "exp")) == "det"
            plot_x = "K"
            if discrete:
                part = part.assign(position=part.K.clip(upper=10**9).replace(10**9, np.inf).map(levels.index))
                plot_x = "position"
            curve(
                ax, part, plot_x, metric, label, color=color,
                ls="--" if is_det else "-", marker="s" if is_det else "o",
                mfc="white" if is_det else color, yscale=scale,
            )
        if metric == "X":
            ax.axhline(gamma, color="0.4", ls=":", lw=1.1, label=f"Arrival rate γ = {gamma:g}")
        elif metric == "Pblock":
            ax.axhline(1, color="0.35", ls=":", lw=1.2, label="1% threshold")
        elif metric == "R" and 0 <= D <= 0.05:
            ax.axhline(100, color="0.35", ls=":", lw=1.2, label="100 ms threshold")
        axis(ax, "Total CPU capacity K (requests)", ylabel)
        if discrete:
            capacity_ticks(ax, levels, ax.get_xlabel())
    handles, labels = axes[0].get_legend_handles_labels()
    # Keep system series in the shared legend and label the reference lines directly.
    sys_h = [h for h, l in zip(handles, labels) if not l.startswith("Arrival rate")]
    sys_l = [l for l in labels if not l.startswith("Arrival rate")]
    for ax, y_line, tag, dy, va in [
        (axes[0], gamma, f"Arrival rate γ = {gamma:g} req/s", -6, "top"),
        (axes[1], 1.0, "1% threshold", 5, "bottom"),
        (axes[2], 100.0, "100 ms threshold", -6, "top"),
    ]:
        if ax is axes[2] and not 0 <= D <= 0.05:
            continue
        ax.annotate(
            tag, xy=(0.985, y_line), xycoords=ax.get_yaxis_transform(),
            xytext=(0, dy), textcoords="offset points", ha="right", va=va,
            fontsize=7.8, color="0.28",
            bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.84),
        )
    fig.suptitle(
        f"Spring Loom and Bun by capacity K (c={c:g}, γ={gamma:g} req/s, s={1000*s:g} ms, D={1000*D:g} ms, 95% CI)"
    )
    fig.legend(sys_h, sys_l, loc="outside lower center", ncol=min(4, len(sys_l)), fontsize=8.2, framealpha=0.95)
    return fig


def fig_kappa(df):
    require(df, "arch", "s", "c", "K", "gamma", "D", "kappa")
    require_ci(df, "X")
    series = sweeps(df[df["arch"] == "partitioned"], "kappa")
    if not series:
        raise ValueError("at least two Bun κ values are required at the same load γ and under otherwise identical conditions")
    has_pb = {"Pblock_mean", "Pblock_ci_low", "Pblock_ci_high"} <= set(df)
    ncols = 2 if has_pb else 1
    fig, axes = plt.subplots(1, ncols, figsize=(5.9 * ncols, 4.8), squeeze=False, layout="constrained")
    ax_x = axes[0, 0]

    # Look for a Spring Loom baseline (shared queue, κ=1) with matching (γ, c, K, s, D) in e3.
    ref_row = series[0][1].iloc[0]
    loom_ref = df[
        (df["arch"] == "shared")
        & np.isclose(df["gamma"], ref_row["gamma"])
        & (df["c"] == ref_row["c"])
        & (df["K"] == ref_row["K"])
        & np.isclose(df["s"], ref_row["s"])
        & np.isclose(df["D"], ref_row["D"])
    ]

    for i, (name, part) in enumerate(series):
        color = COLORS["bun_1"] if i == 0 else f"C{i % 10}"
        curve(ax_x, part, "kappa", "X", name, color=color)
        ax_x.plot(
            part["kappa"], part.apply(capacity, axis=1), "--", color=color,
            label="Capacity N/(κ·s)" if i == 0 else "_nolegend_",
        )
        if i == 0:
            ax_x.axhline(part["gamma"].iloc[0], ls=":", color="0.45", lw=1.1,
                         label=f"Arrival rate γ = {part['gamma'].iloc[0]:g} req/s")
    if not loom_ref.empty:
        lr = loom_ref.iloc[0]
        ax_x.axhline(lr["X_mean"], ls="-.", color=COLORS["loom"], lw=1.4,
                     label=f"Loom shared queue (κ=1), {lr['X_mean']:.0f} req/s")
    axis(ax_x, "CPU overhead factor κ (dimensionless)", "Successful throughput X (req/s)")
    legend(ax_x)

    if has_pb:
        ax_p = axes[0, 1]
        for i, (name, part) in enumerate(series):
            color = COLORS["bun_1"] if i == 0 else f"C{i % 10}"
            curve(ax_p, part, "kappa", "Pblock", name, color=color, yscale=100)
        if not loom_ref.empty and "Pblock_mean" in loom_ref:
            lr = loom_ref.iloc[0]
            ax_p.axhline(100 * lr["Pblock_mean"], ls="-.", color=COLORS["loom"], lw=1.4,
                         label=f"Loom shared queue (κ=1), {100 * lr['Pblock_mean']:.2f}%")
        ax_p.axhline(1, ls=":", color="0.35", lw=1.2, label="1% threshold")
        axis(ax_p, "CPU overhead factor κ (dimensionless)", BLOCK)
        legend(ax_p)

    fig.suptitle("Bun sensitivity to synchronization overhead κ with Loom as the baseline (95% CI)")
    return fig


def fig_service(df):
    require(df, "gamma", "s", "D", "arch", "K", "c", "kappa")
    require_ci(df, "X", "Wq")
    series, load_desc = _service_sweeps(df, "s")

    has_pb = {"Pblock_mean", "Pblock_ci_low", "Pblock_ci_high"} <= set(df)
    specs = [
        ("X", "Successful throughput X (req/s)", 1.0),
        ("Wq", "CPU queue waiting time W_q (ms)", 1000.0),
    ]
    if has_pb:
        specs.append(("Pblock", BLOCK, 100.0))
    fig, axes = plt.subplots(1, len(specs), figsize=(4.5 * len(specs), 4.7), layout="constrained")
    for ax, (metric, unit, scale) in zip(np.atleast_1d(axes), specs):
        for i, (name, part) in enumerate(series):
            color, _ = system_style(part.iloc[0], i)
            curve(ax, part, "s", metric, name, xscale=1000, yscale=scale, color=color)
            if metric == "X":
                s_grid = np.linspace(part["s"].min(), part["s"].max(), 80)
                r0 = part.iloc[0]
                eff_k = r0["kappa"] if r0["arch"] == "partitioned" else 1.0
                ax.plot(1000 * s_grid, r0["c"] / (eff_k * s_grid), "--", lw=1.0, alpha=0.65, color=color,
                        label="Capacity c/(κ·s)" if i == 0 else "_nolegend_")
        if metric == "Pblock":
            ax.axhline(1, ls=":", color="0.35", lw=1.2, label="1% threshold")
        axis(ax, "CPU service time s (ms)", unit)
        legend(ax)
    fig.suptitle(f"Sensitivity to CPU service time s (95% CI)\n{load_desc}")
    return fig


def fig_cores(df):
    require(df, "gamma", "s", "D", "arch", "K", "c", "kappa", "dist_cpu")
    require_ci(df, "X", "U")
    work = df.copy()
    work["_rho"] = (work["gamma"] / work.apply(capacity, axis=1)).round(8)
    work["_q"] = (work["K"] / work["c"]).mask(work["K"] >= 10**9, np.inf)

    # Design E4 in Design.pdf holds ρ_ref constant. The e2 dataset also includes a sweep of c at fixed λ and K.
    series, mode_desc = [], ""
    sub = work[np.isclose(work["_rho"], 0.95) & np.isclose(work.D, 0.050)
               & np.isclose(work.s, 0.001) & work.dist_cpu.eq("exp")
               & work._q.isin([10, 100, np.inf]) & work.c.isin([1, 4, 8])]
    for q, block in sub.groupby("_q", sort=True):
        for name, part in sweeps(block, "c", omit=("gamma", "K", "_rho", "_q")):
            q_str = "∞" if np.isinf(q) else f"{q:g}"
            series.append((f"{name}, K/c={q_str}", part))
    if series:
        mode_desc = "ρ_ref = 0.95 (λ varies with c)"

    if not series:
        cand = sweeps(df, "c")
        if cand:
            series = cand
            conditions = {(p.K.iloc[0], p.gamma.iloc[0]) for _, p in series}
            mode_desc = "fixed λ and K per curve"
            if len(conditions) == 1:
                k0, g0 = conditions.pop()
                k_str = "∞" if k0 >= 10**9 else f"{k0:g}"
                mode_desc = f"λ = {g0:g} req/s, K = {k_str} (available sweep)"

    if not series:
        raise ValueError("core count sensitivity requires at least two c values under matching conditions")

    has_r = {"R_mean", "R_ci_low", "R_ci_high"} <= set(df)
    specs = [("X", "Successful throughput X (req/s)", 1.0)]
    if has_r:
        specs.append(("R", "Response time R (ms)", 1000.0))
    specs.append(("U", "CPU utilization U (%)", 100.0))

    fig, axes = plt.subplots(1, len(specs), figsize=(4.5 * len(specs), 4.7), layout="constrained")
    for ax, (metric, unit, scale) in zip(np.atleast_1d(axes), specs):
        for i, (name, part) in enumerate(series):
            r0 = part.iloc[0]
            color = COLORS["loom"] if r0.arch == "shared" else system_style(r0, i)[0]
            curve(ax, part, "c", metric, name, yscale=scale, color=color)
        if metric == "X" and pd.concat([p.gamma for _, p in series]).nunique() == 1:
            g0 = series[0][1]["gamma"].iloc[0]
            ax.axhline(g0, ls=":", color="0.4", lw=1.1, label=f"Arrival rate γ = {g0:g} req/s")
        elif metric == "R" and all(part.D.between(0, 0.05).all() for _, part in series):
            ax.axhline(100, ls="--", color="0.35", lw=1.1, label="100 ms threshold")
        axis(ax, "Number of cores / workers c", unit)
        legend(ax)
    fig.suptitle(f"Sensitivity to core count c at {mode_desc} (95% CI)")
    return fig


def fig7_closed(df):
    require(df, "closed_C", "arch", "K", "c", "X_mean", "R_mean")
    closed = df[df["closed_C"] > 0]
    require_ci(closed, "Pblock")
    has_err = "XRLittle_mean" in closed and closed["XRLittle_mean"].notna().any()
    little = "X·(R + z)" if "think_time" in closed and closed.think_time.ne(0).any() else "X·R"
    panels = [("XR", "Successful cycles (in the server)", "X·R (connections)")]
    if has_err:
        panels.append(("XRLittle", "Including failed cycles (whole closed system)", little + " + X_err·t_err (connections)"))
    panels.append(("Pblock", "Fraction of requests rejected", "Rejection rate (%)"))

    fig, axes = plt.subplots(1, len(panels), figsize=(4.8 * len(panels), 5.0), layout="constrained")
    series = list(groups(closed, "closed_C"))
    has_kinf = any((part["K"] >= 10**9).any() for _, part in series) and any((part["K"] < 10**9).any() for _, part in series)
    limits = [closed["closed_C"].min(), closed["closed_C"].max()]
    for ax, (metric, title, ylabel) in zip(axes, panels):
        reject = metric == "Pblock"
        for i, (name, part) in enumerate(series):
            r0 = part.iloc[0]
            color, _ = system_style(r0, i)
            is_inf = has_kinf and r0.K >= 10**9
            curve(
                ax, part, "closed_C", metric, name, color=color,
                ls="--" if is_inf else "-", marker="s" if is_inf else "o",
                mfc="white" if is_inf else color, yscale=100 if reject else 1,
            )
        if reject:
            ax.axhline(1, color="0.35", linestyle=":", lw=1.2, label="1% threshold")
        else:
            ax.plot(limits, limits, ":", color="0.30", lw=1.3, label="y = C")
        axis(ax, "Concurrent connections C", ylabel)
        ax.set_title(title)
        legend(ax, fontsize=7.5)

    title = "Figure 7. Little's law and the rejection rate in a closed system"
    notes = []
    if "XR_ci_low" in closed and closed["XR_ci_low"].notna().all():
        notes.append("95% CIs from per-seed products")
    else:
        notes.append("X·R uses the product of two means. A 95% CI for the product requires per-seed data.")
    if has_err:
        max_dev = float((100 * (closed["XRLittle_mean"] - closed["closed_C"]).abs() / closed["closed_C"]).max())
        notes.append(f"maximum deviation from Little's law of {max_dev:.2f}% across {len(closed)} configurations")
    if notes:
        title += "\n(" + "; ".join(notes) + ")"
    fig.suptitle(title)
    return fig


def special_scenario(df, case, factor, metrics):
    require(df, factor, "scenario", "arch", "c", "K", "gamma")
    part = df[df[factor] > 0].sort_values(["gamma", "c", "arch", "K", factor, "scenario"])
    if part.empty:
        raise ValueError(f"missing {case} configurations ({factor} > 0)")
    require_ci(part, *(metric for metric, _, _, _ in metrics))

    labels, colors = [], []
    for i, row in enumerate(part.itertuples()):
        name = "Bun" if row.arch == "partitioned" else ("Event loop" if row.c == 1 else "Loom")
        if row.arch == "partitioned" and hasattr(row, "kappa"):
            name += f" (κ={row.kappa:g})"
        condition = (
            f"Backend limit {row.backend_limit:g}" if case == "S8" else f"Long CPU requests {100 * row.heavy_prob:g}%"
        )
        labels.append(f"{name} · c={row.c:g}\nK={row.K:g} · γ={row.gamma:g} req/s\n{condition}")
        colors.append(system_style(row, i)[0])

    x = np.arange(len(part))
    fig, axes = plt.subplots(1, len(metrics), figsize=(max(9.2, len(part) * 3.5), 4.8), layout="constrained")
    for ax, (metric, ylabel, scale, limit) in zip(axes, metrics):
        mean = (part[f"{metric}_mean"] * scale).to_numpy()
        low = (part[f"{metric}_ci_low"] * scale).to_numpy()
        high = (part[f"{metric}_ci_high"] * scale).to_numpy()
        unit = "%" if scale == 100 else " ms"
        for xi, m, lo, hi, col in zip(x, mean, low, high, colors):
            ax.errorbar(xi, m, yerr=[[m - lo], [hi - m]], fmt="o", ms=6, capsize=5, lw=1.6, color=col)
            ax.annotate(
                f"{m:.2f}{unit}", xy=(xi, hi), xytext=(0, 6), textcoords="offset points",
                ha="center", va="bottom", fontsize=8.2, color="0.2",
            )
        ax.errorbar([], [], yerr=[[]], fmt="o", color="0.3", capsize=4, label="Simulation (95% CI)")
        show_limit = metric == "Pblock" or ("D" in part and part.D.between(0, 0.05).all())
        if show_limit:
            ax.axhline(limit, color="0.35", linestyle="--", lw=1.1, label=f"{limit:g}{unit} threshold")
        ax.set_xticks(x, labels, fontsize=8.5)
        ax.set_xlim(-0.5, len(x) - 0.5)
        ymax = float(np.nanmax(high))
        ymin = float(np.nanmin(low))
        if show_limit:
            ymax, ymin = max(ymax, limit), min(ymin, limit)
        pad = max(0.14 * (ymax - ymin), 0.1 * ymax, 1.0)
        ax.set_ylim(max(0.0, ymin - 0.12 * pad), ymax + pad)
        axis(ax, "Measured configuration", ylabel)
        legend(ax)
    return fig


def fig_s8(df):
    fig = special_scenario(
        df, "S8", "backend_limit",
        [
            ("Pblock", "System-wide blocking probability (%)", 100, 1),
            ("R", "Mean response time (ms)", 1000, 100),
        ],
    )
    fig.suptitle("S8. Effect of the backend connection limit (95% CI)")
    return fig


def fig_s10(df):
    fig = special_scenario(
        df, "S10", "heavy_prob",
        [
            ("R", "Mean response time (ms)", 1000, 100),
            ("p99", "99th percentile of response time (ms)", 1000, 300),
        ],
    )
    fig.suptitle("S10. Effect of long CPU requests on latency (95% CI)")
    return fig


def _analysis_groups(frame, factor, *, omit=()):
    """Skip groups with duplicate observations at the same factor level."""
    keys = [k for k in PARAMS if k in frame and k != factor and k not in omit]
    duplicate = frame.duplicated([*keys, factor], keep=False)
    if duplicate.any():
        ids = frame.groupby(keys, dropna=False).ngroup()
        frame = frame[~ids.isin(ids[duplicate])]
    if not frame.empty:
        yield from groups(frame, factor, omit=omit)


def _consistency_checks(data, raw):
    """Check Little's law, CPU utilization, the throughput ceiling and lower confidence bounds."""
    lines = [
        "## Little's law, CPU utilization and the throughput ceiling",
        "",
        "Each CSV is checked once per distinct configuration. Open-loop checks compare `L_CPU ≈ X·W_CPU`, `L_IO ≈ X·D`, "
        "`L_sys ≈ X·R` and `U ≈ X·s_eff/c` with a 3% tolerance, excluding finite backends and heavy-request mixtures. "
        "Closed-loop checks compare `X·R + X_err·t_err ≈ C` and test the physical limit `X ≤ X_max`, using 95% confidence intervals across seeds when available.",
        "",
    ]
    open_rows = []
    seed_notes = []
    for key in ("e1", "e2", "e3", "e5"):
        df = data.get(key, pd.DataFrame())
        if df.empty or "arch" not in df:
            continue
        sub = df.copy()
        if "closed_C" in sub:
            sub = sub[sub["closed_C"] <= 0]
        if "backend_limit" in sub:
            sub = sub[sub["backend_limit"].isna() | (sub["backend_limit"] <= 0)]
        if "heavy_prob" in sub:
            sub = sub[sub["heavy_prob"].isna() | (sub["heavy_prob"] == 0)]
        if sub.empty:
            continue
        checks = []
        if {"L_cpu_mean", "X_mean", "W_cpu_mean"} <= set(sub):
            valid = sub[sub["L_cpu_mean"] > 0]
            if not valid.empty:
                dev = 100 * (valid["L_cpu_mean"] - valid["X_mean"] * valid["W_cpu_mean"]).abs() / valid["L_cpu_mean"]
                checks.append(("Little's law for the CPU", len(dev), dev.max(), int((dev <= 3.0).sum())))
        if {"L_io_mean", "X_mean", "D"} <= set(sub):
            valid = sub[(sub["D"] > 0) & (sub["L_io_mean"] > 0)]
            if not valid.empty:
                dev = 100 * (valid["L_io_mean"] - valid["X_mean"] * valid["D"]).abs() / valid["L_io_mean"]
                checks.append(("Little's law for I/O", len(dev), dev.max(), int((dev <= 3.0).sum())))
        if {"L_sys_mean", "X_mean", "R_mean"} <= set(sub):
            valid = sub[sub["L_sys_mean"] > 0]
            if not valid.empty:
                dev = 100 * (valid["L_sys_mean"] - valid["X_mean"] * valid["R_mean"]).abs() / valid["L_sys_mean"]
                checks.append(("Little's law for the system", len(dev), dev.max(), int((dev <= 3.0).sum())))
        if {"U_mean", "X_mean", "c", "s", "kappa"} <= set(sub):
            valid = sub[sub["U_mean"] > 0]
            if not valid.empty:
                u_exp = valid["X_mean"] / valid.apply(capacity, axis=1)
                dev = 100 * (valid["U_mean"] - u_exp).abs() / valid["U_mean"]
                checks.append(("U vs X/X_max", len(dev), dev.max(), int((dev <= 3.0).sum())))
        for name, n, max_dev, n_ok in checks:
            open_rows.append(f"| {key} | {name} | {n} | {max_dev:.3g}% | {n_ok}/{n} |")

        r_df = raw.get(key, pd.DataFrame())
        if "seed" in r_df and {"L_sys", "X", "R"} <= set(r_df):
            r_sub = r_df.copy()
            if "closed_C" in r_sub:
                r_sub = r_sub[r_sub["closed_C"] <= 0]
            if "backend_limit" in r_sub:
                r_sub = r_sub[r_sub["backend_limit"].isna() | (r_sub["backend_limit"] <= 0)]
            if "heavy_prob" in r_sub:
                r_sub = r_sub[r_sub["heavy_prob"].isna() | (r_sub["heavy_prob"] == 0)]
            r_sub = r_sub[r_sub["L_sys"] > 0]
            if not r_sub.empty:
                s_dev = 100 * (r_sub["L_sys"] - r_sub["X"] * r_sub["R"]).abs() / r_sub["L_sys"]
                seed_notes.append(f"`{key}` ({int((s_dev <= 3.0).sum())}/{len(s_dev)} runs within tolerance, max deviation `{s_dev.max():.3g}%`)")

    if open_rows:
        lines += [
            "| Open-loop dataset | Check | Distinct configurations | Max deviation (%) | Within 3% |",
            "|---|---|---:|---:|---:|",
            *open_rows,
            "",
        ]
    if seed_notes:
        lines.append("- Independent runs meeting the system-wide Little's law check (`L_sys ≈ X·R`) by dataset — " + ", ".join(seed_notes) + ".")

    # S8 invariant: L_io <= backend_limit
    e5 = data.get("e5", pd.DataFrame())
    if not e5.empty and {"backend_limit", "L_io_mean"} <= set(e5):
        s8 = e5[e5["backend_limit"] > 0]
        if not s8.empty:
            ok_s8 = (s8["L_io_mean"] <= s8["backend_limit"]).all()
            lines.append(
                f"- In S8, the maximum `L_io_mean` is {s8['L_io_mean'].max():.2f} "
                f"against a backend limit of {s8['backend_limit'].min():g} ({'pass' if ok_s8 else 'fail'})."
            )

    # Closed-loop Little check and physical X <= X_max check
    e4 = data.get("e4", pd.DataFrame())
    if not e4.empty and {"closed_C", "X_mean", "R_mean", "XRLittle_mean", "c", "s", "kappa", "arch"} <= set(e4):
        cl = e4[e4["closed_C"] > 0].copy()
        if not cl.empty:
            cl["dev_pct"] = 100 * (cl["XRLittle_mean"] - cl["closed_C"]) / cl["closed_C"]
            cl["X_max"] = cl.apply(capacity, axis=1)
            if "X_ci_low" in cl:
                cl["over_cap"] = (cl["X_mean"] > cl["X_max"] * 1.03) | (cl["X_ci_low"] > cl["X_max"])
            else:
                cl["over_cap"] = cl["X_mean"] > cl["X_max"] * 1.03
            anomalies = cl[(cl["dev_pct"].abs() > 3.0) | cl["over_cap"]]
            n_ok = len(cl) - len(anomalies)
            max_abs_dev = float(cl["dev_pct"].abs().max())
            lines.append(
                f"- In the closed-loop experiment (design E2, e4_closed_loop.csv), `{n_ok}/{len(cl)}` configurations satisfy both Little's law within 3% "
                f"(maximum absolute deviation `{max_abs_dev:.3g}%`) and the throughput criteria (mean ≤ 1.03·X_max and lower 95% confidence bound ≤ X_max when available)."
            )
            if not anomalies.empty:
                lines += [
                    "",
                    "| Closed-loop configuration to review | C | Measured X / X_max (req/s) | X·R + X_err·t_err | Deviation from Little's law (%) | Finding |",
                    "|---|---:|---:|---:|---:|---|",
                ]
                for r in anomalies.itertuples():
                    note = "X exceeds the physical ceiling" if r.over_cap else "Deviation from Little's law exceeds 3%"
                    lines.append(
                        f"| {r.scenario} | {r.closed_C:g} | {r.X_mean:.1f} / {r.X_max:g} "
                        f"| {r.XRLittle_mean:.1f} | {r.dev_pct:+.2f}% | {note} |"
                    )

    # Check negative CI lower bounds on non-negative metrics
    neg_notes = []
    for key in ("e1", "e2", "e3", "e4", "e5"):
        df = data.get(key, pd.DataFrame())
        if df.empty:
            continue
        for m in NON_NEGATIVE:
            col = f"{m}_ci_low"
            if col in df and (df[col] < 0).any():
                neg_notes.append(f"{key}.{m} (row count {int((df[col] < 0).sum())}, min={df[col].min():.3g})")
    if neg_notes:
        lines.append(
            "- These nonnegative metrics have symmetric 95% confidence intervals extending below zero because their means are close to zero — " + ", ".join(neg_notes) + "."
        )
    return lines


def _sensitivity(data):
    """Rank factors by the range (max − min) across controlled sweeps."""
    lines = [
        "## Sensitivity rankings across the measured sweeps",
        "",
        "For each metric, factors are ranked by the largest range (`max − min`) observed in a controlled sweep. "
        "Sweeps of s or D hold the arrival rate fixed and use the E3 grid at 160 req/s when available. "
        "Sweeps of c use ρ_ref = 0.95 and equal K per core when possible, then fall back to fixed γ and K. "
        "Rankings depend on the parameter levels tested.",
    ]
    sweep_plan = {"e1": ["gamma"], "e2": ["K", "c"], "e3": ["kappa", "D", "s", "c"], "e4": ["closed_C"]}
    names = {"gamma": "γ", "K": "K", "c": "c", "kappa": "κ", "D": "D", "s": "s", "closed_C": "C"}
    responses = {
        "X": (1, "req/s"), "R": (1000, "ms"), "Pblock": (100, "percentage points"),
        "Wq": (1000, "ms"), "U": (100, "percentage points"),
    }
    ranges = {m: {} for m in responses}
    for key, factors in sweep_plan.items():
        frame = data.get(key, pd.DataFrame())
        controls_needed = {
            "arch", "gamma", "c", "K", "s", "D", "kappa", "dist_cpu",
            "closed_C", "backend_limit", "heavy_prob",
        }
        if not controls_needed <= set(frame):
            continue
        for factor in factors:
            if factor not in frame or frame[factor].nunique() < 2:
                continue
            sample = frame.dropna(subset=sorted(controls_needed)).copy()
            candidate_modes = []
            if factor == "c":
                s_norm = sample.copy()
                s_norm["_q"] = (s_norm.K / s_norm.c).mask(s_norm.K >= 10**9, np.inf)
                s_norm["_rho"] = (s_norm.gamma / s_norm.apply(capacity, axis=1)).round(9)
                normalized = s_norm[np.isclose(s_norm._rho, 0.95)]
                candidate_modes.append((normalized, ["_q", "_rho"], ("K", "gamma", "_q", "_rho")))
                candidate_modes.append((sample, [], ()))
            elif key == "e3" and factor in ("s", "D"):
                candidate_modes.append((_e3_design_rows(sample), [], ()))
                candidate_modes.append((sample, [], ()))
            else:
                candidate_modes.append((sample, [], ()))

            for mode_df, controls, omit in candidate_modes:
                found_any = False
                slices = mode_df.groupby(controls, dropna=False) if controls else [(None, mode_df)]
                for _, section in slices:
                    for _, sweep in _analysis_groups(section, factor, omit=omit):
                        if sweep[factor].nunique() < 2:
                            continue
                        found_any = True
                        for metric, (scale, _) in responses.items():
                            col = metric + "_mean"
                            if col not in sweep:
                                continue
                            values = sweep[[factor, col]].replace([np.inf, -np.inf], np.nan).dropna()
                            if values[factor].nunique() < 2 or values[factor].duplicated().any():
                                continue
                            effect = float(scale * (values[col].max() - values[col].min()))
                            ranges[metric][factor] = max(effect, ranges[metric].get(factor, 0.0))
                if found_any:
                    break

    for metric, (_, unit) in responses.items():
        order = sorted(ranges[metric].items(), key=lambda item: -item[1])
        lines.append(
            f"- {metric} ({unit}) — "
            + (", ".join(f"{names[k]} {v:.4g}" for k, v in order) or "no sweep has enough levels.")
        )
    available = set().union(*(set(v) for v in ranges.values()))
    missing = [names[k] for k in names if k not in available]
    if missing:
        lines.append("Controlled sweeps are missing for " + ", ".join(missing) + ", so these factors have no rank.")
    return lines


def _paired_statistics(loom, bun, metric, scale):
    """Estimate differences using the seeds shared by both configurations."""
    paired = loom[["seed", metric]].merge(
        bun[["seed", metric]], on="seed", suffixes=("_loom", "_bun"), validate="one_to_one"
    ).replace([np.inf, -np.inf], np.nan).dropna()
    n = len(paired)
    if n < 2:
        return f"The number of matched seed pairs is {n}. At least two are required for a 95% confidence interval or a paired test."
    a = paired[f"{metric}_loom"].to_numpy(dtype=float) * scale
    b = paired[f"{metric}_bun"].to_numpy(dtype=float) * scale
    differences = a - b
    delta = differences.mean()
    resolution = 8 * np.finfo(float).eps * max(np.abs(a).max(), np.abs(b).max())
    if np.ptp(differences) <= resolution:
        return f"Δ={delta:+.4g}, n={n}. Paired differences are constant to numerical precision, so p_pair and d_z are undefined."
    mean, sd, lo, hi = mean_ci(differences)
    p = stats.ttest_1samp(differences, popmean=0.0).pvalue
    return f"Δ={mean:+.4g} [{lo:+.4g}, {hi:+.4g}], n={n}, p_pair={p:.3g}, d_z={mean/sd:.3g}"


def _compare_architectures(data, raw):
    lines = [
        "## Spring Loom and Bun",
        "",
        "Each comparison matches the arrival rate, worker count, capacity, CPU and I/O times, and service-time distribution. "
        "At κ = 1, the two architectures have the same nominal CPU capacity. At κ > 1, the comparison also includes "
        "the assumed increase in Bun's CPU service time by a factor of κ.",
        "",
    ]
    keys = [
        "gamma", "c", "K", "s", "D", "dist_cpu", "closed_C", "backend_limit",
        "heavy_prob", "dist_io", "routing", "heavy_mult", "think_time", "t_err",
    ]
    head = [
        "| Dataset and conditions | Bun κ | Metric | Loom [95% CI] | Bun [95% CI] | Paired comparison |",
        "|---|---:|---|---:|---:|---|",
    ]
    rows = []
    for key in ("e1", "e2", "e3"):
        frame = data.get(key, pd.DataFrame())
        if not {"arch", "kappa", *keys[:5]} <= set(frame):
            continue
        original = raw.get(key, pd.DataFrame())
        shared = frame[(frame.arch == "shared") & (frame.c > 1)]
        for _, loom in shared.iterrows():
            match = frame.arch.eq("partitioned")
            for col in keys:
                if col in frame:
                    match &= frame[col].eq(loom[col]) | (frame[col].isna() & pd.isna(loom[col]))
            for _, bun in frame[match].iterrows():
                samples = []
                for row in (loom, bun):
                    if original is None or "seed" not in original:
                        break
                    mask = pd.Series(True, index=original.index)
                    for col in ["arch", "kappa", *keys]:
                        if col in original and col in row:
                            mask &= original[col].eq(row[col]) | (original[col].isna() & pd.isna(row[col]))
                    reps = original.loc[mask].sort_values("seed")
                    if reps.empty or reps.seed.isna().any() or reps.seed.duplicated().any():
                        break
                    samples.append(reps)

                for metric in ("X", "R", "Pblock"):
                    col = metric + "_mean"
                    if col not in frame or not np.isfinite([loom[col], bun[col]]).all():
                        continue
                    scale, unit = {"X": (1, "req/s"), "R": (1000, "ms"), "Pblock": (100, "%")}[metric]
                    low, high = metric + "_ci_low", metric + "_ci_high"
                    if {low, high} <= set(frame) and np.isfinite([r[c] for r in (loom, bun) for c in (low, high)]).all():
                        values = [
                            f"{r[col] * scale:.4g} [{r[low] * scale:.4g}, {r[high] * scale:.4g}]"
                            for r in (loom, bun)
                        ]
                    else:
                        values = [f"{r[col] * scale:.4g}" for r in (loom, bun)]

                    decision = "Only per-system means or confidence intervals are available. The paired comparison requires results by seed."
                    if len(samples) == 2 and all(metric in r for r in samples):
                        decision = _paired_statistics(samples[0], samples[1], metric, scale)
                    desc = (
                        f"{key}, γ={loom.gamma:g}, c={loom.c:g}, K={loom.K:g}, "
                        f"s={1000 * loom.s:g} ms, D={1000 * loom.D:g} ms"
                    )
                    if "dist_cpu" in loom:
                        desc += f", {loom.dist_cpu}"
                    rows.append(
                        f"| {desc} | {bun.kappa:g} | {metric} ({unit}) | {values[0]} | {values[1]} | {decision} |"
                    )
    if not rows:
        return lines + ["No pair of configurations has enough information for comparison."]
    footnote = (
        "Δ is the mean paired difference (Loom − Bun) across seeds, with a 95% Student's t confidence interval. "
        "p_pair is the two-sided t-test p-value for a mean difference of zero. "
        "d_z is Δ divided by the sample standard deviation of the differences. Each p-value applies to one comparison."
    )
    return lines + head + rows + ["", footnote]


def _factorial(frame):
    lines = ["## E6 — ANOVA for the 2³ factorial design", ""]
    if frame is None or frame.empty:
        return lines + [
            "Tables 9 and 10 of Design.pdf specify eight combinations of ρ_ref ∈ {0.7, 1.1}, K/core ∈ {10, 100} and c ∈ {1, 8}. "
            "The E6 data needed to estimate main effects and interactions are missing."
        ]
    f = frame.copy()
    if "c" not in f:
        return lines + ["The E6 data are missing c."]
    if "rho_ref" not in f:
        if "level" in f:
            f["rho_ref"] = f.level
        elif {"gamma", "s"} <= set(f):
            f["rho_ref"] = f.gamma * f.s / f.c
    if "K_per_core" not in f and "K" in f:
        f["K_per_core"] = f.K / f.c
    axes = ["rho_ref", "K_per_core", "c"]
    if not set(axes) <= set(f):
        return lines + ["The E6 data are missing ρ_ref or K/core."]
    for col, target in {"arch": "shared", "dist_cpu": "exp", "closed_C": 0, "heavy_prob": 0}.items():
        if col in f:
            f = f[f[col] == target]
    for col, target in [("D", 0.05), ("s", 0.001)]:
        if col in f:
            f = f[np.isclose(f[col], target)]
    if "backend_limit" in f:
        f = f[f.backend_limit.isna() | (f.backend_limit == -1)]
    f["rho_ref"] = f.rho_ref.round(8)
    levels = [(0.7, 1.1), (10, 100), (1, 8)]
    cells = pd.MultiIndex.from_product(levels, names=axes)
    f = f.set_index(axes)
    f = f[f.index.isin(cells)]
    if len(f.index.unique()) != 8:
        return lines + ["ANOVA requires all eight (ρ_ref, K/core, c) cells from Table 9 of Design.pdf. At least one cell is missing."]
    lines += [
        "Effects are two-level contrasts. The error variance pools variation across seeds within each cell.", "",
        "| Metric | Effect | df1 | df2 | F | p |", "|---|---|---:|---:|---:|---:|",
    ]
    signs = np.array([[-1 if x == pair[0] else 1 for x, pair in zip(point, levels)] for point in cells])
    completed = 0
    for metric in ("X", "R", "Pblock"):
        if metric in f and "seed" in f:
            runs = f[[metric, "seed"]].replace([np.inf, -np.inf], np.nan).dropna().reset_index()
            if runs.duplicated([*axes, "seed"]).any():
                continue
            est = runs.groupby(axes)[metric].agg(["mean", "std", "count"]).reindex(cells)
        elif {metric + "_mean", metric + "_std", "n_seeds"} <= set(f) and f.index.is_unique:
            est = f[[metric + "_mean", metric + "_std", "n_seeds"]].reindex(cells).copy()
            est.columns = ["mean", "std", "count"]
        else:
            continue
        if not np.isfinite(est).all().all() or (est["count"] < 2).any() or (est["std"] < 0).any():
            continue
        n = est["count"].to_numpy()
        df = n.sum() - 8
        mse = np.dot(n - 1, est["std"] ** 2) / df
        if mse <= 0:
            continue
        for bits in ((0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)):
            contrast = signs[:, bits].prod(axis=1) @ est["mean"]
            test = contrast**2 / (mse * (1 / n).sum())
            name = " × ".join(("ρ_ref", "K/core", "c")[i] for i in bits)
            lines.append(f"| {metric} | {name} | 1 | {df:g} | {test:.4g} | {stats.f.sf(test, 1, df):.4g} |")
        completed += 1
    return lines if completed else lines[:-4] + ["The test requires replicates, sample sizes, standard deviations and positive residual variance."]


def _highest_passing_load(series):
    """Apply the delay-specific thresholds in Table 1 of Design.pdf to an open-loop load sweep."""
    if "D" not in series or series.D.isna().any() or series.D.nunique() != 1:
        return "missing a single defined value of D"
    delay = series.D.iloc[0]
    if 0 <= delay <= 0.05:
        mean, tail, limit_mean, limit_tail = "R_mean", "p99_mean", 0.100, 0.300
    elif np.isclose(delay, 0.200):
        mean, tail, limit_mean, limit_tail = "W_cpu_mean", "p99_cpu_mean", 0.050, 0.250
    else:
        return "no design threshold for this value of D"
    required = ["gamma", "Pblock_mean", "X_mean", mean, tail]
    missing = [col for col in required if col not in series or not np.isfinite(series[col]).all()]
    if missing:
        return "missing " + ", ".join(missing)
    passing = series[
        (series.Pblock_mean < 0.01) & (series.X_mean >= 0.95 * series.gamma)
        & (series[mean] < limit_mean) & (series[tail] < limit_tail)
    ]
    return f"{passing.gamma.max():g}" if not passing.empty else "none passed"


def analysis(data, raw):
    if all(frame.empty for frame in data.values()):
        return [
            "## Results analysis", "",
            "Measurements are needed to locate the throughput knee, check consistency, compare Loom and Bun, "
            "and assess bottlenecks, error and sensitivity.", "",
            *_factorial(None),
        ]

    lines = [
        "## Saturation and bottlenecks", "",
        "The knee is the load level immediately before the first increase in γ for which Xᵢ < 1.02·Xᵢ₋₁. Its location depends on the spacing of the tested loads. "
        "The final column applies all four open-loop thresholds from Table 1 of Design.pdf. Two are P_block < 1% and X ≥ 0.95·γ. "
        "The other two depend on latency. For D ≤ 50 ms, mean R must be below 100 ms and p99(R) below 300 ms. "
        "For D = 200 ms, mean W_CPU must be below 50 ms and p99(W_CPU) below 250 ms.", "",
        "| System and configuration | Knee γ → confirming γ (req/s) | X at knee / X_max (req/s) | Peak U_CPU | First γ where P_block rises | First γ with P_block ≥ 1% | Highest γ meeting all four thresholds |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    e1 = data.get("e1", pd.DataFrame())
    starts = len(lines)
    peaks, onsets = {}, {}
    if {"gamma", "arch"} <= set(e1):
        for label, sample in _analysis_groups(e1, "gamma"):
            series = sample.dropna(subset=["gamma"])
            if series.empty:
                continue
            change = knee(series) if "X_mean" in series else None
            cap_val = capacity(series.iloc[0]) if {"c", "s", "kappa"} <= set(series) else np.nan
            cap = f"{cap_val:.4g}" if np.isfinite(cap_val) else "—"
            interval = "none observed" if "X_mean" in series else "missing X_mean"
            if change is not None:
                interval = f"{change[0].gamma:g} → {change[1].gamma:g}"
            measured = (
                f"{change[0].X_mean:.4g} ({100 * change[0].X_mean / cap_val:.1f}%)"
                if change is not None and np.isfinite(cap_val)
                else (f"{change[0].X_mean:.4g}" if change is not None else "—")
            )
            busy = series.dropna(subset=["U_mean"]) if "U_mean" in series else series.iloc[:0]
            utilization = "—"
            if not busy.empty:
                row = busy.loc[busy.U_mean.idxmax()]
                utilization = f"{row.U_mean:.2%} at γ={row.gamma:g}"
                peaks[label] = row.U_mean
            pb = series.dropna(subset=["Pblock_mean"]) if "Pblock_mean" in series else series.iloc[:0]
            rises = pb[pb.Pblock_mean.diff() > 0] if not pb.empty else pb
            above = pb[pb.Pblock_mean >= 0.01] if not pb.empty else pb
            onset = "—"
            if not rises.empty:
                onsets[label] = rises.gamma.iloc[0]
                onset = f"{onsets[label]:g}"
            threshold = f"{above.gamma.iloc[0]:g}" if not above.empty else "—"
            sla_max = _highest_passing_load(series)
            lines.append(
                f"| {label} | {interval} | {measured} / {cap} | {utilization} | {onset} | {threshold} | {sla_max} |"
            )
    if len(lines) == starts:
        lines = [lines[0], "", "The E1 data are insufficient for a load sweep."]
    if peaks:
        names = ", ".join(k for k, v in peaks.items() if v == max(peaks.values()))
        lines += ["", f"Peak CPU utilization was {max(peaks.values()):.2%} for {names}."]
    if onsets:
        names = ", ".join(k for k, v in onsets.items() if v == min(onsets.values()))
        lines += ["", f"The earliest increase in P_block occurred at γ={min(onsets.values()):g} req/s for {names}."]
    e3 = data.get("e3", pd.DataFrame())
    if {"D", "scenario", "gamma", "W_cpu_mean"} <= set(e3):
        long_io = e3[np.isclose(e3.D, 0.200)]
        if not long_io.empty:
            lines += ["", "### CPU residence time at D = 200 ms (Table 1 of Design.pdf)", "",
                      "| Configuration | γ (req/s) | Mean CPU time (ms, target < 50) | p99 CPU time (ms, target < 250) |",
                      "|---|---:|---:|---:|"]
            for r in long_io.itertuples():
                tail = getattr(r, "p99_cpu_mean", np.nan)
                tail_text = f"{1000 * tail:.3f}" if np.isfinite(tail) else "unmeasured"
                lines.append(f"| {r.scenario} | {r.gamma:g} | {1000*r.W_cpu_mean:.3f} | {tail_text} |")
    lines += [
        "",
        "U is the fraction of time CPU workers are busy. With an open workload and unlimited I/O capacity, the CPU sets the throughput ceiling. "
        "At steady state, R = W_CPU + D and L_IO = X·D relate mean values. "
        "Departures from a finite-capacity CPU station can deviate from a Poisson process. S8 limits backend capacity, so "
        "applying the Erlang-B formula there requires checking its assumption of independent Poisson arrivals. "
        "The S8 blocking probability in this dataset includes rejections at both the CPU and the backend.",
        "",
        *_consistency_checks(data, raw),
        "",
        "## Deviation between simulation and analytical results",
        "",
        "Relative error is δ = 100·|simulation − theory| / |theory|. The report uses absolute error when "
        "ana_Pblock ≤ 0.001 (0.1%) or ana_Wq ≤ 10⁻⁶ s (0.001 ms). The report generator defines these cutoffs. "
        "Table 1 of Design.pdf calls for absolute error when P_block is small.",
        "",
    ]

    comparisons = []
    excluded_abs = {}
    for key in ("e1", "e2", "e3"):
        frame = data.get(key, pd.DataFrame())
        strata = [(key + " (all loads)", frame)]
        if key == "e1" and {"arch", "c", "s", "kappa", "gamma"} <= set(frame) and not frame.empty:
            low, near = [], []
            for _, group in _analysis_groups(frame, "gamma"):
                sample = group.dropna(subset=["gamma", "s", "c", "kappa"])
                if not sample.empty:
                    low.append(sample.iloc[0])
                    near.append(sample.loc[(sample.gamma / capacity(sample.iloc[0]) - 1).abs().idxmin()])
            strata.extend([("e1 (low load)", pd.DataFrame(low)), ("e1 (near capacity)", pd.DataFrame(near))])
        for label, sample in strata:
            for metric in ("X", "R", "Pblock", "U", "W_cpu", "Wq", "L_cpu", "L_io", "L_sys"):
                mean, theory = metric + "_mean", "ana_" + metric
                if not {mean, theory} <= set(sample):
                    continue
                valid = sample[[mean, theory]].replace([np.inf, -np.inf], np.nan).dropna()
                floor = 1e-3 if metric == "Pblock" else (1e-6 if metric == "Wq" else 0.0)
                tiny = valid[valid[theory].abs() <= floor]
                if label.endswith("(all loads)") and not tiny.empty and metric in ("Pblock", "Wq"):
                    max_abs = float((tiny[mean] - tiny[theory]).abs().max())
                    excluded_abs[f"{key}.{metric}"] = (len(tiny), max_abs)
                valid = valid[valid[theory].abs() > floor]
                if not valid.empty:
                    errors = 100 * (valid[mean] / valid[theory] - 1).abs()
                    lo, hi = metric + "_ci_low", metric + "_ci_high"
                    covered = "—"
                    if {lo, hi} <= set(sample):
                        aligned = sample.loc[valid.index, [lo, hi, theory]].dropna()
                        if len(aligned):
                            count = aligned[theory].between(aligned[lo], aligned[hi]).sum()
                            covered = f"{count}/{len(aligned)}"
                    tandem = str(int((errors < 3).sum())) if metric in ("Pblock", "R", "L_io") else "—"
                    comparisons.append(
                        f"| {label} | {metric} | {len(valid)} | {errors.mean():.4g} "
                        f"| {errors.max():.4g} | {tandem} | {covered} |"
                    )
    lines += (
        [
            "| Dataset and load | Metric | Configurations | Mean δ (%) | Max δ (%) | Count with δ < 3% (tandem, Design §9.4) | 95% CIs containing theory |",
            "|---|---|---:|---:|---:|---:|---:|",
            *comparisons,
        ]
        if comparisons
        else ["No paired simulation and analytical results are available."]
    )
    if excluded_abs:
        summary_tiny = ", ".join(
            f"{k} (row count {n}, max |sim−ana| = {v * (100 if k.endswith('Pblock') else 1000):.4g} "
            f"{'percentage points' if k.endswith('Pblock') else 'ms'})"
            for k, (n, v) in sorted(excluded_abs.items())
        )
        lines += ["", f"Rows at or below the denominator cutoff for relative error — {summary_tiny}."]
    verification = data.get("verification", pd.DataFrame())
    if not verification.empty:
        lines += ["", f"Figure 8 compares {len(verification)} single-station configurations. "
                  "The file fig8_verification.md reports the error flag and 95% confidence interval coverage separately.", ""]
    return lines + _sensitivity(data) + [""] + _compare_architectures(data, raw) + [""] + _factorial(raw.get("e6"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=RESULTS, help="Directory containing the benchmark CSV files")
    parser.add_argument("--output-dir", type=Path, help="Output directory (defaults to figures/ in the input directory)")
    parser.add_argument(
        "--formats", nargs="+", default=["png"], metavar="png,pdf",
        help="Figure formats (png, pdf or both)",
    )
    args = parser.parse_args(argv)
    formats = list(dict.fromkeys(v.lower() for arg in args.formats for v in arg.split(",")))
    if not set(formats) <= {"png", "pdf"}:
        parser.error("--formats accepts only png and pdf")
    output = args.output_dir or args.input_dir / "figures"
    output.mkdir(parents=True, exist_ok=True)

    files = FILES.copy()
    notes, written = [], []
    factorials = sorted(args.input_dir.glob("e6*.csv"))
    if len(factorials) == 1:
        files["e6"] = factorials[0].name
    elif factorials:
        notes.append("Multiple E6 CSV files match. Select a single file for the factorial design.")

    data, raw = {}, {}
    for key, filename in files.items():
        try:
            data[key], raw[key] = read_csv(args.input_dir / filename, key, notes=notes)
        except (OSError, ValueError) as err:
            reason = "file missing" if isinstance(err, FileNotFoundError) else str(err)
            notes.append(f"{filename} — {reason}.")
            data[key], raw[key] = pd.DataFrame(), pd.DataFrame()

    attach_raw_seeds(args.input_dir, data, raw, notes)

    capacity_data = data["e2"]
    if "c" in capacity_data and capacity_data.c.nunique() == 1:
        notes.append(
            f"Figure 6 has only c={capacity_data.c.dropna().iloc[0]:g} in {FILES['e2']}. "
            "The data support comparisons across K within each system. Isolating the effect of c requires additional core counts."
        )
    if "gamma" in capacity_data and capacity_data.gamma.nunique() == 1:
        notes.append(
            f"Figure 3 uses the K sweep at γ={capacity_data.gamma.dropna().iloc[0]:g} req/s. "
            "The γ and K sweeps are independent."
        )
    if "XRLittle_mean" in data["e4"] and "t_err" not in data["e4"]:
        delay = " and z = 0" if "think_time" not in data["e4"] else ""
        notes.append(f"Figure 7 uses t_err = 10 ms{delay} from the benchmark's closed-loop configuration (design E2).")

    # Figures from Table 11 of Design.pdf, plus sensitivity plots and direct comparisons for Groups 3 and 4.
    cores_source = data["e2"] if ("c" in data["e2"] and data["e2"].c.nunique() >= 2) else (
        data["e3"] if ("c" in data["e3"] and data["e3"].c.nunique() >= 2) else data["e2"]
    )
    figures = [
        ("fig1_e1_throughput", fig1_throughput, [data["e1"]]),
        ("fig2_latency", fig2_latency, [data["e1"]]),
        ("fig3_blocking", fig3_blocking, [data["e1"], data["e2"], notes]),
        ("fig4_utilization", fig4_utilization, [data["e1"], data["e3"], notes]),
        ("fig5_io_delay", fig5_delay, [data["e3"]]),
        ("fig6_capacity", fig6_capacity, [data["e2"]]),
        ("fig7_closed_loop", fig7_closed, [data["e4"]]),
        ("loom_vs_bun", fig_loom_vs_bun, [data["e2"]]),
        ("sensitivity_kappa", fig_kappa, [data["e3"]]),
        ("sensitivity_s", fig_service, [data["e3"]]),
        ("sensitivity_c", fig_cores, [cores_source]),
        ("s8_backend", fig_s8, [data["e5"]]),
        ("s10_long_cpu", fig_s10, [data["e5"]]),
    ]
    table = "fig8_verification.md"
    summary_path = output / "analysis_summary.md"
    owned_names = {f"{stem}.{fmt}" for stem, _, _ in figures for fmt in ("png", "pdf")} | {table}
    previous = set()
    if summary_path.is_file():
        old_lines = summary_path.read_text(encoding="utf-8", errors="replace").splitlines()
        if old_lines and old_lines[0] in (SUMMARY_TITLE, LEGACY_SUMMARY_TITLE):
            previous = {n for n in owned_names if f"- [{n}]({n})" in old_lines and (output / n).is_file()}

    retained = []
    for stem, draw, inputs in figures:
        try:
            fig = draw(*inputs)
            for fmt in ("png", "pdf"):
                name = f"{stem}.{fmt}"
                if fmt not in formats and name not in previous:
                    if fmt == "png" and "pdf" in formats:
                        # Use the same layout as when a PNG is rendered before a PDF.
                        initial_dpi = fig.dpi
                        fig.set_dpi(DPI)
                        fig.draw_without_rendering()
                        fig.set_dpi(initial_dpi)
                    continue
                # Omit timestamps so identical CSV data produce byte-identical PDFs.
                metadata = {"CreationDate": None, "ModDate": None} if fmt == "pdf" else None
                if fmt in formats:
                    fig.savefig(output / name, dpi=DPI, metadata=metadata)
                    written.append(name)
                else:
                    with BytesIO() as buffer:
                        fig.savefig(buffer, format=fmt, dpi=DPI, metadata=metadata)
                        if buffer.getvalue() == (output / name).read_bytes():
                            retained.append(name)
        except ValueError as err:
            notes.append(f"Skipped {stem} — {err}.")
        finally:
            plt.close("all")

    try:
        fig8_verification(data["verification"], output / table)
        written.append(table)
    except ValueError as err:
        notes.append(f"Skipped {table} — {err}.")

    summary = [SUMMARY_TITLE, "", "## Run outputs", ""]
    summary.extend(f"- [{name}]({name})" for name in written)
    if not written:
        summary.append("More data are needed to produce figures or a verification table.")
    if retained:
        summary += ["", "## Previously generated formats that match the current data", ""]
        summary.extend(f"- [{name}]({name})" for name in retained)
    if notes:
        summary += ["", "## Data coverage and processing notes", "", *[f"- {s}" for s in notes]]
    summary += ["", *analysis(data, raw)]

    for stale in previous.difference(written, retained):
        (output / stale).unlink(missing_ok=True)
    summary_path.write_text("\n".join(summary) + "\n", encoding="utf-8")

    for message in notes:
        print(message)
    print(f"Wrote {len(written)} figures and tables plus analysis_summary.md to {output}")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
