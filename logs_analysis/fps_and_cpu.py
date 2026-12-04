"""Tables of fixed points and CPU times of all solvers, read from the logs in LOGS_DIR
(default ../logs) and written to results/:

    fixed_points.csv, cpu.csv            BBM (230)
    fixed_points_fasp.csv, cpu_fasp.csv  pseudo-random + Selected (413)
    cpu_selected.csv                     Selected (13)
    fixed_points_adf.csv, cpu_adf.csv    ADF (benchmarks/ADF/ICCMA2019/bnet minus exclude.txt)

One row per instance, one column per solver. A fixed-point cell is the count, with * when
the run finished, and empty when no count was found. A CPU cell is the CPU time in seconds
of a finished run, or why the run did not finish (TIMEOUT, OUT_OF_MEMORY, OVERFLOW, ERROR,
NOT_RUN = no log yet). A pseudo-random run without a log is recorded as OUT_OF_MEMORY (see
MISSING_RANDOM_LOG_IS_OUT_OF_MEMORY in log_parser.py). merge_pfvs_into_results.py and
merge_reduced_into_results.py add columns to these tables, and cactus_plots.py draws the
cactus plots from them.
"""
from __future__ import annotations

import csv

from common import (ADF_DIR, ADF_INSTANCE_IDS, BBM_INSTANCE_IDS, FASP_INSTANCE_IDS,
                    RESULTS_DIRNAME, SELECTED_INSTANCE_IDS, Solver, format_time)
from log_parser import Result, parse_adf_instances, parse_bbm_instances, parse_fasp_instances


def write_fixed_points(name: str, ids, res_all: dict[str, dict[Solver, Result]]) -> None:
    with open(f"{RESULTS_DIRNAME}/{name}", "w") as f:
        writer = csv.DictWriter(f, ["Instance"] + [e.value for e in Solver])
        writer.writeheader()

        for id_ in ids:
            r: dict[str, str] = {"Instance": id_}
            for solver in Solver:
                if solver not in res_all[id_]:
                    r[solver.value] = "-"
                    continue

                res = res_all[id_][solver]
                if res.num_fixed_points is None:
                    r[solver.value] = ""
                else:
                    s = str(res.num_fixed_points)
                    if res.cpu is not None:
                        s += "*"
                    r[solver.value] = s

            writer.writerow(r)


def write_cpu(name: str, ids, res_all: dict[str, dict[Solver, Result]]) -> None:
    with open(f"{RESULTS_DIRNAME}/{name}", "w") as f:
        writer = csv.DictWriter(f, ["Instance"] + [e.value for e in Solver])
        writer.writeheader()

        for id_ in ids:
            r = {"Instance": id_}
            for solver in Solver:
                if solver not in res_all[id_]:
                    r[solver.value] = ""
                    continue

                res = res_all[id_][solver]
                if res.cpu is None:
                    assert res.abort_type is not None
                    r[solver.value] = res.abort_type.value
                else:
                    r[solver.value] = format_time(res.cpu)

            writer.writerow(r)


# BBM
res_all = parse_bbm_instances()
write_fixed_points("fixed_points.csv", BBM_INSTANCE_IDS, res_all)
write_cpu("cpu.csv", BBM_INSTANCE_IDS, res_all)

# fASP benchmark: pseudo-random + Selected
res_all = parse_fasp_instances()
write_fixed_points("fixed_points_fasp.csv", sorted(FASP_INSTANCE_IDS), res_all)
write_cpu("cpu_fasp.csv", sorted(FASP_INSTANCE_IDS), res_all)
write_cpu("cpu_selected.csv", sorted(SELECTED_INSTANCE_IDS), res_all)

# ADF
if ADF_INSTANCE_IDS:
    res_all = parse_adf_instances()
    write_fixed_points("fixed_points_adf.csv", ADF_INSTANCE_IDS, res_all)
    write_cpu("cpu_adf.csv", ADF_INSTANCE_IDS, res_all)
else:
    print(f"no ADF networks in {ADF_DIR / 'bnet'} (run python3 ADF/adf_to_bnet.py): "
          "fixed_points_adf.csv and cpu_adf.csv not written")

print(f"results written to {RESULTS_DIRNAME}/")
