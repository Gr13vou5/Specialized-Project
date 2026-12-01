# fASP-proj: fASP-conj with projective enumeration

`fasp_proj.py` counts the fixed points of a Boolean network (`.bnet`) with the
ASP program of fASP-conj (Trinh, Benhamou & Soliman, CP 2023, §4.1), but has
clingo enumerate *projected* answer sets. It is an experimental prototype.

## Idea

In fASP-conj every stable model is exactly one fixed point (Prop. 5), so clingo
enumerates every fixed point and fASP keeps all of them (as JSON) before
counting. That is why fASP-conj runs out of memory on the BBM models with
millions of fixed points.

Switching on clingo's projection over the shown atoms (`--project`) changes
nothing for this program: the hidden `aux_k` atoms are determined by the `p`/`n`
atoms, so no two stable models agree on all shown atoms. Projection only helps
on a proper subset `P` of the nodes. With `#project p<v>/0.` for every `v` in
`P` and `--project=project`, clingo returns each distinct assignment of `P`
once, however many fixed points share it.

`P` is chosen so that no cycle is left outside `P` and the source nodes (a
source is a node with `f_v = v`; its self-loop does not count). Once the values
of `P` and of the sources are fixed, every other node follows by propagation.
For an answer `c` (the values of `P`), the fixed points it stands for
correspond one to one to the source assignments `s` with

    f*_v(c, s) = c_v   for every v in P,

where `f*_v` is `f_v` with its other inputs replaced by their own functions
(composed through the acyclic part). These are counted with BDDs over the
sources:

    #fixed points = sum over the answers c of  #{ s : f*_v(c, s) = c_v for every v in P }

The count is exact:

- every fixed point `x` has exactly one projection `x|P`, so the answers never
  overlap (unlike the maximal stable models of fASP-src, whose sets of fixed
  points can intersect and have to be merged);
- for a given answer, a fixed point is determined by its source values;
- a source assignment gives a fixed point if and only if the equations of `P`
  hold, because the other equations hold by construction.

The ASP program is fASP's own (`fASP.naive.write_naive_asp`, conj method), with
only its `#show` lines replaced and `#project` lines added.

## Projection set

`P` is a feedback vertex set of the network without the sources' self-loops:
removing it leaves no cycle. It is found greedily (self-loops first, then
repeatedly the node with the most in-edges times out-edges, and finally every
node that is not needed is dropped again), so it is small but not always
minimum. A smaller `P` gives clingo fewer answers to enumerate, while the nodes
outside it are folded into the BDDs instead.

The constraints `f*_v(c, s) = c_v` are split into groups that share no source.
Each group becomes one BDD with `P` ordered above the sources, so an answer costs
one restriction and one count per group, cached by the values of `P` the group
reads. A group whose BDD grows past 200,000 nodes is evaluated constraint by
constraint instead.

## Running it

It needs `clingo` on the `PATH` and the Python packages `fASP` (its parser and
encoding, with `networkx` and `pyeda`) and `dd` (BDDs):

```bash
pip install fASP dd
python3 fASP_proj/fasp_proj.py benchmarks/fASP/dataset/BBM/model_219.bnet
```

```text
# nodes = 84, sources = 39, projected = 4, setup = 0.02s
# answer sets = 6
# time = 0.12s
999587577856
```

The last line is the number of fixed points, as with `fASP -c`, so
`logs_analysis/log_parser.py` reads these logs with its fASP pattern.

With Docker, on top of the `fasp` image (`build/docker/fasp`):

```bash
docker build -t fasp-proj fASP_proj
docker run --rm -v "$PWD":/benchmark fasp-proj benchmarks/fASP/dataset/BBM/model_219.bnet
```

Options: `-t SECONDS` (clingo time limit),
`--clingo PATH`, `--keep FILE` (also write the ASP program to `FILE`),
`-l`/`--list` and `-m N` (below).

## Listing the fixed points

With `--list` (`-l`) the fixed points themselves are printed, one per line in
fASP's format (`'v1': 0, 'v2': 1, ...`, nodes in file order), and `-m N` stops
after `N` of them. For each answer, the nodes of `P` take the reported values,
the sources run through the satisfying assignments of the answer's group BDDs
(sources in no group take both values), and every other node is evaluated from
its own function, inputs first. As the answers never overlap, every fixed point is
printed exactly once, and printing starts with the first answer, however many
fixed points there are in total.

```bash
python3 fASP_proj/fasp_proj.py --list -m 3 benchmarks/fASP/dataset/BBM/model_124.bnet
```

## First results

These runs used a 60 s wall-clock limit and 4 GB of memory per model, with 3 models
in parallel on a 4-core cloud VM. The thesis rows are the existing results
(1800 s CPU limit, on another machine), so compare the solved counts, not the
times. Rerun with `run_benchmarks.py`'s protocol before using any of this in the
thesis.

| Solver                      | BBM (230) | Selected (13) |
|-----------------------------|----------:|--------------:|
| fASP-proj                   |   **226** |        **10** |
| fASP-conj (thesis)          |       195 |             6 |
| fASP-src (thesis)           |       213 |             7 |
| H.E. (thesis)               |       218 |             7 |
| PFVS (thesis)               |       183 |             3 |
| any thesis tool             |       220 |             7 |

218 of the 226 BBM models take under 1 s (median 0.33 s,
slowest 16 s). Alzheimer (Selected) needs 64 s, just over the limit, when run
on its own. Two BBM models solved in the thesis are not solved here:
model_004 (H.E., 34 s) and model_079 (fASP-conj 228 s, fASP-src 221 s); for
model_079, clingo needs more than the 4 GB allowed here.

Every count agrees with the thesis results except for model_039 and model_094.
Their `.bnet` files lack inputs that the thesis counts include (2 and 1 free
inputs); on these files fASP-conj also gives 9856 and 1040.

Networks that no tool solved in the thesis:

| Network                         | Fixed points | Answers | Time (s) | Checked by |
|---------------------------------|-------------:|--------:|---------:|------------|
| BBM model_113                   | 1168455003694263561093120 | 672 | 0.8 | sampling |
| BBM model_114                   | 2439218462720 | 96 | 0.4 | AEON |
| BBM model_116                   | 423188831391449088 | 64 | 0.4 | AEON |
| BBM model_118                   | 67545198297874432 | 4 | 0.3 | AEON |
| BBM model_120                   | 4890856366436343873536 | 22 | 0.5 | sampling |
| BBM model_124                   | 13611294676837538538534984297270728458240 | 2 | 0.4 | by hand |
| BBM model_220 (= Leishmania)    | 2656331146614175432704000 | 16 | 0.6 | sampling |
| BBM model_221                   | 2473901162496 | 24 | 0.4 | sampling |
| CaSQ-derived MAPK               | 1249445412864 | 80 | 0.4 | sampling |
| Cholecystokinin                 | 47935169240579835005239296 | 212008 | 25.5 | sampling |
| Alzheimer (run alone)           | 13553180944744003924451400205863192097103960354330270737143428036029317120 | 92160 | 64 | sampling |

- **AEON**: exact count from `biodivine_aeon` (`FixedPoints.symbolic`). AEON did
  not finish the other networks of the table within 300–400 s.
- **sampling**: for 5,000 to 20,000 random source assignments, plain fASP-conj
  (clingo, with the sources fixed by assumptions) enumerates the fixed points.
  The mean times 2^|sources| agrees with the count within 1.2 standard errors in
  every case, as it does for models whose counts are known (195, 157, 219).
- **by hand**: the only node of model_124 on a cycle is
  `v_PLG = v_PLG & v_PLAT & v_Nafamostat_drug`, where both inputs are sources,
  so the count is (1 + 1/4) · 2^133.

Leishmania (Selected) is the same 342-node network as BBM model_220; the BBM
version writes the names with a `v_` prefix.

## Limitations

- Listing is one line per fixed point, so a full list is only practical for
  networks with a manageable number of fixed points; the answers with their
  BDDs are the compact form of the whole set.
- When the cycles themselves have very many fixed-point states (Yeast
  pheromone, Cell cycle, BBM 004, 122 and 144), there are still too many
  answers, or the group BDDs grow too large.
- The BDDs are pure Python (`dd`). A C library (CUDD, through `dd.cudd`) would
  make the counting faster.
- The feedback vertex set is greedy, not minimum.
