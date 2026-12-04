# ADF benchmark: ICCMA 2019 instances as Boolean networks

Phase 2 extends the benchmark with abstract dialectical frameworks (ADFs).
Following BAss (Pastva & Trinh, arXiv:2604.27576), we start from the **276
ICCMA 2019 ADF instances** distributed with k++ADF and translate each one into
a `.bnet` Boolean network, so that the fixed-point solvers of this repository
can compute its **2-valued models**. Like BAss, we leave out the 72 instances
that cannot be converted into Boolean networks of a reasonable size
([below](#xor-blow-up-and-the-72-left-out-instances)), which leaves **204
instances**. They are run on the original networks only (no reduction), by
fASP-c, fASP-s, H.E. and fASP-proj.

## Quick start

Put the 276 ICCMA 2019 instances (`*.adf`) in `benchmarks/ADF/ICCMA2019/adf/`
and run

```sh
python3 ADF/adf_to_bnet.py
```

The 204 networks are written to `benchmarks/ADF/ICCMA2019/bnet/` (one
`<instance>.bnet` per `<instance>.adf`), and the 72 left-out instances are
listed in `benchmarks/ADF/ICCMA2019/exclude.txt`. The script needs only
Python 3 (no packages), runs on Linux, macOS and Windows, and takes about 1.5
minutes with 4 parallel jobs (`-j` to change). The translation is
deterministic, so `benchmarks/ADF/ICCMA2019/SHA256SUMS` lets you check that you
obtained exactly the files used in the experiments:

```sh
(cd benchmarks/ADF/ICCMA2019/bnet && sha256sum -c ../SHA256SUMS)
```

The solvers then run on them like on the other sets:

```sh
python3 run_benchmarks.py --sets adf --tools fasp_c fasp_s he fasp_p
```

`run_benchmarks.py` skips the instances listed in `exclude.txt`, does not run
PFVS on this set, and refuses `--reduced` together with `--sets adf`.

Other ADF files or folders can be translated too:

```sh
python3 ADF/adf_to_bnet.py path/to/instances -o out_dir
```

The instances come from the k++ADF repository
(`instances/iccma19/adf-instances-iccma19.zip`, commit `637c31f`), the source
BAss cites for this benchmark.

## Translation

An ADF `D = (S, C)` is written in the k++ADF format

```text
s(a).          % a is an argument
ac(a, f).      % f is the acceptance condition of a
```

with formulas built from arguments, `c(v)`, `c(f)`, `neg`, `and`, `or`,
`xor`, `imp` and `iff`. Every argument `a` becomes the Boolean variable `v_a`
with update function `f_{v_a} = phi_a`. A 2-valued interpretation is a model of
the ADF iff `I(a) = phi_a(I)` for every argument, which is exactly the
fixed-point condition of the network (Heyninck et al. 2024; Azpeitia et al.
2024), so **2-valued models and fixed points coincide**.

The `.bnet` syntax is restricted to what every solver here accepts:

| ADF | `.bnet` |
| --- | --- |
| `and(p,q)`, `or(p,q)`, `neg(p)` | `(p & q)`, `(p \| q)`, `!p` |
| `imp(p,q)` | `(!p \| q)` |
| `xor(p,q)` | `((p & !q) \| (!p & q))` |
| `iff(p,q)` | `((p & q) \| (!p & !q))` |
| `c(v)`, `c(f)` | folded away; a constant acceptance condition becomes `v_a \| !v_a` or `v_a & !v_a` |

Constants are removed because H.E.'s parser rejects `0`/`1`
(`build/proposed_src/.../BooleanNetworkParser.scala`), and `.bnet` has no XOR
operator. Argument names are prefixed with `v_` because many ICCMA names are
bare numbers, which are not valid identifiers; the prefix also keeps names
clear of the `x<N>` renaming done by `PFVS/converter_pfvs.py`.

### XOR blow-up and the 72 left-out instances

Rewriting `xor` duplicates both operands, so nested XOR grows exponentially.
The ICCMA 2019 instances split cleanly: 204 expand to at most 1.23·10^7
formula nodes (at most 50 MB of `.bnet`), while the other 72 would need at
least 1.95·10^7 and up to about 10^71. By default (`--mode skip`) the script
translates an instance only when its expanded size is at most
`--max-expanded-nodes` (1.5·10^7, inside the gap) and leaves out the others.

BAss leaves out the same 72 instances: its repository
([sybila/biodivine-bass](https://github.com/sybila/biodivine-bass)) lists them
in `benchmarks/results/exclude.txt` as instances that "could not be converted
into Boolean networks", and that list matches our `exclude.txt` instance by
instance.

The 72 instances can still be translated with auxiliary variables
(`--mode auto`, which uses them only for instances above the limit, or
`--mode aux` for every instance). Every non-literal operand of an `xor`/`iff`
is then named by an auxiliary variable `h_k` whose update function is that
operand:

```text
v_20, ((h_2 & !h_3) | (!h_2 & h_3))
h_2, ((v_a & !v_b) | (!v_a & v_b))
h_3, ((v_c & !v_d) | (!v_c & v_d))
```

At a fixed point every `h_k` is determined by the `v_*` values, so fixed
points and 2-valued models are still in one-to-one correspondence (trap
spaces, i.e. complete/preferred interpretations, are not preserved). The
auxiliary variables are named `h_k` rather than `aux_k` because fASP treats
every variable whose name starts with `aux` as one of its own helper atoms.
These networks are not part of the benchmark: `--mode skip` does not write
them and removes any left over from an earlier run.
