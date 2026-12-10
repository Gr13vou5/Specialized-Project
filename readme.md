# Specialized Project

Code, benchmarks and logs of the CO4029 Specialized Project *Efficient
enumeration of fixed points in Boolean networks*: fASP-c, fASP-s, H.E. and
fASP-proj on the BBM, Selected, pseudo-random and ADF benchmark sets, on the
original networks and on networks reduced by `bn_reduce.py`.

## Directory Structure

```text
.
├── ADF
│   └── adf_to_bnet.py            ICCMA 2019 ADF instances -> .bnet networks
├── benchmarks
│   ├── ADF/ICCMA2019
│   │   ├── adf                   the 276 ICCMA 2019 instances (.adf, .adf.arg)
│   │   ├── bnet                  the 204 networks written by adf_to_bnet.py
│   │   ├── exclude.txt           the 72 instances left out
│   │   └── SHA256SUMS            checksums of bnet/
│   ├── biodivine-boolean-models
│   │   └── models                BBM models (H.E. reads their model.sbml)
│   ├── fASP/dataset
│   │   ├── BBM                   230 networks
│   │   ├── Random                400 pseudo-random networks
│   │   └── Selected              13 selected models
│   └── reduced
│       └── <C|L|S|D2|K2|K4|K6>
│           └── <BBM|Random|Selected>   reduced networks written by bn_reduce.py
│                                       (BBM of D2/K2/K4/K6: also .sbml for H.E.)
├── build
│   ├── docker
│   │   ├── fasp                  image "fasp" (fASP-c, fASP-s)
│   │   └── proposed              image "bsaf" (H.E.)
│   └── proposed_src              source of H.E.
├── fASP_proj
│   ├── fasp_proj.py              fASP-proj (fASP-c with projected enumeration)
│   └── Dockerfile                image "fasp-proj", built on "fasp"
├── logs                          logs of the original SAC4BN runs (.log.7z)
├── logs_rerun                    logs of run_benchmarks.py on the original networks
│   └── <fasp_conj|fasp_src|hybrid_bmsa|fasp_proj>/<bbm|fasp|adf>
├── logs_reduced                  logs of run_benchmarks.py on the reduced networks
│   └── <D2|K2|K4|K6>/<fasp_conj|fasp_src|hybrid_bmsa>/<bbm|fasp>
├── logs_analysis
│   ├── common.py                 instance lists and solver names
│   ├── log_parser.py             reads the logs
│   ├── fps_and_cpu.py            logs -> fixed-point, CPU-time and answer tables
│   ├── merge_pfvs_into_results.py      adds the PFVS columns
│   ├── merge_reduced_into_results.py   adds the columns of the reduced networks
│   ├── regen_dat.py              tables -> .dat files for gnuplot
│   ├── regen_solved_csv.py       tables -> solved-instance tables
│   ├── num_solved.py             solved-instance tables from the logs (without PFVS and reduced columns)
│   ├── cactus_plots.py           tables -> cactus plots of the report
│   ├── figures.py                tables -> reduction_size.pdf, answers_vs_fps.pdf
│   ├── cactus_*_log.plt          gnuplot cactus plots (Phase 1)
│   ├── fasp_instance_ids.txt
│   ├── selected_instance_ids.txt
│   └── results                   all tables and plots
├── PFVS                          PFVS tool and its Phase 1 results (not rerun)
├── bn_reduce.py                  fixed-point-preserving reductions (C, L, S, D2, K2, K4, K6)
├── bnet_to_sbml.py               SBML copies of reduced BBM networks, for H.E.
├── reduction.csv                 reduction statistics and times, one row per network
├── run_benchmarks.py             runs the solvers in Docker and writes the logs
├── LICENSE
└── readme.md
```

## Reproducing the Results

Every output of the steps below is already in the repository, so each step can
be run on its own. All commands start from the root of the repository unless
they `cd` elsewhere.

Requirements: Linux or WSL 2 (Ubuntu), Docker (on Windows: Docker Desktop with
WSL integration), Python 3 and matplotlib. `bnet_to_sbml.py` also needs `pip install biodivine_aeon`.

### 1. Build the Docker images

```sh
cd build/docker/fasp && ./build.sh          # image fasp (fASP-c, fASP-s)
cd ../proposed && ./build.sh                # image bsaf (H.E.)
cd ../../.. && docker build -t fasp-proj fASP_proj
```

### 2. Prepare the benchmarks

Translate the ICCMA 2019 ADF instances into Boolean networks (about 1.5
minutes). The 204 networks are written to `benchmarks/ADF/ICCMA2019/bnet/` and
the 72 instances whose XOR formulas are too large to expand are listed in
`exclude.txt`. The translation is deterministic, which the checksums confirm:

```sh
python3 ADF/adf_to_bnet.py
(cd benchmarks/ADF/ICCMA2019/bnet && sha256sum -c ../SHA256SUMS)
```

Reduce the BBM, Selected and pseudo-random networks with all seven variants.
This writes `benchmarks/reduced/<variant>/<set>/` and one row per network to
`reduction.csv` (rows of a network are replaced when it is reduced again):

```sh
python3 bn_reduce.py reduction.csv benchmarks/fASP/dataset/BBM/*.bnet --set BBM
python3 bn_reduce.py reduction.csv benchmarks/fASP/dataset/Selected/*.bnet --set Selected
python3 bn_reduce.py reduction.csv benchmarks/fASP/dataset/Random/*.bnet --set Random
```

H.E. reads SBML on BBM, so write an SBML copy of the reduced BBM networks:

```sh
python3 bnet_to_sbml.py benchmarks/reduced/D2/BBM benchmarks/reduced/K2/BBM \
    benchmarks/reduced/K4/BBM benchmarks/reduced/K6/BBM
```

### 3. Run the solvers

`run_benchmarks.py` runs each solver in its Docker image under GNU time, with a
CPU limit of 1800 s per process and a memory limit without swap. Every log
records the machine, the date and the limits. A quick test (about a minute):

```sh
python3 run_benchmarks.py --sets selected --limit 2
```

All four solvers on the original networks of the four sets (logs in
`logs_rerun/`; the ADF instances in `exclude.txt` are skipped):

```sh
python3 run_benchmarks.py --tools fasp_c fasp_s he fasp_p --sets bbm selected random adf
```

fASP-c, fASP-s and H.E. on the reduced networks (logs in
`logs_reduced/<variant>/`):

```sh
python3 run_benchmarks.py --reduced D2 K2 K4 K6 --tools fasp_c fasp_s he --sets bbm selected random
```

| Option | Meaning |
| --- | --- |
| `--sets bbm selected random adf` | benchmark sets (default: `bbm selected random`) |
| `--tools fasp_c fasp_s he fasp_p` | solvers (default: all) |
| `--reduced D2 K2 K4 K6` | run the reduced networks of these variants (not with `adf`) |
| `--time-limit 1800` | CPU seconds per process |
| `--memory 12g` | memory per run (default: 80% of Docker's memory) |
| `--heap 10g` | Java heap of H.E. (default: memory minus 2 GB) |
| `-j 2` | runs in parallel (default 1; timings are less comparable with more) |
| `--only 'model_00*'`, `--limit 5` | run a subset |
| `--force` | redo runs that already have a log |
| `--dry-run` | print the Docker commands only |

- **Resuming.** Finished runs are never repeated: after an interruption, run
  the same command again to continue.
- **Duration.** Most pseudo-random networks run until the time limit, so that
  set alone takes days. Run `--sets bbm selected adf` first to get the main
  results sooner.
- **Memory on Windows.** WSL gives Docker half of the RAM by default. To give
  it more, write `[wsl2]` and `memory=14GB` on two lines in
  `C:\Users\<you>\.wslconfig`, run `wsl --shutdown` and restart Docker Desktop.
- **WSL.** Runs from the Linux file system (e.g. `~/Specialized-Project`) are
  much faster than from `/mnt/c/...`.

A single network can also be solved by hand (`<DIR>` holds the input file):

```sh
docker run -t --rm -v <DIR>:/benchmark fasp <FILE>.bnet -c              # fASP-c
docker run -t --rm -v <DIR>:/benchmark fasp <FILE>.bnet -c -e source    # fASP-s
docker run -t --rm -v <DIR>:/benchmark bsaf /app/solve-bmsa.sh 10g 1g h3 <FILE>.sbml   # H.E.
docker run --rm -v "$PWD":/benchmark fasp-proj benchmarks/fASP/dataset/BBM/model_219.bnet   # fASP-proj
```

The last line printed by fASP-proj is the number of fixed points; `--list`
prints the fixed points themselves and `-m N` stops after `N` of them.

### 4. Analyse the logs

`fps_and_cpu.py` and `merge_reduced_into_results.py` read the logs; the
other scripts read only the tables in `logs_analysis/results/`.

```sh
cd logs_analysis
export LOGS_DIR=../logs_rerun
python3 fps_and_cpu.py
python3 merge_pfvs_into_results.py
python3 merge_reduced_into_results.py D2 K2 K4 K6
python3 regen_dat.py
python3 regen_solved_csv.py
```

| Command | Writes to `results/` |
| --- | --- |
| `fps_and_cpu.py` | `fixed_points.csv` and `cpu.csv` (BBM), `fixed_points_fasp.csv` and `cpu_fasp.csv` (pseudo-random and Selected), `cpu_selected.csv`, `fixed_points_adf.csv` and `cpu_adf.csv` (ADF), `answers.csv` (answer sets of fASP-proj and fASP-s, and the projection set size and set-up time of fASP-proj) |
| `merge_pfvs_into_results.py` | adds the PFVS column, from the Phase 1 tables `pfvs_<set>_results.csv` |
| `merge_reduced_into_results.py` | adds the columns `<solver>_<variant>` of the reduced networks; their CPU times include the reduction time from `../reduction.csv` |
| `regen_dat.py`, `cat` | `time_*_for_cactus.dat` |
| `regen_solved_csv.py` | `solved_per_set.csv`, `solved_per_fps_range.csv`, `solved_per_vars_range.csv` |

`fps_and_cpu.py` rewrites the tables without the PFVS and reduced columns, so
the commands after it must be run again whenever it is. In the CPU-time tables
a solved run shows its CPU time in seconds, and a fixed-point cell is filled
only when the run finished. Otherwise the CPU-time cell holds:

| Label | Meaning |
| --- | --- |
| `TIMEOUT` | CPU time limit reached |
| `OUT_OF_MEMORY` | killed by the memory limit, or Java `OutOfMemoryError`; also every pseudo-random run that has no log |
| `OVERFLOW` | H.E. only: the count overflowed and is only a lower bound |
| `ERROR` | any other failure |
| `REFUSED` | PFVS only: positive feedback vertex set larger than 30 |
| `NOT_RUN` | no log for this run |

### 5. Draw the figures

From `logs_analysis/`, after Step 4:

```sh
python3 cactus_plots.py
python3 figures.py
```

| File in `results/` | Content |
| --- | --- |
| `cactus_bbm.pdf` | BBM (230), original networks |
| `cactus_selected.pdf` | Selected (13), original networks |
| `cactus_random.pdf` | pseudo-random (400), original networks |
| `cactus_all.pdf` | BBM, pseudo-random and Selected (643), original networks |
| `cactus_reduced.pdf` | fASP-c, fASP-s and H.E. on the original and the D2/K2/K4/K6 networks (BBM and Selected) |
| `cactus_adf.pdf` | ADF (204), original networks |
| `reduction_size.pdf` | share of the non-source nodes that each reduction variant leaves, per set |
| `answers_vs_fps.pdf` | answer sets enumerated by clingo against the number of fixed points, for fASP-proj and fASP-s |

`--png` also writes PNG copies. Both scripts print the numbers behind their
figures. `cactus_plots.py` ends with the number of solved instances, which
should read:

| Set | fASP-c | fASP-s | H.E. | fASP-proj |
| --- | ---: | ---: | ---: | ---: |
| BBM (230) | 186 | 213 | 214 | 227 |
| Selected (13) | 6 | 7 | 6 | 11 |
| Pseudo-random (400) | 15 | 15 | 15 | 0 |
| ADF (204) | 196 | 196 | 185 | 169 |

The gnuplot scripts draw the Phase 1 cactus plots (`.eps`) from the `.dat`
files of Step 4:

```sh
gnuplot cactus_log.plt
gnuplot cactus_random_log.plt
gnuplot cactus_selected_log.plt
gnuplot cactus_all_log.plt
```
