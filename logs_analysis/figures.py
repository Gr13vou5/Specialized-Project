#!/usr/bin/env python3
"""Figures of the Phase 2 report besides the cactus plots, drawn from CSV tables.

Run from logs_analysis/ after the tables have been written from the logs:

    cd logs_analysis
    export LOGS_DIR=../logs_rerun
    python3 fps_and_cpu.py                              # logs -> results/*.csv
    python3 merge_reduced_into_results.py D2 K2 K4 K6   # reduced runs -> extra columns
    python3 figures.py                                  # tables -> figures

It writes to results/:

    reduction_size.pdf   share of the non-source nodes that each reduction variant leaves, per
                         set (BBM, Selected, pseudo-random), from ../reduction.csv (bn_reduce.py)
    answers_vs_fps.pdf   answer sets enumerated by clingo against the number of fixed points,
                         for fASP-proj (projected answers) and fASP-s (stable models), on the
                         BBM and Selected models that each solves on the original network and
                         that have at least one fixed point; from results/answers.csv,
                         results/cpu.csv, results/cpu_fasp.csv and the fixed_points tables

The number of fixed points of a network is the count that most finished runs report, over
fASP-c, fASP-s, H.E. and fASP-proj on the original and the reduced networks (the counts agree
except for H.E. on two BBM models, see the report). Needs matplotlib.
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
from collections import Counter
from pathlib import Path

from cactus_plots import COLORS, INK2, VARIANTS, cpu_time, plt, read_table, save  # style and helpers
from common import RESULTS_DIRNAME, Solver

REDUCTION_VARIANTS = ["C", "L", "S", "D2", "K2", "K4", "K6"]
REDUCTION_SETS = ["BBM", "Selected", "Random"]  # the set column of reduction.csv
SOLVER_COLUMNS = {s.value for s in Solver} | {f"{s.value}_{v}" for s in Solver for v in VARIANTS}


def reduction_size(reduction_csv: Path, out: Path, png: bool) -> dict:
    with open(reduction_csv, newline="") as f:
        rows = list(csv.DictReader(f))
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    w = 0.26
    summary = {}
    for i, set_name in enumerate(REDUCTION_SETS):
        rs = [r for r in rows if r["set"] == set_name]
        nonsource = sum(int(r["nonsource"]) for r in rs)
        # non-source nodes left by variant v: nodes not removed that are not sources afterwards
        ys = [100 * sum(int(r["n"]) - int(r[f"rm_{v}"]) - int(r[f"src_{v}"]) for r in rs) / nonsource
              for v in REDUCTION_VARIANTS]
        xs = [j + (i - 1) * (w + 0.02) for j in range(len(REDUCTION_VARIANTS))]
        ax.bar(xs, ys, width=w, color=COLORS[i], label=f"{set_name} ({nonsource:,})", zorder=3)
        summary[f"{set_name} ({len(rs)} networks, {nonsource:,} non-source nodes)"] = dict(zip(REDUCTION_VARIANTS, ys))
    ax.set_xticks(range(len(REDUCTION_VARIANTS)))
    ax.set_xticklabels(REDUCTION_VARIANTS)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Non-source nodes left [%]")
    ax.set_xlabel("Reduction variant")
    ax.grid(axis="x", visible=False)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=9,
              title="Set (non-source nodes before reduction)", title_fontsize=9)
    save(fig, out, "reduction_size", png)
    return summary


def fixed_point_count(row: dict[str, str]) -> int | None:
    """The count that most finished runs of the four solvers report (cells with a *)."""
    counts = Counter(int(v[:-1]) for c, v in row.items() if c in SOLVER_COLUMNS and v.endswith("*"))
    return counts.most_common(1)[0][0] if counts else None


def answers_vs_fps(results: Path, out: Path, png: bool) -> dict:
    with open(results / "answers.csv", newline="") as f:
        answers = list(csv.DictReader(f))
    cpu = {**read_table(results / "cpu.csv"), **read_table(results / "cpu_fasp.csv")}
    fps = {**read_table(results / "fixed_points.csv"), **read_table(results / "fixed_points_fasp.csv")}

    # solved runs with an answer count: {label: {instance: (set, fixed points, answers)}}
    solved = {"fASP-proj": {}, "fASP-s": {}}
    for a in answers:
        i = a["Instance"]
        fp = fixed_point_count(fps[i])
        if a["Set"] not in ("BBM", "Selected") or fp is None:
            continue
        for label, solver, col in (("fASP-proj", Solver.FASP_PROJ, "fASP_proj_answers"),
                                   ("fASP-s", Solver.FASP_SRC, "fASP_src_answers")):
            if a[col] and cpu_time(cpu[i][solver.value]) is not None:
                solved[label][i] = (a["Set"], fp, int(a[col]))
    # the plot shows the models with at least one fixed point (log scale)
    points = {label: [x for x in d.values() if x[1] > 0] for label, d in solved.items()}

    fig, ax = plt.subplots(figsize=(6.0, 4.4))
    s, p = points["fASP-s"], points["fASP-proj"]
    ax.scatter([x[1] for x in s], [x[2] for x in s], s=22, marker="s", facecolor="none", edgecolor=COLORS[1],
               lw=1.1, label=f"fASP-s ({len(s)})", zorder=3)
    ax.scatter([x[1] for x in p], [x[2] for x in p], s=18, marker="D", color=COLORS[3], edgecolor="#7a5200",
               lw=0.6, label=f"fASP-proj ({len(p)})", zorder=4)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.plot([1, 1e74], [1, 1e74], color=INK2, lw=0.8, ls="--", zorder=2)
    ax.text(3e7, 2e6, "answer sets = fixed points", color=INK2, fontsize=8)
    ax.set_xlim(0.7, 3e74)
    ax.set_ylim(0.7, 1e7)
    ax.set_xlabel("Fixed points")
    ax.set_ylabel("Answer sets enumerated by clingo")
    ax.legend(loc="lower right")
    save(fig, out, "answers_vs_fps", png)

    # the numbers quoted in the report: all solved models, those without fixed points included
    summary = {}
    for label, d in solved.items():
        for set_name in ("BBM", "Selected"):
            ps = [(fp, n) for st, fp, n in d.values() if st == set_name]
            ratios = [n / fp for fp, n in ps if fp > 0]
            if ps:
                summary[f"{label}, {set_name}"] = (
                    f"{len(ps)} solved models ({len(ps) - len(ratios)} without fixed points, not plotted): "
                    f"answers = fixed points on {sum(n == fp for fp, n in ps)}, fewer on "
                    f"{sum(n < fp for fp, n in ps)}, more on {sum(n > fp for fp, n in ps)}; median "
                    f"answers/fixed points {statistics.median(ratios):.2g}")
    both = [(solved["fASP-proj"][i][2], solved["fASP-s"][i][2]) for i in solved["fASP-proj"] if i in solved["fASP-s"]]
    summary["fASP-proj against fASP-s"] = (
        f"{len(both)} models solved by both (BBM + Selected): fewer answers on "
        f"{sum(p < s for p, s in both)}, as many on {sum(p == s for p, s in both)}, more on "
        f"{sum(p > s for p, s in both)}")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description="Figures of the Phase 2 report besides the cactus plots, drawn from CSV tables.")
    ap.add_argument("--results", type=Path, default=Path(RESULTS_DIRNAME),
                    help="directory with the tables, also the output directory (default: results)")
    ap.add_argument("--reduction-csv", type=Path, default=Path("../reduction.csv"),
                    help="bn_reduce.py statistics (default: ../reduction.csv)")
    ap.add_argument("--png", action="store_true", help="also write .png files")
    args = ap.parse_args(argv)

    if args.reduction_csv.exists():
        for set_name, left in reduction_size(args.reduction_csv, args.results, args.png).items():
            print(f"  {set_name}: non-source nodes left " + ", ".join(f"{v} {p:.1f}%" for v, p in left.items()))
    else:
        print(f"skipping reduction_size: {args.reduction_csv} not found (run bn_reduce.py)")

    needed = ["answers.csv", "cpu.csv", "cpu_fasp.csv", "fixed_points.csv", "fixed_points_fasp.csv"]
    missing = [n for n in needed if not (args.results / n).exists()]
    if missing:
        print(f"skipping answers_vs_fps: {', '.join(missing)} not found in {args.results} (run fps_and_cpu.py)")
    else:
        for name, text in answers_vs_fps(args.results, args.results, args.png).items():
            print(f"  {name}: {text}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
