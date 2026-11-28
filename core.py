"""Core engine: circuits, Verilog, verification, truth tables, drawings, keyword chat."""
import re
import random

import schematic as sch

ONE = "1'b1"  # constant-1 wire


# ---------- Netlist builder ----------
class Netlist:
    def __init__(self):
        self.n = 0
        self.cells = []  # (kind, [output wires], [input wires])

    def _w(self, p="w"):
        self.n += 1
        return f"{p}{self.n}"

    def gate(self, kind, *ins):
        o = self._w("w")
        self.cells.append((kind, [o], list(ins)))
        return o

    def AND(self, *a): return self.gate("AND", *a)
    def OR(self, *a): return self.gate("OR", *a)
    def XOR(self, *a): return self.gate("XOR", *a)
    def NOT(self, a): return self.gate("NOT", a)

    def HA(self, a, b):
        s, c = self._w("s"), self._w("c")
        self.cells.append(("HA", [s, c], [a, b]))
        return s, c

    def FA(self, a, b, ci):
        s, c = self._w("s"), self._w("c")
        self.cells.append(("FA", [s, c], [a, b, ci]))
        return s, c

    def count(self, kind):
        return sum(1 for c in self.cells if c[0] == kind)


def bits(name, w):
    return [f"{name}[{i}]" for i in range(w)] if w > 1 else [name]


BASE = {"a": "A", "b": "B", "cin": "Cin", "bin": "Bin", "d": "D", "sel": "S", "en": "E"}


def disp(wire):
    """Textbook-style label for a wire name: a[1] -> A1, cin -> Cin."""
    if wire == ONE:
        return "1"
    m = re.match(r"(\w+)\[(\d+)\]$", wire)
    if m:
        return BASE.get(m.group(1), m.group(1).upper()) + m.group(2)
    return BASE.get(wire, wire.upper())


def add_bits(nl, x, y, cin=None):
    """Ripple add two bit lists. None means constant 0 (so a cheaper cell is used)."""
    carry, out = cin, []
    for a, b in zip(x, y):
        ins = [t for t in (a, b, carry) if t is not None]
        if len(ins) == 3:
            s, carry = nl.FA(*ins)
        elif len(ins) == 2:
            s, carry = nl.HA(*ins)
        elif len(ins) == 1:
            s, carry = ins[0], None
        else:
            s, carry = None, None
        out.append(s)
    return out, carry


def circuit(kind, n, nl, out, name, title, block_title, ports, expect, vexpr,
            out_names, block_out, out_rev=False, rows=None):
    return dict(kind=kind, n=n, nl=nl, out=out, name=name, title=title, block_title=block_title,
                ports=ports, out_w=len(out), expect=expect, vexpr=vexpr, out_names=out_names,
                block_out=block_out, out_rev=out_rev, rows=rows)


# ---------- Circuit builders ----------
def build_halfadder(n=1):
    nl = Netlist()
    s, c = nl.HA("a", "b")
    return circuit("half_adder", 1, nl, [s, c], "half_adder_1bit", "Half Adder", "Half\nAdder",
                   [("a", 1), ("b", 1)],
                   lambda v: (v["a"] ^ v["b"]) | ((v["a"] & v["b"]) << 1), "{a & b, a ^ b}",
                   ["S", "C"], [("S", 1), ("C", 1)])


def build_fulladder(n=1):
    nl = Netlist()
    s, co = nl.FA("a", "b", "cin")
    return circuit("full_adder", 1, nl, [s, co], "full_adder_1bit", "Full Adder", "Full\nAdder",
                   [("a", 1), ("b", 1), ("cin", 1)],
                   lambda v: v["a"] + v["b"] + v["cin"], "(a + b + cin)",
                   ["S", "Cout"], [("S", 1), ("Cout", 1)])


def build_halfsub(n=1):
    nl = Netlist()
    d = nl.XOR("a", "b")
    bo = nl.AND(nl.NOT("a"), "b")
    return circuit("half_subtractor", 1, nl, [d, bo], "half_subtractor_1bit", "Half Subtractor",
                   "Half\nSubtractor", [("a", 1), ("b", 1)],
                   lambda v: (v["a"] ^ v["b"]) | (((1 - v["a"]) & v["b"]) << 1), "{~a & b, a ^ b}",
                   ["D", "Bout"], [("D", 1), ("Bout", 1)])


def build_fullsub(n=1):
    nl = Netlist()
    x = nl.XOR("a", "b")
    d = nl.XOR(x, "bin")
    t1 = nl.AND(nl.NOT("a"), "b")
    t2 = nl.AND(nl.NOT(x), "bin")
    bo = nl.OR(t1, t2)
    return circuit("full_subtractor", 1, nl, [d, bo], "full_subtractor_1bit", "Full Subtractor",
                   "Full\nSubtractor", [("a", 1), ("b", 1), ("bin", 1)],
                   lambda v: ((v["a"] - v["b"] - v["bin"]) & 1) | ((1 if v["a"] - v["b"] - v["bin"] < 0 else 0) << 1),
                   "{(~a & b) | (~(a ^ b) & bin), a ^ b ^ bin}",
                   ["D", "Bout"], [("D", 1), ("Bout", 1)])


def build_adder(n):
    nl = Netlist()
    s, cout = add_bits(nl, bits("a", n), bits("b", n))
    return circuit("adder", n, nl, s + [cout], f"adder_{n}bit", f"{n}-bit Ripple-Carry Adder",
                   f"{n}-bit\nAdder", [("a", n), ("b", n)], lambda v: v["a"] + v["b"], "(a + b)",
                   [f"S{i}" for i in range(n)] + ["Cout"], [("Sum", n), ("Cout", 1)], out_rev=True)


def build_subtractor(n):
    """a - b = a + ~b + 1.  y[n-1:0] = difference, y[n] = borrow (1 if a < b)."""
    nl = Netlist()
    nb = [nl.NOT(x) for x in bits("b", n)]
    s, cout = add_bits(nl, bits("a", n), nb, ONE)
    borrow = nl.NOT(cout)
    mask = 2 ** n - 1
    return circuit("subtractor", n, nl, s + [borrow], f"subtractor_{n}bit", f"{n}-bit Subtractor",
                   f"{n}-bit\nSubtractor", [("a", n), ("b", n)],
                   lambda v, n=n, mask=mask: ((v["a"] - v["b"]) & mask) | ((1 if v["a"] < v["b"] else 0) << n),
                   "{(a < b), (a - b)}",
                   [f"D{i}" for i in range(n)] + ["Bout"], [("Diff", n), ("Bout", 1)], out_rev=True)


def build_comparator(n):
    nl = Netlist()
    a, b = bits("a", n), bits("b", n)
    e = gt = lt = None  # e = "all higher bits equal so far"
    for i in range(n - 1, -1, -1):
        agb = nl.AND(a[i], nl.NOT(b[i]))
        alb = nl.AND(nl.NOT(a[i]), b[i])
        tg = agb if e is None else nl.AND(e, agb)
        tl = alb if e is None else nl.AND(e, alb)
        gt = tg if gt is None else nl.OR(gt, tg)
        lt = tl if lt is None else nl.OR(lt, tl)
        eqi = nl.NOT(nl.XOR(a[i], b[i]))
        e = eqi if e is None else nl.AND(e, eqi)
    return circuit("comparator", n, nl, [gt, e, lt], f"comparator_{n}bit", f"{n}-bit Comparator",
                   f"{n}-bit\nComparator", [("a", n), ("b", n)],
                   lambda v: (1 if v["a"] > v["b"] else 0) | ((1 if v["a"] == v["b"] else 0) << 1)
                   | ((1 if v["a"] < v["b"] else 0) << 2),
                   "{(a < b), (a == b), (a > b)}",
                   ["A>B", "A=B", "A<B"], [("A>B", 1), ("A=B", 1), ("A<B", 1)])


def _select_terms(nl, lead, s, ns, k):
    """AND terms: each AND = optional lead signal + select literals for index i."""
    terms = []
    for i in range(k):
        lits = ([lead] if lead else []) + [s[j] if (i >> j) & 1 else ns[j] for j in range(len(s))]
        terms.append(nl.AND(*lits))
    return terms


def build_mux(k):
    nl = Netlist()
    m = k.bit_length() - 1
    d, s = bits("d", k), bits("sel", m)
    ns = [nl.NOT(x) for x in s]
    terms = [nl.AND(d[i], *[s[j] if (i >> j) & 1 else ns[j] for j in range(m)]) for i in range(k)]
    y = nl.OR(*terms)
    return circuit("mux", k, nl, [y], f"mux_{k}to1", f"{k}-to-1 Multiplexer", f"{k}-to-1\nMUX",
                   [("d", k), ("sel", m)], lambda v: (v["d"] >> v["sel"]) & 1, "d[sel]",
                   ["Y"], [("Y", 1)])


def build_demux(k):
    nl = Netlist()
    m = k.bit_length() - 1
    s = bits("sel", m)
    ns = [nl.NOT(x) for x in s]
    ys = _select_terms(nl, "d", s, ns, k)
    return circuit("demux", k, nl, ys, f"demux_1to{k}", f"1-to-{k} Demultiplexer", f"1-to-{k}\nDEMUX",
                   [("d", 1), ("sel", m)], lambda v: v["d"] << v["sel"], "(d << sel)",
                   [f"Y{i}" for i in range(k)], [("Y", k)])


def build_decoder(m):
    nl = Netlist()
    k = 2 ** m
    a = bits("a", m)
    na = [nl.NOT(x) for x in a]
    ys = _select_terms(nl, None, a, na, k)
    return circuit("decoder", m, nl, ys, f"decoder_{m}to{k}", f"{m}-to-{k} Decoder", f"{m}-to-{k}\nDecoder",
                   [("a", m)], lambda v: 1 << v["a"], "(1 << a)",
                   [f"Y{i}" for i in range(k)], [("Y", k)], out_rev=True)


def build_encoder(k):
    nl = Netlist()
    m = k.bit_length() - 1
    d = bits("d", k)
    outs, exprs = [], []
    for j in range(m):
        terms = [d[i] for i in range(k) if (i >> j) & 1]
        outs.append(nl.OR(*terms) if len(terms) > 1 else terms[0])
        exprs.append(" | ".join(f"d[{i}]" for i in range(k) if (i >> j) & 1))

    def expect(v, k=k, m=m):
        r = 0
        for i in range(k):
            if (v["d"] >> i) & 1:
                r |= i
        return r

    rows = [{"d": 1 << i} for i in range(k)]
    return circuit("encoder", k, nl, outs, f"encoder_{k}to{m}", f"{k}-to-{m} Encoder", f"{k}-to-{m}\nEncoder",
                   [("d", k)], expect, "{" + ", ".join(reversed(exprs)) + "}",
                   [f"Y{j}" for j in range(m)], [("Y", m)], out_rev=True, rows=rows)


GATE_OP = {"AND": " & ", "OR": " | ", "XOR": " ^ ", "NAND": " & ", "NOR": " | ", "XNOR": " ^ "}


def make_gate_builder(kind):
    def build(n):
        nl = Netlist()
        ins = [chr(97 + i) for i in range(n)]
        nl.gate(kind, *ins)
        o = nl.cells[-1][1][0]
        if kind == "NOT":
            vexpr, f = "~a", (lambda v: 1 - v["a"])
        else:
            body = GATE_OP[kind].join(ins)
            vexpr = f"~({body})" if kind in ("NAND", "NOR", "XNOR") else body

            def f(v, kind=kind, ins=ins):
                xs = [v[i] for i in ins]
                r = {"AND": all(xs), "OR": any(xs), "XOR": sum(xs) % 2 == 1,
                     "NAND": not all(xs), "NOR": not any(xs), "XNOR": sum(xs) % 2 == 0}[kind]
                return 1 if r else 0
        title = "NOT Gate (Inverter)" if kind == "NOT" else f"{n}-input {kind} Gate"
        return circuit("gate", n, nl, [o], f"{kind.lower()}_gate_{n}in", title,
                       f"{kind}\nGate", [(i, 1) for i in ins], f, vexpr, ["Y"], [("Y", 1)])
    return build


def build_multiplier(n):
    nl = Netlist()
    a, b = bits("a", n), bits("b", n)
    pp = [[nl.AND(a[j], b[i]) for j in range(n)] for i in range(n)]
    p = [pp[0][0]]
    x = pp[0][1:] + [None]
    for i in range(1, n):
        sums, cout = add_bits(nl, x, pp[i])
        p.append(sums[0])
        x = sums[1:] + [cout]
    p += x
    return circuit("multiplier", n, nl, p, f"multiplier_{n}x{n}", f"{n}x{n} Array Multiplier",
                   f"{n}x{n}\nMultiplier", [("a", n), ("b", n)], lambda v: v["a"] * v["b"], "(a * b)",
                   [f"P{i}" for i in range(2 * n)], [("P", 2 * n)], out_rev=True)


# kind -> (builder, min size, max size, default size or None = ask)
BUILDERS = {
    "half_adder": (build_halfadder, 1, 1, 1),
    "full_adder": (build_fulladder, 1, 1, 1),
    "half_subtractor": (build_halfsub, 1, 1, 1),
    "full_subtractor": (build_fullsub, 1, 1, 1),
    "adder": (build_adder, 2, 32, None),
    "subtractor": (build_subtractor, 2, 32, None),
    "comparator": (build_comparator, 1, 16, None),
    "mux": (build_mux, 2, 8, None),
    "demux": (build_demux, 2, 8, None),
    "encoder": (build_encoder, 4, 8, None),
    "decoder": (build_decoder, 2, 4, None),
    "multiplier": (build_multiplier, 2, 8, None),
}
for _g in ("and", "or", "nand", "nor", "xor", "xnor"):
    BUILDERS[_g] = (make_gate_builder(_g.upper()), 2, 4, 2)
BUILDERS["not"] = (make_gate_builder("NOT"), 1, 1, 1)

NAMES = {"half_adder": "half adder", "full_adder": "full adder", "half_subtractor": "half subtractor",
         "full_subtractor": "full subtractor", "adder": "adder", "subtractor": "subtractor",
         "comparator": "comparator", "mux": "multiplexer", "demux": "demultiplexer",
         "encoder": "encoder", "decoder": "decoder", "multiplier": "multiplier", "not": "NOT gate",
         **{g: f"{g.upper()} gate" for g in ("and", "or", "nand", "nor", "xor", "xnor")}}
FIXED1 = {"half_adder", "full_adder", "half_subtractor", "full_subtractor", "not"}
ALLOWED = {"mux": ({2, 4, 8}, "A multiplexer needs 2, 4 or 8 inputs (e.g. 4-to-1)."),
           "demux": ({2, 4, 8}, "A demultiplexer needs 2, 4 or 8 outputs (e.g. 1-to-4)."),
           "encoder": ({4, 8}, "I can build a 4-to-2 or an 8-to-3 encoder.")}
ASK = {"mux": "How many inputs: 2, 4 or 8 (e.g. 4-to-1)?",
       "demux": "How many outputs: 2, 4 or 8 (e.g. 1-to-4)?",
       "encoder": "4-to-2 or 8-to-3?",
       "decoder": "How many input bits: 2 (2-to-4), 3 (3-to-8) or 4 (4-to-16)?"}


def fix_size(kind, n):
    """1-bit-only circuits always use size 1. Returns (n, note)."""
    if kind in FIXED1:
        note = ""
        if n not in (None, 1) and kind != "not":
            more = "adder" if "adder" in kind else "subtractor"
            note = (f"A {NAMES[kind]} always works on single bits, so here is the standard one. "
                    f"For multi-bit numbers, ask for an {more}.")
        return 1, note
    return n, ""


def size_ok(kind, n):
    if kind in ALLOWED:
        return None if n in ALLOWED[kind][0] else ALLOWED[kind][1]
    _, lo, hi, _ = BUILDERS[kind]
    if not lo <= n <= hi:
        return f"For a {NAMES[kind]}, please choose a size between {lo} and {hi}."
    return None


# ---------- Verilog ----------
HA_V = """module half_adder(input a, input b, output s, output c);
  assign s = a ^ b;
  assign c = a & b;
endmodule
"""
FA_V = """module full_adder(input a, input b, input ci, output s, output co);
  assign s  = a ^ b ^ ci;
  assign co = (a & b) | (ci & (a ^ b));
endmodule
"""


def gate_expr(kind, ins):
    if kind == "NOT":
        return f"~{ins[0]}"
    if kind == "MUX2":
        return f"{ins[0]} ? {ins[2]} : {ins[1]}"
    body = GATE_OP[kind].join(ins)
    return f"~({body})" if kind in ("NAND", "NOR", "XNOR") else body


def _decl(kw, name, w, vec=False):
    return f"{kw} [{w-1}:0] {name}" if (w > 1 or vec) else f"{kw} {name}"


def to_verilog(c):
    nl, W = c["nl"], c["out_w"]
    wires = sorted({w for cell in nl.cells for w in cell[1]})
    kinds = {cell[0] for cell in nl.cells}
    L = [f"// {c['title']} - generated automatically", "`timescale 1ns/1ps"]
    if "HA" in kinds:
        L.append(HA_V)
    if "FA" in kinds:
        L.append(FA_V)
    ports = ", ".join([_decl("input", n, w) for n, w in c["ports"]] + [_decl("output", "y", W, True)])
    L.append(f"module {c['name']}({ports});")
    if wires:
        L.append("  wire " + ", ".join(wires) + ";")
    for i, (kind, outs, ins) in enumerate(nl.cells):
        if kind == "HA":
            L.append(f"  half_adder u{i}(.a({ins[0]}), .b({ins[1]}), .s({outs[0]}), .c({outs[1]}));")
        elif kind == "FA":
            L.append(f"  full_adder u{i}(.a({ins[0]}), .b({ins[1]}), .ci({ins[2]}), .s({outs[0]}), .co({outs[1]}));")
        else:
            L.append(f"  assign {outs[0]} = {gate_expr(kind, ins)};")
    for i, w in enumerate(c["out"]):
        L.append(f"  assign y[{i}] = {w};")
    L.append("endmodule")
    return "\n".join(L)


def to_testbench(c):
    ports, W = c["ports"], c["out_w"]
    total = sum(w for _, w in ports)
    decl = "\n".join("  " + _decl("reg", n, w) + ";" for n, w in ports)
    conn = ", ".join(f".{n}({n})" for n, _ in ports) + ", .y(y)"
    if total <= 12:
        cat = ", ".join(n for n, _ in ports)
        loop = (f"    for (i = 0; i < {2**total}; i = i + 1) begin\n"
                f"      {{{cat}}} = i; #10; check;\n    end")
    else:
        assigns = " ".join(f"{n} = $random;" for n, _ in ports)
        loop = f"    for (i = 0; i < 3000; i = i + 1) begin\n      {assigns} #10; check;\n    end"
    return f"""`timescale 1ns/1ps
module tb;
{decl}
  {_decl('wire', 'y', W, True)};
  reg [{W-1}:0] expv;
  integer i, errors;
  {c['name']} dut({conn});
  task check;
    begin
      expv = {c['vexpr']};
      if (y !== expv) begin
        errors = errors + 1;
        $display("FAIL: y=%0d expected %0d", y, expv);
      end
    end
  endtask
  initial begin
    $dumpfile("dump.vcd");
    $dumpvars(0, tb);
    errors = 0;
{loop}
    if (errors == 0) $display("PASS: all tests passed");
    else $display("%0d tests failed", errors);
    $finish;
  end
endmodule
"""


# ---------- Verification in pure Python (no external tools needed) ----------
def simulate(c, vals):
    env = {ONE: 1}
    for name, w in c["ports"]:
        for i, wire in enumerate(bits(name, w)):
            env[wire] = (vals[name] >> i) & 1
    for kind, outs, ins in c["nl"].cells:
        v = [env[w] for w in ins]
        if kind == "AND":
            r = int(all(v))
        elif kind == "OR":
            r = int(any(v))
        elif kind == "XOR":
            r = sum(v) % 2
        elif kind == "NOT":
            r = 1 - v[0]
        elif kind == "NAND":
            r = 1 - int(all(v))
        elif kind == "NOR":
            r = 1 - int(any(v))
        elif kind == "XNOR":
            r = 1 - sum(v) % 2
        elif kind == "MUX2":
            r = v[2] if v[0] else v[1]
        else:  # HA / FA
            t = sum(v)
            env[outs[0]], env[outs[1]] = t & 1, t >> 1
            continue
        env[outs[0]] = r
    return sum(env[w] << i for i, w in enumerate(c["out"]))


def _unpack(c, x):
    vals, shift = {}, 0
    for name, w in c["ports"]:
        vals[name] = (x >> shift) & (2 ** w - 1)
        shift += w
    return vals


def verify(c, max_cases=4096):
    total = sum(w for _, w in c["ports"])
    if total <= 12:
        vecs = list(range(2 ** total))
    else:
        vecs = [0, 2 ** total - 1] + [random.randrange(2 ** total) for _ in range(max_cases)]
    fails = []
    for x in vecs:
        vals = _unpack(c, x)
        exp, got = c["expect"](vals), simulate(c, vals)
        if got != exp:
            fails.append((vals, exp, got))
    return len(vecs), fails


def resources(c):
    nl = c["nl"]
    labels = [("FA", "Full adders"), ("HA", "Half adders"), ("AND", "AND gates"), ("OR", "OR gates"),
              ("XOR", "XOR gates"), ("NOT", "NOT gates"), ("NAND", "NAND gates"), ("NOR", "NOR gates"),
              ("XNOR", "XNOR gates"), ("MUX2", "2-to-1 muxes")]
    return {name: nl.count(k) for k, name in labels}


# ---------- Truth table ----------
def out_order(c):
    idx = list(range(c["out_w"]))
    return idx[::-1] if c["out_rev"] else idx


def truth_table(c, max_bits=6):
    """Returns (headers, rows) of 0/1 strings, or None when there are too many inputs."""
    ports = c["ports"]
    total = sum(w for _, w in ports)
    cols = [(name, i) for name, w in ports for i in reversed(range(w))]
    if c.get("rows"):
        vlist = c["rows"]
    elif total <= max_bits:
        vlist = []
        for r in range(2 ** total):
            vals = {n: 0 for n, _ in ports}
            for ci, (name, i) in enumerate(cols):
                vals[name] |= ((r >> (total - 1 - ci)) & 1) << i
            vlist.append(vals)
    else:
        return None
    widths = dict(ports)
    heads = [disp(name if widths[name] == 1 else f"{name}[{i}]") for name, i in cols]
    order = out_order(c)
    heads += [c["out_names"][k] for k in order]
    rows = []
    for vals in vlist:
        y = simulate(c, vals)
        rows.append([str((vals[n] >> i) & 1) for n, i in cols] + [str((y >> k) & 1) for k in order])
    return heads, rows


# ---------- Drawings ----------
def expand_gates(c):
    """Flatten HA/FA/MUX2 cells into basic gates for the textbook schematic."""
    out, k = [], [0]

    def uid():
        k[0] += 1
        return f"e{k[0]}"

    for kind, outs, ins in c["nl"].cells:
        if kind == "HA":
            out += [("XOR", outs[0], list(ins)), ("AND", outs[1], list(ins))]
        elif kind == "FA":
            a, b, ci = ins
            t, u, v = uid(), uid(), uid()
            out += [("XOR", t, [a, b]), ("XOR", outs[0], [t, ci]), ("AND", u, [a, b]),
                    ("AND", v, [t, ci]), ("OR", outs[1], [u, v])]
        elif kind == "MUX2":
            sel, d0, d1 = ins
            n, p, q = uid(), uid(), uid()
            out += [("NOT", n, [sel]), ("AND", p, [d0, n]), ("AND", q, [d1, sel]), ("OR", outs[0], [p, q])]
        else:
            out.append((kind, outs[0], list(ins)))
    return out


MAX_SCHEMATIC_GATES = 48


def figure_svg(c):
    """Block diagram + gate-level circuit, like a textbook figure. Returns (svg, has_circuit)."""
    ins = [(disp(n), w) for n, w in c["ports"]]
    block = sch.block(c["block_title"], ins, c["block_out"])
    gates = expand_gates(c)
    circ = None
    if len(gates) <= MAX_SCHEMATIC_GATES:
        inputs = [(wire, disp(wire)) for n, w in c["ports"] for wire in bits(n, w)]
        if any(ONE in g[2] for g in gates):
            inputs.append((ONE, "1"))
        outputs = [(c["out_names"][k], c["out"][k]) for k in out_order(c)]
        circ = sch.schematic(inputs, gates, outputs)
    return sch.figure(c["title"], block, circ), circ is not None


# ---------- Graphviz fallback for big circuits ----------
def to_dot(c):
    nl, prod = c["nl"], {}
    lines = ["digraph G {", "rankdir=LR; node [shape=box, fontsize=10];"]
    shapes = {"HA": "box", "FA": "box3d", "MUX2": "trapezium"}
    for k, (kind, outs, ins) in enumerate(nl.cells):
        for w in outs:
            prod[w] = f"c{k}"
        lines.append(f'c{k} [label="{kind}", shape={shapes.get(kind, "ellipse")}];')
    seen = set()
    for k, (kind, outs, ins) in enumerate(nl.cells):
        for w in ins:
            if w in prod:
                lines.append(f"{prod[w]} -> c{k};")
            else:
                if w not in seen:
                    lines.append(f'"{w}" [shape=plaintext];')
                    seen.add(w)
                lines.append(f'"{w}" -> c{k};')
    for i, w in enumerate(c["out"]):
        lines.append(f'"y{i}" [shape=plaintext];')
        lines.append(f'{prod[w]} -> "y{i}";' if w in prod else f'"{w}" -> "y{i}";')
    lines.append("}")
    return "\n".join(lines)


# ---------- Waveforms (from our verified Python model) ----------
def wave_steps(c, max_steps=16):
    total = sum(w for _, w in c["ports"])
    if 2 ** total <= max_steps:
        xs = list(range(2 ** total))
    else:
        rnd = random.Random(7)
        xs = [0] + [rnd.randrange(2 ** total) for _ in range(max_steps - 2)] + [2 ** total - 1]
    return [_unpack(c, x) for x in xs]


def _signals(c, steps):
    sigs = [(n, w, [v[n] for v in steps]) for n, w in c["ports"]]
    sigs.append(("y", c["out_w"], [simulate(c, v) for v in steps]))
    return sigs


def to_vcd(c, steps, step_ns=10):
    sigs = _signals(c, steps)
    ids = [chr(33 + i) for i in range(len(sigs))]
    L = ["$timescale 1ns $end", "$scope module tb $end"]
    for (n, w, _), i in zip(sigs, ids):
        L.append(f"$var wire {w} {i} {n} $end")
    L += ["$upscope $end", "$enddefinitions $end"]
    for t in range(len(steps)):
        L.append(f"#{t * step_ns}")
        for (n, w, vals), i in zip(sigs, ids):
            L.append(f"{vals[t]}{i}" if w == 1 else f"b{vals[t]:0{w}b} {i}")
    L.append(f"#{len(steps) * step_ns}")
    return "\n".join(L)


def wave_svg(c, steps, sw=64, rh=44):
    sigs = _signals(c, steps)
    left, top = 90, 28
    W, H = left + sw * len(steps) + 10, top + rh * len(sigs) + 10
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
         f'viewBox="0 0 {W} {H}" font-family="monospace" font-size="12">',
         f'<rect width="{W}" height="{H}" fill="white"/>']
    for t in range(len(steps) + 1):
        x = left + t * sw
        o.append(f'<line x1="{x}" y1="{top - 6}" x2="{x}" y2="{H - 6}" stroke="#ddd"/>')
        if t < len(steps):
            o.append(f'<text x="{x + 2}" y="{top - 12}" fill="#666" font-size="10">{t * 10}ns</text>')
    for r, (n, w, vals) in enumerate(sigs):
        y0 = top + r * rh
        lab = f"{n}[{w - 1}:0]" if w > 1 else n
        o.append(f'<text x="8" y="{y0 + rh // 2 + 4}" fill="#000">{lab}</text>')
        hi, lo = y0 + 8, y0 + rh - 10
        for t, v in enumerate(vals):
            x1, x2 = left + t * sw, left + (t + 1) * sw
            if w == 1:
                y = hi if v else lo
                o.append(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#0a7" stroke-width="2"/>')
                if t and vals[t - 1] != v:
                    o.append(f'<line x1="{x1}" y1="{hi}" x2="{x1}" y2="{lo}" stroke="#0a7" stroke-width="2"/>')
            else:
                o.append(f'<polygon points="{x1 + 4},{y0 + rh // 2 - 2} {x1 + 8},{hi} {x2 - 8},{hi} '
                         f'{x2 - 4},{y0 + rh // 2 - 2} {x2 - 8},{lo} {x1 + 8},{lo}" fill="#eef6ff" '
                         f'stroke="#27c" stroke-width="1.5"/>')
                o.append(f'<text x="{(x1 + x2) // 2}" y="{y0 + rh // 2 + 2}" text-anchor="middle" '
                         f'fill="#000">{v}</text>')
    o.append("</svg>")
    return "".join(o)


# ---------- Keyword chat understanding (used when no AI key is set) ----------
def detect_kind(t):
    if re.search(r"demux|demultiplex", t):
        return "demux"
    if re.search(r"\bmux\b|multiplexer|selector", t):
        return "mux"
    if re.search(r"encoder", t):
        return "encoder"
    if re.search(r"decoder", t):
        return "decoder"
    if re.search(r"multipl", t):
        return "multiplier"
    if re.search(r"compar", t):
        return "comparator"
    if re.search(r"subtract|minus|\bsub\b", t):
        return "half_subtractor" if "half" in t else "full_subtractor" if "full" in t else "subtractor"
    if re.search(r"\badd", t) and "gate" not in t:
        return "full_adder" if "full" in t else "half_adder" if "half" in t else "adder"
    if re.search(r"\bxnor\b", t):
        return "xnor"
    if re.search(r"\bnand\b", t):
        return "nand"
    if re.search(r"\bnor\b", t):
        return "nor"
    if re.search(r"\bxor\b", t):
        return "xor"
    if re.search(r"inverter|\bnot\b", t):
        return "not"
    if "gate" in t:
        if re.search(r"\band\b", t):
            return "and"
        if re.search(r"\bor\b", t):
            return "or"
    if re.search(r"\bfull\b", t):
        return "full_adder"
    if re.search(r"\bhalf\b", t):
        return "half_adder"
    return None


def parse_size(kind, t):
    m = re.search(r"(\d+)\s*-?\s*(?:to|:|x)\s*-?\s*(\d+)", t)
    if m and kind in ("mux", "encoder", "decoder"):
        return int(m.group(1))
    if m and kind == "demux":
        return int(m.group(2))
    m = re.search(r"(\d+)", t)
    return int(m.group(1)) if m else None


def respond(state, text):
    """state: dict with 'pending' kind. Returns (reply, circuit_or_None)."""
    t = text.lower()
    kind = detect_kind(t) or state.get("pending")
    if not kind:
        return ("Hey! 👋 Tell me what to design: a **half adder**, **full adder**, **half/full subtractor**, "
                "**logic gate** (AND, OR, NAND...), **encoder**, **decoder**, **multiplexer**, "
                "**demultiplexer**, **comparator**, or bigger ones like an **8-bit adder** or a "
                "**4x4 multiplier**.", None)
    build, lo, hi, default = BUILDERS[kind]
    n, note = fix_size(kind, parse_size(kind, t))
    if n is None:
        n = default
    if n is None:
        state["pending"] = kind
        return (f"Sure, a {NAMES[kind]}! " + ASK.get(kind, "How many bits should it be (e.g. 4 or 8)?"), None)
    err = size_ok(kind, n)
    if err:
        state["pending"] = kind
        return (err, None)
    state["pending"] = None
    c = build(n)
    msg = f"Here is your **{c['title']}**: diagram, truth table, Verilog, testbench, waveform and tests."
    return ((note + "\n\n" if note else "") + msg, c)
