#!/usr/bin/env python3
"""Cactus plots of the Phase 2 report, drawn from the CPU-time tables in results/.

Run from logs_analysis/ after the tables have been written from the logs:

    cd logs_analysis
    export LOGS_DIR=../logs_rerun
    python3 fps_and_cpu.py                              # logs -> results/cpu*.csv, fixed_points*.csv
    python3 merge_reduced_into_results.py D2 K2 K4 K6   # reduced runs -> extra columns
    python3 cactus_plots.py                             # tables -> cactus plots

It reads results/cpu.csv (BBM), results/cpu_fasp.csv (pseudo-random + Selected) and
results/cpu_adf.csv (ADF), and writes to results/:

    cactus_bbm.pdf       BBM, original networks
    cactus_selected.pdf  Selected models, original networks
    cactus_random.pdf    pseudo-random networks, original networks (x-axis cut at 20 of 400)
    cactus_all.pdf       BBM + pseudo-random + Selected, original networks
    cactus_reduced.pdf   fASP-c, fASP-s, H.E. on the original and the D2/K2/K4/K6 networks
                         (BBM + Selected; columns <solver>_<variant>, whose CPU times include
                         the reduction time)
    cactus_adf.pdf       ADF, original networks

A run counts as solved when its CPU cell is a number. A plot whose table or columns are
missing is skipped with a message. Needs matplotlib (on Ubuntu: sudo apt install
python3-matplotlib).
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

try:
    import matplotlib
except ImportError:
    sys.exit("matplotlib is missing; install it with: sudo apt install python3-matplotlib "
             "(or: python3 -m pip install matplotlib)")
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from common import (BBM_INSTANCE_IDS, PSEUDO_RANDOM_INSTANCE_IDS, RESULTS_DIRNAME,  # noqa: E402
                    SELECTED_INSTANCE_IDS, Solver)

SOLVERS = [(Solver.FASP_CONJ, "fASP-c", "o"), (Solver.FASP_SRC, "fASP-s", "s"),
           (Solver.HYBRID_BMSA, "H.E.", "^"), (Solver.FASP_PROJ, "fASP-proj", "D")]
VARIANTS = ["D2", "K2", "K4", "K6"]
TIME_LIMIT = 1800  # seconds of CPU time

BBM = list(BBM_INSTANCE_IDS)
SELECTED = list(SELECTED_INSTANCE_IDS)
RANDOM = list(PSEUDO_RANDOM_INSTANCE_IDS)

COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
INK, INK2, GRID = "#1f1f1f", "#5c5c5c", "#e3e3e3"
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6})


def read_table(path: Path) -> dict[str, dict[str, str]] | None:
    """{instance: {column: cell}} of a CPU-time table, or None if it does not exist."""
    if not path.exists():
        return None
    with open(path, newline="") as f:
        return {row["Instance"]: row for row in csv.DictReader(f)}


def columns(table: dict[str, dict[str, str]]) -> set[str]:
    return set(next(iter(table.values()))) if table else set()


def cpu_time(cell: str | None) -> float | None:
    """The CPU time of a solved run, None for TIMEOUT, OUT_OF_MEMORY, NOT_RUN, ..."""
    try:
        t = float(cell)
    except (TypeError, ValueError):
        return None
    return t if t <= TIME_LIMIT else None


def solved_times(table, instances, column) -> list[float]:
    times = (cpu_time(table[i].get(column)) for i in instances if i in table)
    return [t for t in times if t is not None]


def cactus(ax, series, total, title=None, show_total=True):
    """series: [(label, times, marker)]; one step curve per series, sorted by time."""
    for i, (label, times, marker) in enumerate(series):
        ts = sorted(max(t, 0.01) for t in times)
        ax.plot(range(1, len(ts) + 1), ts, color=COLORS[i], lw=1.6, marker=marker, ms=3.2,
                markevery=max(1, len(ts) // 25) if len(ts) > 40 else 1,
                label=f"{label} ({len(ts)})", drawstyle="steps-post")
    ax.set_yscale("log")
    ax.set_ylim(0.01, 1800)
    if show_total:
        ax.axvline(total, color=INK2, ls="--", lw=0.8)
    ax.set_xlim(0, total * 1.04)
    ax.set_xlabel("Solved instances")
    ax.set_ylabel("CPU time [s]")
    ax.legend(loc="upper left")
    if title:
        ax.set_title(title, fontsize=10, color=INK, loc="left")


def save(fig, out_dir, name, png):
    fig.tight_layout()
    fig.savefig(out_dir / f"{name}.pdf")
    if png:
        fig.savefig(out_dir / f"{name}.png", dpi=110)
    plt.close(fig)
    print(f"wrote {out_dir / name}.pdf")


def original_plot(table, instances, name, out_dir, png, xmax=None, ymin=None):
    """One cactus plot of the four solvers; with xmax, the x-axis stops at xmax instead of at the
    number of instances (used for the pseudo-random set, where at most 15 of 400 are solved)."""
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    series = [(label, solved_times(table, instances, s.value), mk) for s, label, mk in SOLVERS]
    cactus(ax, series, xmax or len(instances), show_total=xmax is None)
    if xmax:
        ax.set_xticks(range(0, xmax + 1, 5))
        ax.set_xlabel(f"Solved instances (of {len(instances)})")
    if ymin:
        ax.set_ylim(ymin, 1800)
    save(fig, out_dir, name, png)
    return {label: len(times) for label, times, _ in series}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Cactus plots of the Phase 2 report, drawn from the CPU-time tables in results/.")
    ap.add_argument("--results", type=Path, default=Path(RESULTS_DIRNAME),
                    help="directory with the tables, also the output directory (default: results)")
    ap.add_argument("--png", action="store_true", help="also write .png files")
    args = ap.parse_args(argv)
    out = args.results

    bbm = read_table(out / "cpu.csv")
    fasp = read_table(out / "cpu_fasp.csv")
    adf = read_table(out / "cpu_adf.csv")
    if bbm is None or fasp is None:
        sys.exit(f"{out}/cpu.csv or {out}/cpu_fasp.csv is missing: run python3 fps_and_cpu.py first")
    for name, table in (("cpu.csv", bbm), ("cpu_fasp.csv", fasp)):
        missing = [s.value for s, _, _ in SOLVERS if s.value not in columns(table)]
        if missing:
            sys.exit(f"{out}/{name} has no column {', '.join(missing)}: run python3 fps_and_cpu.py again")
    both = {**bbm, **fasp}  # BBM ids (001 ...) and fASP ids do not overlap

    counts = {
        "BBM": original_plot(bbm, BBM, "cactus_bbm", out, args.png),
        "Selected": original_plot(fasp, SELECTED, "cactus_selected", out, args.png, ymin=0.1),
        "Pseudo-random": original_plot(fasp, RANDOM, "cactus_random", out, args.png, xmax=20, ymin=0.1),
        "All (BBM, Pseudo-random, Selected)": original_plot(both, BBM + RANDOM + SELECTED, "cactus_all",
                                                            out, args.png),
    }

    # reduced networks: one panel per solver, original + the four variants, BBM + Selected
    need = [f"{s.value}_{v}" for s, _, _ in SOLVERS[:3] for v in VARIANTS]
    absent = [c for c in need if c not in columns(bbm) or c not in columns(fasp)]
    if absent:
        print(f"skipping cactus_reduced: cpu.csv / cpu_fasp.csv have no column {', '.join(absent)} "
              f"(run python3 merge_reduced_into_results.py {' '.join(VARIANTS)})")
    else:
        real = BBM + SELECTED
        fig, axs = plt.subplots(1, 3, figsize=(12, 3.9), sharey=True)
        for ax, (s, label, _) in zip(axs, SOLVERS[:3]):
            series = [("Original", solved_times(both, real, s.value), "o")]
            series += [(v, solved_times(both, real, f"{s.value}_{v}"), mk)
                       for v, mk in zip(VARIANTS, ["s", "^", "D", "v"])]
            cactus(ax, series, len(real), title=label)
            ax.set_xlim(150, len(real) + 3)
            ax.set_ylim(0.1, 1800)
            if ax is not axs[0]:
                ax.set_ylabel("")
            counts[f"Reduced, {label}"] = {lab: len(t) for lab, t, _ in series}
        save(fig, out, "cactus_reduced", args.png)

    if not adf:
        print(f"skipping cactus_adf: {out}/cpu_adf.csv is missing or empty (run python3 fps_and_cpu.py)")
    else:
        counts[f"ADF ({len(adf)})"] = original_plot(adf, list(adf), "cactus_adf", out, args.png)

    print("\nsolved instances per plot:")
    for plot, c in counts.items():
        print(f"  {plot}: " + ", ".join(f"{k} {n}" for k, n in c.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
