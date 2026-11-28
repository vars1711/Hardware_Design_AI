"""Textbook-style drawings (SVG): block diagram + gate-level circuit diagram."""
from html import escape

SERIF = 'font-family="Times New Roman, Times, serif"'
BUB = 9


def _f(v):
    return f"{v:.1f}"


# ---------------------------------------------------------------- gate symbols
def gate_dims(kind, k):
    if kind == "NOT":
        return 45, 36
    h = max(40, 16 * (k - 1) + 24)
    w = {"AND": 52, "NAND": 52 + BUB, "OR": 56, "NOR": 56 + BUB,
         "XOR": 64, "XNOR": 64 + BUB}[kind]
    return w, h


def pin_x(kind, x):
    return x + 4 if kind in ("XOR", "XNOR") else x + (6 if kind in ("OR", "NOR") else 0)


def draw_gate(kind, x, yc, k):
    w, h = gate_dims(kind, k)
    y0, y1 = yc - h / 2, yc + h / 2
    off = 8 if kind in ("XOR", "XNOR") else 0
    bx = x + off
    st = 'fill="white" stroke="black" stroke-width="2"'
    out = []
    if kind == "NOT":
        out.append(f'<polygon points="{_f(bx)},{_f(yc-18)} {_f(bx+36)},{_f(yc)} {_f(bx)},{_f(yc+18)}" {st}/>')
        out.append(f'<circle cx="{_f(bx+40.5)}" cy="{_f(yc)}" r="4.5" {st}/>')
        return "".join(out)
    bub = kind in ("NAND", "NOR", "XNOR")
    bw = w - off - (BUB if bub else 0)
    if kind in ("AND", "NAND"):
        d = (f"M{_f(bx)},{_f(y0)} H{_f(bx+bw-26)} A26,{_f(h/2)} 0 0 1 {_f(bx+bw-26)},{_f(y1)} "
             f"H{_f(bx)} Z")
    else:
        d = (f"M{_f(bx)},{_f(y0)} C{_f(bx+bw*.45)},{_f(y0)} {_f(bx+bw*.85)},{_f(yc-h*.2)} {_f(bx+bw)},{_f(yc)} "
             f"C{_f(bx+bw*.85)},{_f(yc+h*.2)} {_f(bx+bw*.45)},{_f(y1)} {_f(bx)},{_f(y1)} "
             f"C{_f(bx+bw*.28)},{_f(yc+h*.3)} {_f(bx+bw*.28)},{_f(yc-h*.3)} {_f(bx)},{_f(y0)} Z")
    out.append(f'<path d="{d}" {st}/>')
    if off:
        out.append(f'<path d="M{_f(x)},{_f(y1)} C{_f(x+bw*.28)},{_f(yc+h*.3)} {_f(x+bw*.28)},{_f(yc-h*.3)} '
                   f'{_f(x)},{_f(y0)}" fill="none" stroke="black" stroke-width="2"/>')
    if bub:
        out.append(f'<circle cx="{_f(bx+bw+4.5)}" cy="{_f(yc)}" r="4.5" {st}/>')
    return "".join(out)


# ---------------------------------------------------------------- schematic
def schematic(inputs, gates, outputs):
    """inputs: [(wire,label)], gates: [(kind,out_wire,[in_wires])], outputs: [(label,wire)].
    Returns (inner_svg, width, height)."""
    nodes, order = {}, {}

    def add(nid, **kw):
        nodes[nid] = kw
        order[nid] = len(order)

    drv = {}
    for wire, label in inputs:
        add(("in", wire), t="in", label=label, level=0, preds=[])
        drv[wire] = ("in", wire)
    for kind, out, ins in gates:
        drv[out] = ("g", out)
    for kind, out, ins in gates:
        add(("g", out), t="g", kind=kind, wires=list(ins), level=None, preds=[])

    def lvl(nid):
        n = nodes[nid]
        if n["level"] is None:
            n["level"] = 1 + max(lvl(drv[w]) for w in n["wires"])
        return n["level"]

    for nid in list(nodes):
        lvl(nid)
    maxl = max([n["level"] for n in nodes.values()] + [0]) + 1
    # push gates as far right as possible (ALAP) so gates feeding the same sink line up in one column
    succ = {}
    for nid, n in nodes.items():
        if n["t"] == "g":
            for w in n["wires"]:
                succ.setdefault(drv[w], []).append(nid)
    for o in outputs:
        succ.setdefault(drv[o[1]], []).append(("out", None))
    for nid in sorted([i for i in nodes if nodes[i]["t"] == "g"], key=lambda i: -nodes[i]["level"]):
        lv = [maxl if sn == ("out", None) else nodes[sn]["level"] for sn in succ.get(nid, [])]
        if lv:
            nodes[nid]["level"] = max(nodes[nid]["level"], min(lv) - 1)
    for i, (label, wire) in enumerate(outputs):
        add(("out", i), t="out", label=label, wires=[wire], level=maxl, preds=[])

    def tap(src, sink_level):
        prev = src
        for l in range(nodes[src]["level"] + 1, sink_level):
            did = ("d", src, l)
            if did not in nodes:
                add(did, t="d", level=l, preds=[prev])
            prev = did
        return prev

    for nid in [n for n in list(nodes) if nodes[n]["t"] in ("g", "out")]:
        n = nodes[nid]
        n["preds"] = [tap(drv[w], n["level"]) for w in n["wires"]]

    levels = [[] for _ in range(maxl + 1)]
    for nid in sorted(nodes, key=lambda i: order[i]):
        levels[nodes[nid]["level"]].append(nid)

    def height(nid):
        n = nodes[nid]
        return gate_dims(n["kind"], len(n["preds"]))[1] if n["t"] == "g" else 0

    y = {}
    for i, nid in enumerate(levels[0]):
        y[nid] = 30 + 46 * i
    for L in range(1, maxl + 1):
        want = {nid: sum(y[p] for p in nodes[nid]["preds"]) / len(nodes[nid]["preds"]) for nid in levels[L]}
        seq = sorted(levels[L], key=lambda i: (want[i], order[i]))
        prev = None
        for nid in seq:
            yy = want[nid]
            if prev is not None:
                yy = max(yy, y[prev] + max(24, (height(prev) + height(nid)) / 2 + 14))
            y[nid] = yy
            prev = nid
    top = min(y[n] - height(n) / 2 for n in nodes)
    for n in y:
        y[n] += 22 - top

    # pins and edges
    edges = []  # (src, dst, pin_y)
    for nid, n in nodes.items():
        if n["t"] == "in":
            continue
        preds = n["preds"]
        k = len(preds)
        if n["t"] == "g":
            idx = sorted(range(k), key=lambda i: y[preds[i]])
            pys = {}
            for j, i in enumerate(idx):
                pys[i] = y[nid] + (j - (k - 1) / 2) * 16
            for i, p in enumerate(preds):
                edges.append((p, nid, pys[i]))
        else:
            edges.append((preds[0], nid, y[nid]))

    def width(nid):
        n = nodes[nid]
        if n["t"] == "in":
            return 9 * len(n["label"]) + 30
        if n["t"] == "out":
            return 30 + 9 * len(n["label"]) + 6
        if n["t"] == "g":
            return gate_dims(n["kind"], len(n["preds"]))[0]
        return 10

    colw = [max([width(n) for n in lv] + [10]) for lv in levels]
    jog = [dict() for _ in range(maxl + 1)]
    for s, d, py in edges:
        if abs(y[s] - py) > 0.6:
            jog[nodes[s]["level"]][s] = y[s]
    xl = [10]
    for L in range(maxl):
        xl.append(xl[L] + colw[L] + 26 + 9 * len(jog[L]))
    chan = {}
    for L in range(maxl + 1):
        for i, s in enumerate(sorted(jog[L], key=lambda a: jog[L][a])):
            chan[s] = xl[L] + colw[L] + 12 + 9 * i

    def xout(nid):
        n = nodes[nid]
        L = n["level"]
        if n["t"] == "d":
            return xl[L] + colw[L]
        return xl[L] + width(nid)

    outdeg = {}
    for s, d, py in edges:
        outdeg[s] = outdeg.get(s, 0) + 1
    wires, dots, body = [], [], []
    for s, d, py in edges:
        sx, sy = xout(s), y[s]
        dn = nodes[d]
        dx = xl[dn["level"]]
        if dn["t"] == "g":
            dx = pin_x(dn["kind"], dx)
        if abs(sy - py) <= 0.6:
            wires.append(f'<polyline points="{_f(sx)},{_f(sy)} {_f(dx)},{_f(py)}"/>')
        else:
            xc = chan[s]
            wires.append(f'<polyline points="{_f(sx)},{_f(sy)} {_f(xc)},{_f(sy)} {_f(xc)},{_f(py)} {_f(dx)},{_f(py)}"/>')
            if outdeg[s] > 1:
                dots.append(f'<circle cx="{_f(xc)}" cy="{_f(sy)}" r="3.3" fill="black"/>')
    for nid, n in nodes.items():
        L = n["level"]
        if n["t"] == "g":
            body.append(draw_gate(n["kind"], xl[L], y[nid], len(n["preds"])))
        elif n["t"] == "in":
            body.append(f'<text x="{_f(xl[L])}" y="{_f(y[nid]+5)}" {SERIF} font-size="17">{escape(n["label"])}</text>')
            has = any(s == nid for s, _, _ in edges)
            if has:
                tx = xl[L] + 9 * len(n["label"]) + 6
                wires.append(f'<polyline points="{_f(tx)},{_f(y[nid])} {_f(xout(nid))},{_f(y[nid])}"/>')
        elif n["t"] == "d":
            wires.append(f'<polyline points="{_f(xl[L])},{_f(y[nid])} {_f(xl[L]+colw[L])},{_f(y[nid])}"/>')
        elif n["t"] == "out":
            wires.append(f'<polyline points="{_f(xl[L])},{_f(y[nid])} {_f(xl[L]+22)},{_f(y[nid])}"/>')
            body.append(f'<text x="{_f(xl[L]+28)}" y="{_f(y[nid]+5)}" {SERIF} font-size="17">{escape(n["label"])}</text>')
    W = xl[-1] + colw[-1] + 14
    H = max(y[n] + height(n) / 2 for n in nodes) + 22
    inner = ('<g fill="none" stroke="black" stroke-width="1.8">' + "".join(wires) + "</g>"
             + "".join(dots) + "".join(body))
    return inner, W, H


# ---------------------------------------------------------------- block diagram
def block(title, ins, outs):
    """ins/outs: [(label, width)]. Returns (inner_svg, width, height)."""
    lab = lambda l, w: f"{l}[{w-1}:0]" if w > 1 else l
    n = max(len(ins), len(outs), 1)
    H = max(96, 44 * n + 24)
    li = [lab(*p) for p in ins]
    lo = [lab(*p) for p in outs]
    ax0 = 10 + 9 * max([len(s) for s in li] + [1]) + 8
    bx, bw = ax0 + 52, 120
    ex = bx + bw + 52
    W = ex + 8 + 9 * max([len(s) for s in lo] + [1]) + 10
    o = [f'<rect x="{bx}" y="8" width="{bw}" height="{H-16}" fill="white" stroke="black" stroke-width="2"/>']
    lines = title.split("\n")
    for i, t in enumerate(lines):
        yy = H / 2 + (i - (len(lines) - 1) / 2) * 24 + 6
        o.append(f'<text x="{bx+bw/2}" y="{_f(yy)}" text-anchor="middle" {SERIF} font-size="20">{escape(t)}</text>')

    def arrow(x1, x2, yy):
        return (f'<line x1="{x1}" y1="{_f(yy)}" x2="{x2-1}" y2="{_f(yy)}" stroke="black" stroke-width="1.8"/>'
                f'<polygon points="{x2},{_f(yy)} {x2-9},{_f(yy-4.5)} {x2-9},{_f(yy+4.5)}" fill="black"/>')

    for i, s in enumerate(li):
        yy = H * (i + 1) / (len(li) + 1)
        o.append(f'<text x="{ax0-6}" y="{_f(yy+5)}" text-anchor="end" {SERIF} font-size="17">{escape(s)}</text>')
        o.append(arrow(ax0, bx, yy))
    for i, s in enumerate(lo):
        yy = H * (i + 1) / (len(lo) + 1)
        o.append(arrow(bx + bw, ex, yy))
        o.append(f'<text x="{ex+8}" y="{_f(yy+5)}" {SERIF} font-size="17">{escape(s)}</text>')
    return "".join(o), W, H


# ---------------------------------------------------------------- figure
def figure(title, block_part, sch_part=None, fig_no=1):
    bi, bw, bh = block_part
    gap, m = 70, 20
    if sch_part:
        si, sw, sh = sch_part
        mh = max(bh, sh)
        W = m + bw + gap + sw + m
        parts = [f'<g transform="translate({m},{_f(m+(mh-bh)/2)})">{bi}</g>',
                 f'<g transform="translate({m+bw+gap},{_f(m+(mh-sh)/2)})">{si}</g>',
                 f'<text x="{m+bw/2}" y="{_f(m+mh+30)}" text-anchor="middle" {SERIF} font-size="18">Block Diagram</text>',
                 f'<text x="{m+bw+gap+sw/2}" y="{_f(m+mh+30)}" text-anchor="middle" {SERIF} font-size="18">Circuit Diagram</text>']
    else:
        mh = bh
        W = m + bw + m
        parts = [f'<g transform="translate({m},{m})">{bi}</g>',
                 f'<text x="{m+bw/2}" y="{_f(m+mh+30)}" text-anchor="middle" {SERIF} font-size="18">Block Diagram</text>']
    W = max(W, 300)
    H = m + mh + 90
    parts.append(f'<text x="{W/2}" y="{_f(m+mh+68)}" text-anchor="middle" {SERIF} font-size="20">'
                 f'Figure {fig_no} - {escape(title)}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_f(W)}" height="{_f(H)}" viewBox="0 0 {_f(W)} {_f(H)}">'
            f'<rect width="100%" height="100%" fill="white"/>' + "".join(parts) + "</svg>")
