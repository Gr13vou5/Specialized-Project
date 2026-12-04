from __future__ import annotations

import os
from enum import Enum, unique
from pathlib import Path

LOGS_DIR = os.environ.get("LOGS_DIR", "../logs")
RESULTS_DIRNAME = "results"


BBM_INSTANCE_IDS = tuple(f"{i:03d}" for i in range(1, 231))


os.makedirs(RESULTS_DIRNAME, exist_ok=True)


def get_fasp_instance_ids() -> set[str]:
    with open("fasp_instance_ids.txt", "r") as f:
        ids = set(map(str.strip, f.read().strip().split("\n")))
    assert len(ids) == 413
    return ids


def get_selected_instance_ids() -> set[str]:
    with open("selected_instance_ids.txt", "r") as f:
        ids = set(map(str.strip, f.read().strip().split("\n")))
    assert len(ids) == 13
    return ids


FASP_INSTANCE_IDS = tuple(sorted(get_fasp_instance_ids()))
SELECTED_INSTANCE_IDS = tuple(sorted(get_selected_instance_ids()))
PSEUDO_RANDOM_INSTANCE_IDS = tuple(filter(lambda x: x not in SELECTED_INSTANCE_IDS, FASP_INSTANCE_IDS))

ADF_DIR = Path(__file__).resolve().parent.parent / "benchmarks" / "ADF" / "ICCMA2019"


def get_adf_instance_ids() -> tuple[str, ...]:
    """The ADF networks of the benchmark: the .bnet files written by ADF/adf_to_bnet.py,
    minus the instances listed in exclude.txt (the same set as run_benchmarks.py)."""
    excluded = set()
    exclude = ADF_DIR / "exclude.txt"
    if exclude.exists():
        for line in exclude.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                excluded.add(line.removesuffix(".adf"))
    return tuple(sorted(p.stem for p in (ADF_DIR / "bnet").glob("*.bnet") if p.stem not in excluded))


ADF_INSTANCE_IDS = get_adf_instance_ids()


@unique
class Solver(Enum):
    FASP_CONJ = "fASP_conj"   
    FASP_SRC = "fASP_src"      
    HYBRID_BMSA = "Hybrid_BMSA"  
    FASP_PROJ = "fASP_proj"


def format_time(t: float) -> str:
    return f"{t:.2f}"
