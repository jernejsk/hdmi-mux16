#!/usr/bin/env python3
"""HDMI-MUX16 main board: placement and scripted TMDS routing.

python3 gen/main_pcb.py     (rebuilds hw/main/hdmi-mux16.kicad_pcb from the schematic)
The right half of the tree is the 180 degree rotation of the left half about the board centre:
its placement and TMDS copper are generated from the left half (IN n <-> IN 15-n).
"""
import math
import os
import sys

GEN = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, GEN)
import pcbnew  # noqa: E402
from pcbbase import B, F, IN1, IN2, Pcb, read_netlist  # noqa: E402
from main_place import place_all  # noqa: E402
from place import HOLE_PITCH  # noqa: E402
from main_route import gnd_fanout  # noqa: E402
from project import write_project  # noqa: E402
from tmds import SEP, T225, Bundle, Line, length, unit  # noqa: E402

HW = os.path.normpath(os.path.join(GEN, '..', 'hw', 'main'))
PRJ = os.path.join(HW, 'hdmi-mux16')
SHEETS = {'Power': 'power.kicad_sch', 'USB': 'usb.kicad_sch', 'MCU': 'mcu.kicad_sch',
          'Inputs left': 'in_l.kicad_sch', 'Inputs right': 'in_r.kicad_sch', 'Tree left': 'tree_l.kicad_sch',
          'Tree right': 'tree_r.kicad_sch', 'Core': 'core.kicad_sch', 'Outputs': 'out.kicad_sch'}

W, H = 128.0, 180.5
CONN_X = 7.9                 # HDMI footprint origin from the edge (mouth flush with the edge)
CONN_Y0, CONN_P = 15.0, 21.0
PAD_X = CONN_X + 3.36        # signal pad centre line (left side)
X1, X2, X3 = 25.6, 39.6, 53.55
Y4, YT, YD = 79.0, 62.5, 44.5
PITCH = 1.2                  # pair pitch in bundles (gap 0.55)
P_LO, P_HI = 1.15, 1.15       # pitch at S-turn corners (inter-pair skew trick, see route_s)
LANES = ('CK', 'D0', 'D1', 'D2')       # top to bottom at a left-edge connector


def cy(k):
    return CONN_Y0 + CONN_P * k


def y1(j):
    return cy(2 * j) + 12.25


def y2(j):
    return (y1(2 * j) + y1(2 * j + 1)) / 2


Y3 = (y2(0) + y2(1)) / 2


def r180(x, y):
    return W - x, H - y


class Main(Pcb):
    def ref(self, net, pin=None, prefix=None):
        for r, p in self.refs_on(net):
            if (pin is None or p == pin) and (prefix is None or r.startswith(prefix)):
                return r
        raise KeyError((net, pin))

    def mux(self, com):
        return self.ref(com + '_D2P', '5')

    def tmds_pads(self, ref, port):
        """{(lane, 'P'|'N'): (x, y)} of a TS3DV642 port ('com', 'A', 'B') or HDMI connector ('J')."""
        from blocks import LANES as CH, TS_A, TS_B, TS_COM, HDMI_SIG
        out = {}
        if port == 'J':
            for num, sig in HDMI_SIG.items():
                if sig[-1] in 'PN' and sig[:2] in CH:
                    out[(sig[:2], sig[-1])] = self.pad(ref, num)
            return out
        tab = {'com': TS_COM, 'A': TS_A, 'B': TS_B}[port]
        for k, (p, n) in tab.items():
            out[(CH[k], 'P')] = self.pad(ref, p)
            out[(CH[k], 'N')] = self.pad(ref, n)
        return out


def offsets(line, pads, nets_of):
    """start offsets of pads relative to the first point/direction of line"""
    x0, y0 = line.pts[0]
    u = line.u[0]
    n = (u[1], -u[0])
    return {k: (x - x0) * n[0] + (y - y0) * n[1] for k, (x, y) in pads.items()}


def end_offsets(line, pads):
    x0, y0 = line.pts[-1]
    u = line.u[-1]
    n = (u[1], -u[0])
    return {k: (x - x0) * n[0] + (y - y0) * n[1] for k, (x, y) in pads.items()}


def make_bundle(pts, start_pads, prefix_nets, order):
    line = Line(pts)
    so = offsets(line, start_pads, None)
    pairs = []
    for lane in order:
        pairs.append((prefix_nets(lane, 'P'), prefix_nets(lane, 'N'), so[(lane, 'P')], so[(lane, 'N')]))
    return Bundle(pts, pairs), so


def finish_end(bd, end_pads, order, lead=0.9, fan=False):
    """jog pair centres, then P/N, onto the end pads, ending `lead` mm before the pad centre.
    fan: all pairs move over one length (gaps between pairs open evenly near the pads)"""
    import copy
    line = bd.line
    eo = end_offsets(line, end_pads)
    s_end = line.len
    tgt = [((eo[(l, 'P')] + eo[(l, 'N')]) / 2) for l in order]

    def apply(b, s):
        s = b.fan_to(s, tgt) if fan else b.centres_to(s, tgt)
        s1 = s
        for l, (cp, cn) in zip(order, b.pairs):
            for c, pol in ((cp, 'P'), (cn, 'N')):
                d = abs(eo[(l, pol)] - c.o)
                c.jog(s, eo[(l, pol)])
                s1 = max(s1, s + d)
        return s1

    trial = copy.deepcopy(bd)
    s0 = max(c.bp[-1][0] for c in bd.conds())
    need = apply(trial, s0) - s0
    s = s_end - lead - need
    if len(line.pts) > 2:
        k = len(line.pts) - 2
        rmin = line.s[k] + max(line.retreat(k, c.o) for c in bd.conds()) + 0.05
        if s < rmin:
            raise ValueError('final straight too short: %.2f < %.2f' % (s, rmin))
    if s < s0 - 1e-9:
        raise ValueError('no room to finish: %.2f < %.2f' % (s, s0))
    apply(bd, s)
    return eo


def chamfer(pts, cs):
    """cut every interior vertex k by cs[k-1] along both adjacent segments"""
    out = [pts[0]]
    for k in range(1, len(pts) - 1):
        (x0, y0), (x1, y1), (x2, y2) = pts[k - 1], pts[k], pts[k + 1]
        c = cs[k - 1]
        a = math.hypot(x1 - x0, y1 - y0)
        b = math.hypot(x2 - x1, y2 - y1)
        out.append((x1 - (x1 - x0) / a * c, y1 - (y1 - y0) / a * c))
        out.append((x1 + (x2 - x1) / b * c, y1 + (y2 - y1) / b * c))
    out.append(pts[-1])
    return out


def centre(pads):
    xs = [p[0] for p in pads.values()]
    ys = [p[1] for p in pads.values()]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def spread(p):
    return [(1.5 - i) * p for i in range(4)]


def jog_need(cur, tgt):
    """arc length a staggered centres_to() from pair centres cur to tgt takes (P/N at SEP)"""
    b = Bundle([(0, 0), (100, 0)], [('p', 'n', c + SEP / 2, c - SEP / 2) for c in cur])
    return b.centres_to(0.0, tgt)


def route_s(start, end, net, p1, p2, prep=None, lead1=0.75, fan=None, nfan=3, x0=0.0):
    """S-shaped bundle from start pads (leaving +x) to end pads (entered +x): east, a diagonal as
    straight as the end zones allow, east. Each turn is chamfered into two kinks. Pair pitch is p1
    at the first turn and p2 at the second: a pitch difference trades inter-pair skew between the
    two turns. prep(bd) does the moves next to the start pads and returns the arc length after
    them (default: spread to p1 from 1.35 mm). fan: extra length per lane (LANES order) added on
    the diagonal by nfan staggered sideways excursions towards the side of the longest extra.
    x0: extra straight before the first turn, room for the sideband escapes inside the turn."""
    xs, ys = centre(start)
    xe, ye = centre(end)
    prep = prep or (lambda bd: bd.centres_to(1.35, spread(p1)))
    dry, _ = make_bundle([(xs, ys), (xs + 100, ys)], start, net, LANES)
    s0 = prep(dry)
    om1 = max(abs(c.o) for c in dry.conds())
    om2 = 1.5 * p2 + SEP / 2
    tgt = [-((end[(l, 'P')][1] + end[(l, 'N')][1]) / 2 - ye) for l in LANES]
    dfin = jog_need(spread(p2), tgt)
    th = math.radians(60)
    for _ in range(4):
        t4 = math.tan(th / 4)
        c1 = (0.25 + 2 * om1 * t4) / (2 * math.cos(th / 2))
        c2 = (0.25 + 2 * om2 * t4) / (2 * math.cos(th / 2))
        xa = xs + s0 + om1 * t4 + 0.25 + c1 + x0
        xb = xe - lead1 - dfin - om2 * t4 - 0.25 - c2
        th = math.atan2(abs(ye - ys), xb - xa)
    if xb < xa:
        raise ValueError("S too narrow: %.2f (s0 %.2f om %.2f %.2f c %.2f %.2f th %.1f dfin %.2f)" % (xb - xa, s0, om1, om2, c1, c2, math.degrees(th), dfin))
    pts = chamfer([(xs, ys), (xa, ys), (xb, ye), (xe, ye)], [c1, c2])
    bd, _ = make_bundle(pts, start, net, LANES)
    s = prep(bd)
    _, s = bd.compensate([1, 2], after=s)
    s = bd.centres_to(s + 0.3, spread(p2))
    if fan and max(fan) > 0.05:
        side = 1 if fan[0] > fan[-1] else -1
        h = [e / (2 * (math.sqrt(2) - 1) * nfan) for e in fan]
        base = spread(p2)
        for _ in range(nfan):
            s = bd.centres_to(s + 0.3, [b + side * hh for b, hh in zip(base, h)])
            s = bd.centres_to(s + 0.3, base)
    a, _ = bd.compensate([3, 4])
    if a < s + 0.3:
        raise ValueError('diagonal too short for the pitch change and compensation')
    finish_end(bd, end, LANES, lead=lead1)
    return bd


def route_l(start, end, net, p, lead0=1.35, lead1=0.75):
    """L-shaped bundle: straight out of the start pads, one chamfered turn, straight into the end
    pads. The corner is where the start pads' centre line meets the end pads' centre line."""
    xs, ys = centre(start)
    xe, ye = centre(end)
    d0 = unit(*[e - s for s, e in zip((xs, ys), (xe, ye))])
    dry_end = [(xs, ys)]
    # corner: start direction is perpendicular to the start pad row, end direction to the end row
    sx = [q[0] for q in start.values()]
    if max(sx) - min(sx) < 0.01:          # start row vertical -> leave horizontally
        v = (xe, ys)
    else:
        v = (xs, ye)
    a = math.hypot(v[0] - xs, v[1] - ys)
    b = math.hypot(xe - v[0], ye - v[1])
    om = 1.5 * p + SEP / 2
    t4 = math.tan(math.radians(22.5))
    c = (0.25 + 2 * om * t4) / (2 * math.cos(math.radians(45)))
    pts = chamfer([(xs, ys), v, (xe, ye)], [c])
    bd, _ = make_bundle(pts, start, net, LANES)
    s = bd.centres_to(lead0, spread(p))
    if s + om * t4 + 0.25 > a - c:
        raise ValueError('L: first leg too short (%.2f > %.2f)' % (s + om * t4 + 0.25, a - c))
    _, s = bd.compensate([1, 2], after=s)
    finish_end(bd, end, LANES, lead=lead1)
    return bd


def emit(pcb, bd, layer=F, xform=None, netmap=None):
    """add the bundle's tracks; optionally transformed (right half) with renamed nets"""
    out = {}
    for c in bd.conds():
        pts = c.points(bd.line)
        net = c.net
        if xform:
            pts = [xform(*p) for p in pts]
        if netmap:
            net = netmap(net)
        pcb.track(net, pts, layer, 0.15)
        out[net] = length(pts)
    return out


# ---------------------------------------------------------------- placement

def place_tree(pcb):
    pl = []          # (ref, x, y, rot) for the left half
    for k in range(8):
        pl.append(('J%d' % (100 + k), CONN_X, cy(k), 270))
    for j in range(4):
        pl.append((pcb.mux('M1L%d' % j), X1, y1(j), 180))
    for j in range(2):
        pl.append((pcb.mux('M2L%d' % j), X2, y2(j), 180))
    pl.append((pcb.mux('M3L'), X3, Y3, 180))
    for ref, x, y, r in pl:
        pcb.put(ref, x, y, r)
    # right half: rotate
    for k in range(8):
        x, y = r180(CONN_X, cy(7 - k))
        pcb.put('J%d' % (108 + k), x, y, 90)
    for j in range(4):
        x, y = r180(X1, y1(3 - j))
        pcb.put(pcb.mux('M1R%d' % j), x, y, 0)
    for j in range(2):
        x, y = r180(X2, y2(1 - j))
        pcb.put(pcb.mux('M2R%d' % j), x, y, 0)
    x, y = r180(X3, Y3)
    pcb.put(pcb.mux('M3R'), x, y, 0)
    pcb.put(pcb.mux('MUX'), W / 2, Y4, 270)
    pcb.put(pcb.ref('RD_D2P', '40'), W / 2 + 0.2, YT, 0)
    pcb.put(pcb.mux('RD'), W / 2, YD, 90)


def right_net(net):
    """left-half net -> its rotated right-half counterpart"""
    import re
    m = re.match(r'IN(\d+)_(.*)', net)
    if m:
        return 'IN%d_%s' % (15 - int(m.group(1)), m.group(2))
    m = re.match(r'M1L(\d)_(.*)', net)
    if m:
        return 'M1R%d_%s' % (3 - int(m.group(1)), m.group(2))
    m = re.match(r'M2L(\d)_(.*)', net)
    if m:
        return 'M2R%d_%s' % (1 - int(m.group(1)), m.group(2))
    m = re.match(r'M3L_(.*)', net)
    if m:
        return 'M3R_' + m.group(1)
    return net


# ---------------------------------------------------------------- TMDS: connector -> L1

IDENT = (lambda x, y: (x, y))


def route_conn(pcb, cref, prefix, end, p1, p2, fwd=IDENT, inv=IDENT, rot=0, copies=((IDENT, 0, None),)):
    """Bundle from HDMI receptacle cref into the board, through the two flow-through ESD footprints
    of `prefix`, to the `end` pads. fwd/inv map board <-> a local frame where the bundle leaves the
    receptacle heading +x, rot is that frame's rotation (degrees). copies: (xform, extra rotation,
    netmap) for every emitted instance."""
    loc = lambda pads: {k: fwd(*v) for k, v in pads.items()}  # noqa: E731
    jp = loc(pcb.tmds_pads(cref, 'J'))
    net = lambda l, p: '%s_%s%s' % (prefix, l, p)  # noqa: E731
    gpads = [fwd(*pcb.pad(cref, num)) for num in ('2', '5', '8', '11')]
    tpd = (pcb.ref(prefix + '_D0P', '1', 'D'), pcb.ref(prefix + '_D2P', '1', 'D'))   # (CK, D0) and (D1, D2)
    placed = []

    def prep(bd):
        s = bd.pair_to(2.0, None)
        st = s + 0.6
        x0, y0 = bd.line.pts[0]
        del placed[:]
        for ref, (a, b) in zip(tpd, ((0, 1), (2, 3))):
            oc = sum(c.o for c in bd.pairs[a] + bd.pairs[b]) / 4
            placed.append((ref, x0 + st, y0 - oc))
        return bd.centres_to(st + 1.15, spread(PITCH))

    bd = route_s(jp, loc(end), net, p1, p2, prep=prep)
    rep = {}
    for xf, r_extra, netmap in copies:
        tob = lambda x, y: xf(*inv(x, y))  # noqa: E731
        for x, y in gpads:
            pcb.track('GND', [tob(x, y), tob(x + 1.65, y)], F, 0.2)
            pcb.via('GND', *tob(x + 1.65, y))
        for ref, x, y in placed:
            r = ref if netmap is None else pcb.ref(netmap(pcb.net_of(ref, '1')), '1')
            pcb.put(r, *tob(x, y), (180 + rot + r_extra) % 360)
            g = [pcb.pad(r, '3'), pcb.pad(r, '8')]
            pcb.track('GND', g, F, 0.2)
            gx, gy = tob(x + 0.9, y)
            near = min(g, key=lambda q: math.hypot(q[0] - gx, q[1] - gy))
            pcb.track('GND', [near, (gx, gy)], F, 0.2)
            pcb.via('GND', gx, gy)
        rep.update(emit(pcb, bd, xform=tob, netmap=netmap))
    return rep


def route_conn_l1(pcb, j, upper, report, both=True):
    k = 2 * j + (0 if upper else 1)
    end = pcb.tmds_pads(pcb.mux('M1L%d' % j), 'B' if upper else 'A')
    copies = ((IDENT, 0, None), (r180, 180, right_net)) if both else ((IDENT, 0, None),)
    report.update(route_conn(pcb, 'J%d' % (100 + k), 'IN%d' % k, end, PITCH, PITCH, copies=copies))


def port_of(pcb, prefix):
    """(mux ref, port) whose port pads carry the TMDS nets `prefix`_*"""
    from blocks import TS_A, TS_B
    for r, pin in pcb.refs_on(prefix + '_D2P'):
        for port, tab in (('A', TS_A), ('B', TS_B)):
            if pin == tab[0][0]:
                return r, port
    raise KeyError(prefix)


def route_tree_s(pcb, src, report, fans=None, halves=(0, 1)):
    """S bundle from mux src (left half) common port to the next level, plus its right copy.
    fans: {half: per-lane extra} for the inter-pair compensation"""
    dst, port = port_of(pcb, src)
    start = pcb.tmds_pads(pcb.mux(src), 'com')
    end = pcb.tmds_pads(dst, port)
    right = centre(end)[1] > centre(start)[1]          # first turn is a right turn
    net = lambda l, p: '%s_%s%s' % (src, l, p)  # noqa: E731
    for half in halves:
        hi_first = right != bool(half)                   # left half: right turns at P_HI
        p1, p2 = (P_HI, P_LO) if hi_first else (P_LO, P_HI)
        bd = route_s(start, end, net, p1, p2, fan=(fans or {}).get(half), x0=X0_TURN)
        if half == 0:
            report.update(emit(pcb, bd))
        else:
            report.update(emit(pcb, bd, xform=r180, netmap=right_net))


def route_l3_l4(pcb, report):
    l4 = pcb.mux('MUX')
    for src in ('M3L', 'M3R'):
        dst, port = port_of(pcb, src)
        assert dst == l4
        net = lambda l, p, src=src: '%s_%s%s' % (src, l, p)  # noqa: E731
        bd = route_l(pcb.tmds_pads(pcb.mux(src), 'com'), pcb.tmds_pads(l4, port), net, P_LO, lead0=2.35)
        report.update(emit(pcb, bd))


XO_PITCH = 2.5                 # lane pitch in the L4 -> TDP0604 crossover row
DMX_SH0 = (0.45, 0.45, 0.45, -0.45)   # TDP0604 -> demux pair shifts (gap D0/CK for the HPD_IN via)
DMX_LEAD = 2.0                 # straight into the demux common pads
TDP_LEAD = 0.75                 # straight into the TDP0604 input pads
L4_LEAD = 2.9                  # L4 -> TDP0604: straight out of L4 before spreading to XO_PITCH


def crossover(pcb, x, y, pnet, nnet, t1=0.5):
    """Swap P (east, x + 0.25) and N (west) of one lane heading north from y. Each conductor makes
    one excursion to B.Cu of equal length: P dives first and crosses under N's top-layer diagonal,
    N dives after the crossing. Returns (lengths {net: (top, bottom)}, y at the cell end, GND via
    positions)."""
    a, d = 0.4, 0.8                        # via offset from the lane centre, P's diagonal span
    y1 = y - t1
    l4 = d * math.sqrt(2)
    vp1, vp2 = (x + a, y1), (x - a, y1 - d)
    vn1, vn2 = (x + a, y1 - d), (x + a, y1 - d - l4)
    ye = vn2[1] - 0.15
    jg = 0.15
    ptop = [[(x + 0.25, y), (x + 0.25 + jg, y - jg), vp1], [vp2, (x - a, vn2[1]), (x - 0.25, ye)]]
    ntop = [[(x - 0.25, y), (x - 0.25, y1 - (a - 0.25)), vn1], [vn2, (x + 0.25, ye)]]
    for net, tops, bot in ((pnet, ptop, [vp1, vp2]), (nnet, ntop, [vn1, vn2])):
        for seg in tops:
            pcb.track(net, seg, F, 0.15)
        pcb.track(net, bot, B, 0.15)
        for v in bot:
            pcb.via(net, *v)
    lens = {pnet: (sum(length(t) for t in ptop), l4), nnet: (sum(length(t) for t in ntop), l4)}
    g = XO_PITCH / 2                        # midway between lanes: >= 0.5 mm from the copper of both
    gnd = [(x + g, y1 - 0.6), (x + g, vn2[1]), (x - g, vp2[1])]
    return lens, ye, gnd


def gap_escape(pcb, bd, ref, pin, a, b, back=False, gap=1.0, dmin=0.85):
    """track from pad `pin` along the midline between pairs a and b of bd to the first via site:
    pair centrelines >= gap apart, >= dmin from the pad (inside the pin field). back: bd ends at
    the pad"""
    lo = lambda q: min(c.value(q) for c in bd.pairs[a])  # noqa: E731
    hi = lambda q: max(c.value(q) for c in bd.pairs[b])  # noqa: E731
    q0 = q = bd.line.len if back else 0.0
    pts = [pcb.pad(ref, pin)]
    while abs(q - q0) < dmin or lo(q) - hi(q) < gap:
        q += -0.05 if back else 0.05
        if abs(q - q0) > 4.0:
            raise ValueError('no via site for %s.%s' % (ref, pin))
        pts.append(bd.line.at(q, (lo(q) + hi(q)) / 2))
    pts = [p for k, p in enumerate(pts) if k in (0, len(pts) - 1) or
           abs((pts[k + 1][0] - p[0]) * (p[1] - pts[k - 1][1]) - (p[0] - pts[k - 1][0]) * (pts[k + 1][1] - p[1])) > 1e-6]
    net = pcb.net_of(ref, pin)
    pcb.track(net, pts, F, 0.15)
    pcb.via(net, *pts[-1])


def route_l4_tdp(pcb, report):
    from blocks import TDP_IN_SWAP
    l4 = pcb.mux('MUX')
    tdp = pcb.ref('MUX_HPD', '11')
    start = pcb.tmds_pads(l4, 'com')
    end = {}
    for lane, (pp, pn) in TDP_IN_SWAP.items():
        end[(lane, 'P')] = pcb.pad(tdp, pp)
        end[(lane, 'N')] = pcb.pad(tdp, pn)
    xs, ys = centre(start)
    xe, ye = centre(end)
    net = lambda l, p: 'MUX_%s%s' % (l, p)  # noqa: E731
    lanes_o = [1.5 * XO_PITCH - i * XO_PITCH for i in range(4)]
    # piece A: straight out past the L4 sideband escapes, then spread to the crossover pitch
    bd, _ = make_bundle([(xs, ys), (xs, ys - 20)], start, net, LANES)
    s = bd.centres_to(L4_LEAD, lanes_o)
    s += 0.2
    ya = ys - s
    for c in bd.conds():
        c.hold(s)
    pa = {}
    for c in bd.conds():
        pts = c.points(Line([(xs, ys), (xs, ya)]))
        pcb.track(c.net, pts, F, 0.15)
        pa[c.net] = length(pts)
    # crossover row
    gnd = set()
    tot = dict(pa)
    yb = None
    for lane, o in zip(LANES, lanes_o):
        lens, yb, g = crossover(pcb, xs - o, ya, net(lane, 'P'), net(lane, 'N'))
        for k, (t, b) in lens.items():
            tot[k] += t + b
        gnd.update((round(px, 3), round(py, 3)) for px, py in g)
    kept = []
    for g in sorted(gnd):                       # neighbouring lanes may want one in the same place
        if all(math.hypot(g[0] - k[0], g[1] - k[1]) >= HOLE_PITCH for k in kept):
            kept.append(g)
            pcb.via('GND', *g)
    # piece B: P now west of N; converge onto the TDP0604 inputs
    mid = {}
    for lane, o in zip(LANES, lanes_o):
        mid[(lane, 'P')] = (xs - o - 0.25, yb)
        mid[(lane, 'N')] = (xs - o + 0.25, yb)
    bd = Bundle([(xs, yb), (xs, ye)], [(net(l, 'P'), net(l, 'N'), offsets(Line([(xs, yb), (xs, ye)]), mid, None)[(l, 'P')],
                                         offsets(Line([(xs, yb), (xs, ye)]), mid, None)[(l, 'N')]) for l in LANES])
    # the crossover leaves P 0.124 mm longer: one bump on N
    for (cp, cn) in bd.pairs:
        cn.bump(0.2, 0.12, -1)
        cp.hold(0.2 + 0.35)
    finish_end(bd, end, LANES, lead=TDP_LEAD, fan=True)
    for c in bd.conds():
        pts = c.points(bd.line)
        pcb.track(c.net, pts, F, 0.15)
        tot[c.net] += length(pts)
    for pin, a, b in (('11', 0, 1), ('14', 1, 2), ('17', 2, 3)):     # pins between the input pairs
        gap_escape(pcb, bd, tdp, pin, a, b, back=True)
    report.update(tot)


X0_TURN = 2.0                  # extra straight before the first turn of a tree S (sideband escapes)
OUT_DX = 13.0                  # OUT-A / OUT-B centre offset from the board centre line


def place_outputs(pcb):
    for port, sx in (('OUTA', -1), ('OUTB', 1)):
        ref = pcb.ref(port + '_D2P', '1', 'J')
        pcb.put(ref, W / 2 + sx * OUT_DX, CONN_X, 180)
        # centre the TMDS pad group (pins 1-12) on W/2 -+ OUT_DX
        d = centre(pcb.tmds_pads(ref, 'J'))[0] - pcb.pos(ref)[0]
        pcb.put(ref, W / 2 + sx * OUT_DX - d, CONN_X, 180)


def route_tdp_demux(pcb, report, strap_gaps=False):
    """strap_gaps: also open gaps for vias of TDP0604 pins 35 / 38 (Phase 0 strap footprints)"""
    from blocks import TDP_OUT
    tdp = pcb.ref('MUX_HPD', '11')
    dmx = pcb.mux('RD')
    start = {}
    for lane, (pp, pn) in TDP_OUT.items():
        start[(lane, 'P')] = pcb.pad(tdp, pp)
        start[(lane, 'N')] = pcb.pad(tdp, pn)
    end = pcb.tmds_pads(dmx, 'com')
    xs, ys = centre(start)
    xe, ye = centre(end)
    net = lambda l, p: 'RD_%s%s' % (l, p)  # noqa: E731
    order = ('D2', 'D1', 'D0', 'CK')         # west to east, heading north
    bd, so = make_bundle([(xs, ys), (xs, ye)], start, net, order)
    # open a gap between D0 and CK for the HPD_IN escape via (TDP pin 32)
    cur = [(cp.o + cn.o) / 2 for cp, cn in bd.pairs]
    sh0 = DMX_SH0
    sh = (1.35, 0.45, -0.45, -1.35) if strap_gaps else sh0
    s = bd.centres_to(0.75, [o + d for o, d in zip(cur, sh)])
    gaps = (('38', 0, 1), ('35', 1, 2), ('32', 2, 3)) if strap_gaps else (('32', 2, 3),)
    for pin, a, b in gaps:
        gap_escape(pcb, bd, tdp, pin, a, b)
    for c in bd.conds():
        c.hold(s + 0.9)
    if strap_gaps:          # back to the main board's bundle before the demux
        s = bd.centres_to(s + 0.9, [o + d for o, d in zip(cur, sh0)])
    finish_end(bd, end, order, lead=DMX_LEAD)
    report.update(emit(pcb, bd))


def route_outputs(pcb, report):
    dmx = pcb.mux('RD')
    fwd = lambda x, y: (y, -x)  # noqa: E731
    inv = lambda u, v: (-v, u)  # noqa: E731
    for port, prefix in (('A', 'OUTA'), ('B', 'OUTB')):
        cref = pcb.ref(prefix + '_D2P', '1', 'J')
        report.update(route_conn(pcb, cref, prefix, pcb.tmds_pads(dmx, port), P_LO, P_LO,
                                 fwd=fwd, inv=inv, rot=-90))


def chain(n):
    if n < 8:
        return ['IN%d' % n, 'M1L%d' % (n // 2), 'M2L%d' % (n // 4), 'M3L', 'MUX']
    m = n - 8
    return ['IN%d' % n, 'M1R%d' % (m // 2), 'M2R%d' % (m // 4), 'M3R', 'MUX']


def length_report(rep, out=None):
    """per input: pre-TDP length per lane (pair mean), segments of the longest lane, skews"""
    lines = []
    worst = (0, None)
    for n in range(16):
        tot = {}
        segs = {}
        for l in LANES:
            seg = [(rep['%s_%sP' % (p, l)] + rep['%s_%sN' % (p, l)]) / 2 for p in chain(n)]
            ip = max(abs(rep['%s_%sP' % (p, l)] - rep['%s_%sN' % (p, l)]) for p in chain(n))
            tot[l] = sum(seg)
            segs[l] = (seg, ip)
        lmax = max(tot, key=tot.get)
        sk = max(tot.values()) - min(tot.values())
        seg, _ = segs[lmax]
        ipw = max(v[1] for v in segs.values())
        lines.append('IN%-2d pre-TDP %6.2f (%s) skew %5.2f intra %.3f | %s' % (
            n, tot[lmax], lmax, sk, ipw, ' '.join('%5.1f' % v for v in seg)))
        worst = max(worst, (tot[lmax], n))
    lines.append('worst: IN%d %.2f mm' % (worst[1], worst[0]))
    for o in ('OUTA', 'OUTB'):
        post = {l: sum((rep['%s_%sP' % (p, l)] + rep['%s_%sN' % (p, l)]) / 2 for p in ('RD', o)) for l in LANES}
        ip = max(abs(rep['%s_%sP' % (p, l)] - rep['%s_%sN' % (p, l)]) for p in ('RD', o) for l in LANES)
        lines.append('%s post-TDP %s intra %.3f' % (o, ' '.join('%s %.2f' % kv for kv in post.items()), ip))
        lines.append('%s segments: TDP0604 -> demux %.1f, demux -> connector %.1f (longest lane)' % (
            o, max((rep['RD_%sP' % l] + rep['RD_%sN' % l]) / 2 for l in LANES),
            max((rep['%s_%sP' % (o, l)] + rep['%s_%sN' % (o, l)]) / 2 for l in LANES)))
        e2e = []
        for n in range(16):
            t = [sum((rep['%s_%sP' % (p, l)] + rep['%s_%sN' % (p, l)]) / 2 for p in chain(n)) + post[l]
                 for l in LANES]
            e2e.append(max(t) - min(t))
        lines.append('%s end-to-end inter-pair skew max %.2f mm' % (o, max(e2e)))
    txt = '\n'.join(lines)
    if out:
        open(out, 'w').write(txt + '\n')
    return txt


def build(comps, nets, fans=None):
    pcb = Main(PRJ + '.kicad_pcb', comps, nets, SHEETS)
    place_tree(pcb)
    place_outputs(pcb)
    pcb.outline(W, H)
    rep = {}
    for j in range(4):
        for up in (True, False):
            route_conn_l1(pcb, j, up, rep)
    for src in ['M1L%d' % j for j in range(4)]:
        route_tree_s(pcb, src, rep)
    for src in ('M2L0', 'M2L1'):
        route_tree_s(pcb, src, rep, fans)
    route_l3_l4(pcb, rep)
    route_l4_tdp(pcb, rep)
    route_tdp_demux(pcb, rep)
    route_outputs(pcb, rep)
    return pcb, rep


def fan_plan(rep):
    """per half: extra length per lane that equalises input -> output connector lane lengths"""
    post = {l: sum((rep['%s_%sP' % (p, l)] + rep['%s_%sN' % (p, l)]) / 4 for p in ('RD', 'OUTA', 'OUTB'))
            for l in LANES}
    fans = {}
    for half, ins in ((0, range(8)), (1, range(8, 16))):
        ex = []
        for n in ins:
            t = [sum((rep['%s_%sP' % (p, l)] + rep['%s_%sN' % (p, l)]) / 2 for p in chain(n)) + post[l]
                 for l in LANES]
            ex.append([max(t) - v for v in t])
        fans[half] = [sorted(e[i] for e in ex)[len(ex) // 2] for i in range(4)]
    return fans


def tmds(fast=False):
    """board with the TMDS copper; fast reuses the inter-pair fans of the last full run"""
    import json
    comps, nets = read_netlist(PRJ + '.kicad_sch', os.path.join(HW, 'build', 'netlist.net'))
    fj = os.path.join(HW, 'build', 'fans.json')
    if fast and os.path.exists(fj):
        fans = {int(k): v for k, v in json.load(open(fj)).items()}
    else:
        _, rep = build(comps, nets)
        fans = fan_plan(rep)
        json.dump(fans, open(fj, 'w'))
    print('fans', {k: [round(v, 2) for v in f] for k, f in fans.items()})
    return build(comps, nets, fans)


def main():
    pcb, rep = tmds('--fast' in sys.argv)
    _, fail = place_all(pcb, W, H, cy, r180, right_net)
    if fail:
        print('not placed or escaped:', ' '.join(map(str, fail)))
    n, fail = gnd_fanout(pcb, W, H)
    print('GND fan-out vias', n, 'failed', fail)
    e = 0.3
    for lay in (IN1, IN2):
        pcb.zone('GND', lay, ((e, e), (W - e, e), (W - e, H - e), (e, H - e)), clearance=0.2, name='GND plane')
    pcb.save()
    write_project(HW, 'hdmi-mux16')
    print(length_report(rep, os.path.join(HW, 'build', 'tmds_lengths.txt')))


if __name__ == '__main__':
    main()
