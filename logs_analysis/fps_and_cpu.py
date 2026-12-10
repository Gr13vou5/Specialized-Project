from __future__ import annotations

import csv

from common import (ADF_DIR, ADF_INSTANCE_IDS, BBM_INSTANCE_IDS, FASP_INSTANCE_IDS,
                    RESULTS_DIRNAME, SELECTED_INSTANCE_IDS, Solver, format_time)
from log_parser import (ANSWER_COLUMNS, Result, parse_adf_instances, parse_answer_counts,
                        parse_bbm_instances, parse_fasp_instances)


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

# answer sets of fASP-proj and fASP-s
answers = parse_answer_counts()
with open(f"{RESULTS_DIRNAME}/answers.csv", "w") as f:
    writer = csv.DictWriter(f, ["Instance", "Set"] + list(ANSWER_COLUMNS))
    writer.writeheader()
    for id_ in BBM_INSTANCE_IDS:
        writer.writerow({"Instance": id_, "Set": "BBM", **answers[id_]})
    for id_ in sorted(FASP_INSTANCE_IDS):
        writer.writerow({"Instance": id_, "Set": "Selected" if id_ in SELECTED_INSTANCE_IDS else "Random",
                         **answers[id_]})

# ADF
if ADF_INSTANCE_IDS:
    res_all = parse_adf_instances()
    write_fixed_points("fixed_points_adf.csv", ADF_INSTANCE_IDS, res_all)
    write_cpu("cpu_adf.csv", ADF_INSTANCE_IDS, res_all)
else:
    print(f"no ADF networks in {ADF_DIR / 'bnet'} (run python3 ADF/adf_to_bnet.py): "
          "fixed_points_adf.csv and cpu_adf.csv not written")

print(f"results written to {RESULTS_DIRNAME}/")
