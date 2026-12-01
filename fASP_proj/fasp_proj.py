"""Count fixed points with fASP's conj encoding and projective enumeration.

The ASP program is exactly fASP-conj's (one stable model per fixed point,
CP 2023 Prop. 5); only the enumeration changes.  clingo projects the stable
models onto a feedback vertex set P of the network (greedy; the sources'
self-loops do not count) and reports each distinct P-assignment once.

Removing P and the sources leaves no cycle, so at a fixed point the value of
any other node is a function of P and the sources: its function, with its
inputs outside P and the sources replaced by theirs (BDDs, composed once).
A P-assignment c then extends to one fixed point per source assignment s with
f*_v(c, s) = c_v for every v in P.  The constraints are split into groups that
share no source; each group is one BDD with P ordered above the sources (unless
that BDD grows too big), so an answer costs one restriction and one count per
group, cached by the P-values the group reads.

With --list the fixed points themselves are printed, in fASP's format: for each
answer, P as reported, every source assignment that satisfies the groups (the
sources in no group take both values) and the other nodes from their own
functions, inputs first.  Every fixed point is printed exactly once.
"""

import argparse
import io
import itertools
import subprocess
import sys
import tempfile
import time
from functools import reduce

import networkx as nx
from dd.autoref import BDD
from pyeda.boolalg.expr import AndOp, Complement, Constant, OrOp, Variable

from fASP import pnml_to_asp
from fASP.bnet import read_bnet
from fASP.naive import write_naive_asp

GROUP_BDD_LIMIT = 200_000  # nodes; above this a group's constraints are restricted one by one


def to_bdd(bdd, e):
    """BDD of a pyeda expression in NNF."""
    if isinstance(e, Constant):
        return bdd.true if e.is_one() else bdd.false
    if isinstance(e, Complement):
        return ~bdd.var(str(~e))
    if isinstance(e, Variable):
        return bdd.var(str(e))
    xs = [to_bdd(bdd, x) for x in e.xs]
    if isinstance(e, AndOp):
        return reduce(lambda a, b: a & b, xs)
    if isinstance(e, OrOp):
        return reduce(lambda a, b: a | b, xs)
    raise ValueError(f"unexpected expression {e}")


def to_python(e):
    """Python expression of a pyeda expression in NNF, reading the node values from x."""
    if isinstance(e, Constant):
        return "True" if e.is_one() else "False"
    if isinstance(e, Complement):
        return f"not x[{str(~e)!r}]"
    if isinstance(e, Variable):
        return f"x[{str(e)!r}]"
    if isinstance(e, (AndOp, OrOp)):
        return "(" + (" and " if isinstance(e, AndOp) else " or ").join(map(to_python, e.xs)) + ")"
    raise ValueError(f"unexpected expression {e}")


def substitute(bdd, f, subst):
    """f with each variable x of subst replaced by subst[x] (whose own support has none of them).

    Shannon expansion instead of dd's vector compose, which fails an assertion in dd 0.5.7.
    """
    for x, g in subst.items():
        f = bdd.ite(g, bdd.let({x: True}, f), bdd.let({x: False}, f))
    return f


class Network:
    def __init__(self, path):
        with open(path, encoding="utf-8") as fh:
            self.net = read_bnet(fh, "conj")
        self.nodes = [v for v in self.net.nodes if not v.startswith("-")]
        self.fn = {v: self.net.nodes[v]["function"] for v in self.nodes}
        self.sources = [v for v in self.nodes if str(self.fn[v]) == v]
        undefined = {str(u) for f in self.fn.values() for u in f.support} - set(self.nodes)
        if undefined:
            sys.exit(f"{path}: inputs without a function: {', '.join(sorted(undefined))}")
        src = set(self.sources)
        self.graph = nx.DiGraph()
        self.graph.add_nodes_from(self.nodes)
        self.graph.add_edges_from((str(u), v) for v in self.nodes if v not in src for u in self.fn[v].support)

    def on_cycles(self):
        g = self.graph
        return {v for c in nx.strongly_connected_components(g) if len(c) > 1 or g.has_edge(*(2 * [next(iter(c))])) for v in c}

    def fvs(self):
        """Greedy feedback vertex set: self-loops, then the node with most in*out edges, minimised."""
        g = self.graph
        h = g.subgraph(self.on_cycles()).copy()
        fvs = {v for v in h if h.has_edge(v, v)}
        h.remove_nodes_from(fvs)
        while True:
            stack = [v for v in h if h.in_degree(v) == 0 or h.out_degree(v) == 0]
            while stack:  # strip the nodes left on no cycle
                v = stack.pop()
                if v in h:
                    nbrs = set(h.predecessors(v)) | set(h.successors(v))
                    h.remove_node(v)
                    stack.extend(u for u in nbrs if h.in_degree(u) == 0 or h.out_degree(u) == 0)
            if not h:
                break
            v = max(h, key=lambda v: (h.in_degree(v) * h.out_degree(v), v))
            fvs.add(v)
            h.remove_node(v)
        for v in sorted(fvs, key=lambda v: (g.in_degree(v) * g.out_degree(v), v)):
            if not g.has_edge(v, v) and nx.is_directed_acyclic_graph(g.subgraph(set(g) - (fvs - {v}))):
                fvs.discard(v)
        return fvs


class Counter:
    """Fixed points of the network per P-assignment."""

    def __init__(self, nw, P):
        src = set(nw.sources)
        rest = list(nx.topological_sort(nw.graph.subgraph(set(nw.nodes) - P - src)))
        self.bdd = bdd = BDD()
        bdd.declare(*sorted(P), *nw.sources, *rest)
        self.P, composed = P, {}
        # listing: the other nodes from their own functions, inputs first
        self.evaluate = compile("".join(f"x[{v!r}] = {to_python(nw.fn[v])}\n" for v in rest), "<rest>", "exec")
        for v in rest:  # inputs first: P, sources, or composed already
            f = to_bdd(bdd, nw.fn[v])
            subst = {u: composed[u] for u in bdd.support(f) if u in composed}
            composed[v] = substitute(bdd, f, subst)
        groups = []  # [sources, [(v, f*_v)]], constraints that share a source are in one group
        for v in sorted(P):
            f = to_bdd(bdd, nw.fn[v])
            subst = {u: composed[u] for u in bdd.support(f) if u in composed}
            f = substitute(bdd, f, subst)
            s_in = bdd.support(f) & src
            if not s_in:  # only P-values: holds in every reported answer
                continue
            merged = [g for g in groups if g[0] & s_in]
            for g in merged:
                groups.remove(g)
            groups.append([s_in.union(*(g[0] for g in merged)), [(v, f)] + [c for g in merged for c in g[1]]])
        self.free = sorted(src.difference(*(g[0] for g in groups)))  # sources no constraint reads
        self.groups = []
        for s_in, cons in groups:
            g = bdd.true  # one BDD per group, P ordered above the sources, unless it grows too big
            for v, f in cons:
                g &= bdd.apply("<=>", bdd.var(v), f)
                if len(g) > GROUP_BDD_LIMIT:
                    g = None
                    break
            if g is None:
                reads = sorted(set().union(*(bdd.support(f) - src for _, f in cons)) | {v for v, _ in cons})
            else:
                reads, cons = sorted(bdd.support(g) - src), None
            self.groups.append((s_in, g, cons, reads, [pnml_to_asp(u) for u in reads], {}))

    def shown(self):
        return sorted({a for g in self.groups for a in g[4]})

    def restrict(self, group, atoms):
        """The BDD over the group's sources of the assignments that fit the answer."""
        s_in, g, cons, reads, read_atoms, cache = group
        point = dict(zip(reads, map(atoms.__contains__, read_atoms)))
        if g is not None:
            return self.bdd.let(point, g)
        h = self.bdd.true
        for v, f in cons:
            r = self.bdd.let({u: point[u] for u in self.bdd.support(f) if u in point}, f)
            h &= r if point[v] else ~r
            if h == self.bdd.false:
                break
        return h

    def count(self, atoms):
        total = 2 ** len(self.free)
        for group in self.groups:
            s_in, cache = group[0], group[5]
            key = tuple(map(atoms.__contains__, group[4]))
            c = cache.get(key)
            if c is None:
                c = cache[key] = self.bdd.count(self.restrict(group, atoms), nvars=len(s_in))
            if c == 0:
                return 0
            total *= c
        return total

    def fixed_points(self, atoms):
        """The fixed points of an answer that shows every atom of P, as {node: value}."""
        point = {v: pnml_to_asp(v) in atoms for v in self.P}
        parts = [lambda h=self.restrict(group, atoms), s_in=group[0]: self.bdd.pick_iter(h, care_vars=s_in)
                 for group in self.groups]
        parts += [lambda s=s: ({s: False}, {s: True}) for s in self.free]
        yield from self._combine(parts, 0, point)

    def _combine(self, parts, i, x):
        """Every way to extend x with one assignment of each of parts[i:], then the other nodes."""
        if i < len(parts):
            for a in parts[i]():
                yield from self._combine(parts, i + 1, {**x, **a})
            return
        exec(self.evaluate, {}, {"x": x})
        yield x


def asp_program(nw, P, shown):
    """fASP's conj program, projected onto P and showing only the given atoms."""
    buf = io.StringIO()
    write_naive_asp(nw.net, buf, "conj", nw.sources)
    lines = [ln for ln in buf.getvalue().splitlines() if not ln.startswith("#show")]
    lines += [f"#show {a}/0." for a in shown] or ["#show."]
    lines += [f"#project {pnml_to_asp(v)}/0." for v in sorted(P)]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("infile", help="BoolNet (.bnet) file")
    ap.add_argument("-t", "--time", type=int, default=0, help="clingo time limit in seconds (0: none)")
    ap.add_argument("--clingo", default="clingo", help="clingo executable")
    ap.add_argument("--keep", help="also write the ASP program to this file")
    ap.add_argument("-l", "--list", action="store_true", help="print the fixed points, in fASP's format")
    ap.add_argument("-m", "--max", type=int, default=0, help="with --list: at most this many fixed points (0: all)")
    args = ap.parse_args()

    start = time.perf_counter()
    nw = Network(args.infile)
    P = nw.fvs()
    counter = Counter(nw, P)
    shown = sorted(pnml_to_asp(v) for v in P) if args.list else counter.shown()  # listing needs all of P
    prog = asp_program(nw, P, shown)
    print(f"# nodes = {len(nw.nodes)}, sources = {len(nw.sources)}, projected = {len(P)}, "
          f"setup = {time.perf_counter() - start:.2f}s")
    if args.keep:
        with open(args.keep, "w") as fh:
            fh.write(prog)
    answers = fixed_points = 0
    stopped = False
    with tempfile.NamedTemporaryFile("w", suffix=".lp") as lp:
        lp.write(prog)
        lp.flush()
        cmd = [args.clingo, "0", "--project=project", f"--time-limit={args.time}", lp.name]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
        expect_model = False
        for line in proc.stdout:
            if expect_model:
                answers += 1
                expect_model = False
                atoms = set(line.split())
                if not args.list:
                    fixed_points += counter.count(atoms)
                    continue
                points = counter.fixed_points(atoms)
                for x in points:
                    print(", ".join(f"'{v}': {int(x[v])}" for v in nw.nodes))
                    fixed_points += 1
                    if fixed_points == args.max:
                        stopped = True
                        break
                points.close()
                if stopped:
                    proc.kill()
                    break
            elif line.startswith("Answer:"):
                expect_model = True
        rc = proc.wait()
    if not stopped and rc not in (10, 20, 30):  # SAT / UNSAT / all models enumerated
        sys.exit(f"clingo stopped with exit code {rc} after {answers} answers (time limit?)")
    print(f"# answer sets = {answers}")
    print(f"# time = {time.perf_counter() - start:.2f}s")
    if args.list:
        print(f"# fixed points listed = {fixed_points}" + (" (--max reached)" if stopped else ""))
    else:
        print(fixed_points)


if __name__ == "__main__":
    main()
