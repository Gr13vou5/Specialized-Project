"""Add the results of reduced networks (run_benchmarks.py --reduced) to the tables in results/ as
extra columns <solver>_<variant>, e.g. fASP_src_D2 next to fASP_src.

* A column is added for each solver that has logs under ../logs_reduced/<variant>/.
* A CPU time includes the reduction time of the network (reduction.csv, column
  time_<variant>); a run whose total passes the 1800 s limit counts as a timeout.
* A run without a log yet is NOT_RUN (on a pseudo-random network: OUT_OF_MEMORY, see
  log_parser.py): run the script again when more logs come in, it replaces its earlier
  columns and leaves the others (PFVS included) as they are.

fps_and_cpu.py rewrites the tables without these columns: after it (and
merge_pfvs_into_results.py), run this script again.

usage: python3 merge_reduced_into_results.py D2 [E M ...]
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import io
import sys
from pathlib import Path

from common import BBM_INSTANCE_IDS, FASP_INSTANCE_IDS, RESULTS_DIRNAME, Solver, format_time
from log_parser import (TIMEOUT_SEC, AbortType, Result, parse_bbm_instances,
                        parse_fasp_instances)

RESULTS_DIR = Path(RESULTS_DIRNAME)
SOLVER_DIRS = {Solver.FASP_CONJ: "fasp_conj", Solver.FASP_SRC: "fasp_src", Solver.HYBRID_BMSA: "hybrid_bmsa"}
# table: (BBM or fASP instances, CPU times or fixed points)
TABLES = {
    "cpu.csv": ("bbm", True),
    "fixed_points.csv": ("bbm", False),
    "cpu_fasp.csv": ("fasp", True),
    "fixed_points_fasp.csv": ("fasp", False),
    "cpu_selected.csv": ("fasp", True),  # regen_solved_csv.py reads it with the columns of cpu.csv
}


def reduction_times(path: Path, variant: str) -> dict[str, float]:
    col = f"time_{variant}"
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    if rows and col not in rows[0]:
        sys.exit(f"{path} has no column {col}: run bn_reduce.py with this version first")
    return {r["model"]: float(r[col]) for r in rows if r[col]}


def add_reduction_time(results: dict[str, dict[Solver, Result]], times: dict[str, float], model) -> list[str]:
    """Add the reduction time to the CPU time of every solved run; the models without one."""
    missing = []
    for id_, d in results.items():
        t = times.get(model(id_))
        if t is None:
            missing.append(model(id_))
            continue
        for solver, res in d.items():
            if res.cpu is not None:
                if res.cpu + t > TIMEOUT_SEC:
                    d[solver] = Result(abort_type=AbortType.TIMEOUT)
                else:
                    res.cpu += t
    return missing


def cell(res: Result | None, is_cpu: bool) -> str:
    """The same formats as fps_and_cpu.py."""
    if res is None:
        return ""
    if is_cpu:
        return format_time(res.cpu) if res.cpu is not None else res.abort_type.value
    if res.num_fixed_points is None:
        return ""
    return f"{res.num_fixed_points}*" if res.cpu is not None else str(res.num_fixed_points)


def update_table(path: Path, columns: dict[str, dict[str, Result]], is_cpu: bool) -> None:
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)
    fieldnames += [c for c in columns if c not in fieldnames]
    for row in rows:
        for col, results in columns.items():
            row[col] = cell(results.get(row["Instance"]), is_cpu)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("variants", nargs="+", help="bn_reduce.py variants, e.g. D2 E M")
    ap.add_argument("--logs", type=Path, default=Path("../logs_reduced"),
                    help="logs of run_benchmarks.py --reduced (default: ../logs_reduced)")
    ap.add_argument("--reduction-csv", type=Path, default=Path("../reduction.csv"),
                    help="bn_reduce.py statistics with the reduction times (default: ../reduction.csv)")
    ap.add_argument("--no-reduction-time", action="store_true", help="leave the reduction time out of the CPU times")
    args = ap.parse_args()

    # column name -> instance -> result, per kind of instances
    columns: dict[str, dict[str, dict[str, Result]]] = {"bbm": {}, "fasp": {}}
    for variant in args.variants:
        logs = args.logs / variant
        solvers = [s for s, d in SOLVER_DIRS.items() if (logs / d).is_dir()]
        if not solvers:
            sys.exit(f"no logs under {logs}")
        with contextlib.redirect_stdout(io.StringIO()):  # the parser prints every instance id
            parsed = {"bbm": parse_bbm_instances(str(logs)), "fasp": parse_fasp_instances(str(logs))}
        if not args.no_reduction_time:
            times = reduction_times(args.reduction_csv, variant)
            missing = (add_reduction_time(parsed["bbm"], times, lambda i: f"model_{i}")
                       + add_reduction_time(parsed["fasp"], times, lambda i: i))
            if missing:
                print(f"warning: {len(missing)} models have no time_{variant} in {args.reduction_csv} "
                      f"(e.g. {missing[0]}); their CPU times leave the reduction out", file=sys.stderr)
        for kind, results in parsed.items():
            for s in solvers:
                columns[kind][f"{s.value}_{variant}"] = {i: d[s] for i, d in results.items()}
        for s in solvers:
            counts = {}
            for kind, ids in (("BBM", BBM_INSTANCE_IDS), ("Random + Selected", FASP_INSTANCE_IDS)):
                res = [parsed["bbm" if kind == "BBM" else "fasp"][i][s] for i in ids]
                counts[kind] = (sum(r.cpu is not None for r in res),
                                sum(r.abort_type == AbortType.NOT_RUN for r in res), len(res))
            print(f"{s.value}_{variant}: " + "; ".join(
                f"{k} {solved} solved, {not_run} of {n} not run yet" for k, (solved, not_run, n) in counts.items()))

    for name, (kind, is_cpu) in TABLES.items():
        update_table(RESULTS_DIR / name, columns[kind], is_cpu)
    print(f"added {', '.join(columns['bbm'])} to {', '.join(TABLES)} in {RESULTS_DIR}/")


if __name__ == "__main__":
    main()