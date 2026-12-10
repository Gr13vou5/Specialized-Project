from __future__ import annotations

import glob
import re
import sys
from dataclasses import dataclass
from enum import Enum, unique
from typing import Optional
from pathlib import Path

from common import (ADF_INSTANCE_IDS, BBM_INSTANCE_IDS, FASP_INSTANCE_IDS, LOGS_DIR,
                    PSEUDO_RANDOM_INSTANCE_IDS, Solver)

TIMEOUT_SEC = 1800
TIMEOUT_SEC_MARGIN = 3
MEMORY_THRESHOLD = 6 * 10**7


fixed_points_patterns = {
    "aeon": re.compile(r"Found (\d+) fixed points"),
    "fasp": re.compile(r"^(\d+)", flags=re.MULTILINE),
    "bmsa": re.compile(r"SAT \(full\)\s*:\s*(\d+)"),
    "pyboolnet": re.compile(r"Found (\d+) steady states"),
    "mc": re.compile(r"exact arb int (\d+)"),
}


@unique
class AbortType(Enum):
    TIMEOUT = "TIMEOUT"
    OUT_OF_MEMORY = "OUT_OF_MEMORY"
    UNKNOWN_ERROR = "ERROR"
    NOT_RUN = "NOT_RUN"
    OVERFLOW = "OVERFLOW"


@dataclass
class Result:
    num_fixed_points: Optional[int] = None
    cpu: Optional[float] = None
    abort_type: Optional[AbortType] = None


def parse_time_command_output(output: str) -> tuple[float, int]:
    user_time_m = re.search(r"^\s+User time \(seconds\): (\d+\.\d+)", output, flags=re.MULTILINE)
    sys_time_m = re.search(r"^\s+System time \(seconds\): (\d+\.\d+)", output, flags=re.MULTILINE)
    assert user_time_m and sys_time_m
    cpu = sum(map(lambda x: float(x.group(1)), (user_time_m, sys_time_m)))

    mem_m = re.search(r"^\s+Maximum resident set size \(kbytes\): (\d+)", output, flags=re.MULTILINE)
    assert mem_m
    mem = int(mem_m.group(1))

    return cpu, mem


def time_limit(content: str) -> int:
    """CPU limit of the run: recorded by run_benchmarks.py, else the 30 minutes of the original runs."""
    m = re.search(r"^# Limits: cpu_time_s=(\d+)", content, flags=re.MULTILINE)
    return int(m.group(1)) if m else TIMEOUT_SEC


def memory_threshold(content: str) -> float:
    m = re.search(r"^# Limits: .*memory_kb=(\d+)", content, flags=re.MULTILINE)
    return 0.75 * int(m.group(1)) if m else MEMORY_THRESHOLD


def killed_by_memory_limit(content: str) -> bool:
    """SIGKILL in a run_benchmarks.py run that the wall-clock watchdog did not cause: Docker's
    memory limit. It kills the whole run ("Command terminated by signal 9") or only the clingo
    child of fASP ("died with <Signals.SIGKILL: 9>") or of fASP-proj ("clingo stopped with exit
    code -9"). time -v reports only the largest process, so a solver made of several processes
    can be killed below memory_threshold. (A kill at the CPU limit is recognised as a timeout
    before this check.)"""
    killed = ("Command terminated by signal 9", "died with <Signals.SIGKILL: 9>", "clingo stopped with exit code -9")
    return (any(k in content for k in killed)
            and re.search(r"^# Limits: .*memory_kb=", content, flags=re.MULTILINE) is not None)


def parse_log_default(log_file: str, p: re.Pattern[str]) -> Result:
    with open(log_file, "r") as f:
        content_raw = f.read()

    res = Result()

    if "# Runner: wall-clock limit" in content_raw:
        return Result(abort_type=AbortType.TIMEOUT)
    if not re.search(r"^\s+User time \(seconds\):", content_raw, flags=re.MULTILINE):
        return Result(abort_type=AbortType.UNKNOWN_ERROR)  # no time -v report

    fixed_points_m = p.search(content_raw)
    cpu, mem = parse_time_command_output(content_raw)
    limit = time_limit(content_raw)
    if fixed_points_m and cpu <= limit:
        res.num_fixed_points = int(fixed_points_m.group(1))
        res.cpu = cpu
    elif cpu > limit - TIMEOUT_SEC_MARGIN:
        res.abort_type = AbortType.TIMEOUT
    elif (mem > memory_threshold(content_raw) or "OutOfMemoryError" in content_raw
          or killed_by_memory_limit(content_raw)):
        res.abort_type = AbortType.OUT_OF_MEMORY
    else:
        res.abort_type = AbortType.UNKNOWN_ERROR

    return res


def find_log(pattern: str) -> Optional[str]:
    hits = sorted(glob.glob(pattern, recursive=True))
    return hits[0] if hits else None


def parse_pyboolnet_log(log_file: str) -> Result:
    with open(log_file, "r") as f:
        content_raw = f.read()

    res = Result()

    fixed_points_m = fixed_points_patterns["pyboolnet"].search(content_raw)
    cpu, mem = parse_time_command_output(content_raw)
    if cpu > TIMEOUT_SEC - TIMEOUT_SEC_MARGIN:
        res.abort_type = AbortType.TIMEOUT
    elif fixed_points_m:
        res.num_fixed_points = int(fixed_points_m.group(1))
        res.cpu = cpu
    elif mem > MEMORY_THRESHOLD:
        res.abort_type = AbortType.OUT_OF_MEMORY
    else:
        res.abort_type = AbortType.UNKNOWN_ERROR

    return res


def parse_saf_logs(biolqm_log_file: str, log_file: Optional[str]) -> Result:
    with open(biolqm_log_file, "r") as f:
        content_raw = f.read()

    if "javax.xml.stream.XMLStreamException" in content_raw or "java.lang.NegativeArraySizeException" in content_raw:
        assert log_file is None
        return Result(abort_type=AbortType.UNKNOWN_ERROR)

    biolqm_cpu, _ = parse_time_command_output(content_raw)

    if biolqm_cpu > TIMEOUT_SEC - TIMEOUT_SEC_MARGIN:
        return Result(abort_type=AbortType.TIMEOUT)

    assert "+ exit_status=0" in content_raw and log_file is not None

    with open(log_file, "r") as f:
        content_raw = f.read()

    res = parse_log_default(log_file, fixed_points_patterns["bmsa"])
    if res.cpu is not None:
        cpu = biolqm_cpu + res.cpu
        if cpu > TIMEOUT_SEC:
            res = Result(abort_type=AbortType.TIMEOUT)
        else:
            res.cpu = cpu

    return res


def parse_saf_sstd_logs(biolqm_log_file: str, log_file: Optional[str]) -> Result:
    with open(biolqm_log_file, "r") as f:
        content_raw = f.read()

    if "javax.xml.stream.XMLStreamException" in content_raw or "java.lang.NegativeArraySizeException" in content_raw:
        assert log_file is None
        return Result(abort_type=AbortType.UNKNOWN_ERROR)

    biolqm_cpu, _ = parse_time_command_output(content_raw)

    if biolqm_cpu > TIMEOUT_SEC - TIMEOUT_SEC_MARGIN:
        return Result(abort_type=AbortType.TIMEOUT)

    assert "+ exit_status=0" in content_raw and log_file is not None

    with open(log_file, "r") as f:
        content_raw = f.read()

    res = parse_log_default(log_file, fixed_points_patterns["mc"])
    if res.cpu is not None:
        cpu = biolqm_cpu + res.cpu
        if cpu > TIMEOUT_SEC:
            res = Result(abort_type=AbortType.TIMEOUT)
        else:
            res.cpu = cpu

    return res


def bmsa_count(content: str, count: int) -> int:
    """bdd_minisat_all counts only the variables up to the highest index used in a clause,
    and returns 0 for a CNF without clauses; the variables it skips are unconstrained."""
    cnf = re.search(r"^p cnf (\d+) (\d+)", content, flags=re.MULTILINE)
    counted = re.search(r"^variables\s*:\s*(\d+)", content, flags=re.MULTILINE)
    if not cnf or not counted:
        return count
    n_vars, n_clauses = int(cnf.group(1)), int(cnf.group(2))
    if n_clauses == 0:
        return 2**n_vars
    return count * 2 ** (n_vars - int(counted.group(1)))


def parse_proposed_bmsa_log(log_file: str) -> Result:
    with open(log_file, "r") as f:
        content_raw = f.read()

    if re.search(r"^\s+User time \(seconds\):", content_raw, flags=re.MULTILINE):
        cpu, _ = parse_time_command_output(content_raw)
        if re.search(r"^s UNSATISFIABLE", content_raw, flags=re.MULTILINE) and cpu <= time_limit(content_raw):
            return Result(0, cpu)
    if re.search(r"SAT \(full\)\s*:\s*\d+\+", content_raw):
        return Result(abort_type=AbortType.OVERFLOW)

    res = parse_log_default(log_file, fixed_points_patterns["bmsa"])
    if res.num_fixed_points is not None:
        res.num_fixed_points = bmsa_count(content_raw, res.num_fixed_points)
    return res


if not glob.glob(f"{LOGS_DIR}/**/*.log", recursive=True):
    print(f"warning: no .log files under {LOGS_DIR}; every run will count as NOT_RUN "
          "(the original logs are .log.7z archives and must be extracted first)", file=sys.stderr)


def parse_or_not_run(pattern: str, parse, *args) -> Result:
    log_file = find_log(pattern)
    return parse(log_file, *args) if log_file else Result(abort_type=AbortType.NOT_RUN)


def parse_bbm_instances(logs_dir: Optional[str] = None) -> dict[str, dict[Solver, Result]]:
    """Results of the four solvers on the BBM models, from the logs in logs_dir (default: LOGS_DIR)."""
    logs = logs_dir or LOGS_DIR
    res_all: dict[str, dict[Solver, Result]] = dict()
    for id_ in BBM_INSTANCE_IDS:
        print(id_)
        d: dict[Solver, Result] = dict()

        # fASP
        d[Solver.FASP_CONJ] = parse_or_not_run(
            f"{logs}/fasp_conj/bbm/*{id_}*.log", parse_log_default, fixed_points_patterns["fasp"]
        )
        d[Solver.FASP_SRC] = parse_or_not_run(
            f"{logs}/fasp_src/bbm/*{id_}*.log", parse_log_default, fixed_points_patterns["fasp"]
        )

        # Proposed BMSA
        d[Solver.HYBRID_BMSA] = parse_or_not_run(f"{logs}/hybrid_bmsa/bbm/*id-{id_}*/*.log", parse_proposed_bmsa_log)

        # fASP-proj (its last line is the count, as with fASP -c)
        d[Solver.FASP_PROJ] = parse_or_not_run(
            f"{logs}/fasp_proj/bbm/*{id_}*.log", parse_log_default, fixed_points_patterns["fasp"]
        )

        res_all[id_] = d

    return res_all


# A run on a pseudo-random network that has no log is recorded as OUT_OF_MEMORY rather than
# NOT_RUN: these runs fail (in Phase 1, every tool solved only the same 15 of the 400 networks),
# and their logs are added later. Set to False to see them as NOT_RUN again.
MISSING_RANDOM_LOG_IS_OUT_OF_MEMORY = True
_PSEUDO_RANDOM = set(PSEUDO_RANDOM_INSTANCE_IDS)


def parse_fasp_instances(logs_dir: Optional[str] = None) -> dict[str, dict[Solver, Result]]:
    """Results of the four solvers on the pseudo-random and Selected networks (default: LOGS_DIR).
    A pseudo-random run without a log is OUT_OF_MEMORY (see MISSING_RANDOM_LOG_IS_OUT_OF_MEMORY)."""
    logs = logs_dir or LOGS_DIR
    res_all: dict[str, dict[Solver, Result]] = dict()
    missing_random = 0
    for id_ in FASP_INSTANCE_IDS:
        print(id_)
        d: dict[Solver, Result] = dict()

        # fASP
        d[Solver.FASP_CONJ] = parse_or_not_run(
            f"{logs}/fasp_conj/fasp/**/{id_}.bnet.log", parse_log_default, fixed_points_patterns["fasp"]
        )
        d[Solver.FASP_SRC] = parse_or_not_run(
            f"{logs}/fasp_src/fasp/**/{id_}.bnet.log", parse_log_default, fixed_points_patterns["fasp"]
        )

        # Proposed BMSA
        d[Solver.HYBRID_BMSA] = parse_or_not_run(
            f"{logs}/hybrid_bmsa/fasp/**/{id_}.bnet.log", parse_proposed_bmsa_log
        )

        # fASP-proj
        d[Solver.FASP_PROJ] = parse_or_not_run(
            f"{logs}/fasp_proj/fasp/**/{id_}.bnet.log", parse_log_default, fixed_points_patterns["fasp"]
        )

        if MISSING_RANDOM_LOG_IS_OUT_OF_MEMORY and id_ in _PSEUDO_RANDOM:
            for solver, res in d.items():
                if res.abort_type == AbortType.NOT_RUN:
                    d[solver] = Result(abort_type=AbortType.OUT_OF_MEMORY)
                    missing_random += 1

        res_all[id_] = d

    return res_all


def parse_adf_instances(logs_dir: Optional[str] = None) -> dict[str, dict[Solver, Result]]:
    """Results of the four solvers on the ADF networks (ADF_INSTANCE_IDS), from the logs that
    run_benchmarks.py writes to <logs>/<solver>/adf/<instance>.bnet.log (default: LOGS_DIR)."""
    logs = logs_dir or LOGS_DIR
    res_all: dict[str, dict[Solver, Result]] = dict()
    for id_ in ADF_INSTANCE_IDS:
        print(id_)
        res_all[id_] = {
            Solver.FASP_CONJ: parse_or_not_run(
                f"{logs}/fasp_conj/adf/{id_}.bnet.log", parse_log_default, fixed_points_patterns["fasp"]
            ),
            Solver.FASP_SRC: parse_or_not_run(
                f"{logs}/fasp_src/adf/{id_}.bnet.log", parse_log_default, fixed_points_patterns["fasp"]
            ),
            Solver.HYBRID_BMSA: parse_or_not_run(f"{logs}/hybrid_bmsa/adf/{id_}.bnet.log", parse_proposed_bmsa_log),
            Solver.FASP_PROJ: parse_or_not_run(
                f"{logs}/fasp_proj/adf/{id_}.bnet.log", parse_log_default, fixed_points_patterns["fasp"]
            ),
        }
    return res_all


answer_patterns = {
    # printed by fASP -e source and by fasp_proj.py when they finish with at least one fixed point
    "answers": re.compile(r"^# answer sets = (\d+)", flags=re.MULTILINE),
    # printed by fasp_proj.py after its set-up, also when clingo fails afterwards
    "projection": re.compile(
        r"^# nodes = (\d+), sources = (\d+), projected = (\d+), setup = ([\d.]+)s", flags=re.MULTILINE
    ),
}

ANSWER_COLUMNS = ("fASP_proj_nodes", "fASP_proj_sources", "fASP_proj_P", "fASP_proj_setup",
                  "fASP_proj_answers", "fASP_src_answers")


def parse_answer_counts(logs_dir: Optional[str] = None) -> dict[str, dict[str, str]]:
    """Answer sets enumerated by clingo, from the original runs on BBM (keys 001 ...) and on the
    pseudo-random and Selected networks: fASP-proj's network size, projection set |P|, set-up
    time and number of projected answers, and fASP-s's number of stable models. A value is
    empty when its line is not in the log (no log, a failed run, or no fixed point)."""
    logs = logs_dir or LOGS_DIR

    def read(pattern: str) -> str:
        log_file = find_log(pattern)
        if not log_file:
            return ""
        with open(log_file, "r", errors="replace") as f:
            return f.read()

    def grab(content: str, key: str) -> tuple[str, ...]:
        m = answer_patterns[key].search(content)
        return m.groups() if m else ("",) * answer_patterns[key].groups

    out: dict[str, dict[str, str]] = {}
    patterns = [(id_, f"{logs}/{{}}/bbm/*{id_}*.log") for id_ in BBM_INSTANCE_IDS]
    patterns += [(id_, f"{logs}/{{}}/fasp/**/{id_}.bnet.log") for id_ in FASP_INSTANCE_IDS]
    for id_, pattern in patterns:
        proj = read(pattern.format("fasp_proj"))
        values = grab(proj, "projection") + grab(proj, "answers") + grab(read(pattern.format("fasp_src")), "answers")
        out[id_] = dict(zip(ANSWER_COLUMNS, values))
    return out


def count_vars_bnet(path: Path) -> int:
    with open(path) as f:
        lines = [
            ln for ln in f
            if ln.strip() and not ln.strip().startswith("#")
        ]
    return len(lines) - 1


def parse_num_vars() -> dict[str, int]:
    num_vars: dict[str, int] = {}

    base = Path(__file__).resolve().parent.parent / "benchmarks" / "fASP" / "dataset"

    # BBM:
    bbm_dir = base / "BBM"
    for p in bbm_dir.glob("model_*.bnet"):
        inst = p.stem.replace("model_", "")
        num_vars[inst] = count_vars_bnet(p)

    # Random
    random_dir = base / "Random"
    for p in random_dir.glob("*.bnet"):
        inst = p.stem
        num_vars[inst] = count_vars_bnet(p)

    # Selected
    selected_dir = base / "Selected"
    for p in selected_dir.glob("*.bnet"):
        inst = p.stem
        num_vars[inst] = count_vars_bnet(p)

    return num_vars


def parse_num_fixed_points() -> dict[str, int]:
    num_fixed_points: dict[str, int] = {}

    def pick_fp(results: dict[Solver, Result]) -> Optional[int]:
        for solver in (
            Solver.HYBRID_BMSA,
            Solver.FASP_SRC,
            Solver.FASP_CONJ,
            Solver.FASP_PROJ,
        ):
            res = results.get(solver)
            if res and res.num_fixed_points is not None:
                return res.num_fixed_points
        return None

    # BBM 
    bbm_results = parse_bbm_instances()
    for id_, results in bbm_results.items():
        fp = pick_fp(results)
        if fp is None:
            fp = 10**30
        num_fixed_points[id_] = fp

    # fASP (Random + Selected)
    fasp_results = parse_fasp_instances()
    for id_, results in fasp_results.items():
        fp = pick_fp(results)
        if fp is None:
            fp = 10**30
        num_fixed_points[id_] = fp

    return num_fixed_points


