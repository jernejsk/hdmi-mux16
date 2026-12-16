"""Grid router for everything but TMDS and GND (both are done before it runs).

0.05 mm grid, F.Cu + B.Cu, optional In2 on main, A* in gen/grt.c. Every copper item stamps the area where the centre line
of another net's narrowest track may not go; wider tracks and vias check a disk around the centre.
Rules on top of the netclass clearance (also in the board's .kicad_dru):
- F.Cu / B.Cu: nothing closer than 0.5 mm to a TMDS track or via, sideband (DDC, HPD, CEC) not
  closer than 1 mm; other nets pay a penalty for that band and around TMDS pads.
- no via within 1 mm of TMDS copper (keeps In1 / In2 whole under the pairs) and no via in a pad.
Nets are routed shortest first, a tree grown from one connected group to the nearest other group.
A connection that finds no path may cross routed (not fixed) copper at a cost; the nets it crosses
are ripped up and queued again.
"""
import collections
import ctypes
import fnmatch
import math
import os
import subprocess
import sys
import time

import numpy as np
import pcbnew
from PIL import Image, ImageDraw

GEN = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, GEN)
from place import is_tmds  # noqa: E402

RES = 0.05
CLR = 0.15
MARGIN = 0.04            # grid rounding: a diagonal centre line runs 0.035 off the cell centres
HW0 = 0.075              # half width of the narrowest track; stamps are sized for it
EDGE = 0.3
ESC = 1.5                # pin-field escape radius around a pad inside a TMDS zone
PIN_FIELD = 2.0          # ... and the waiver only holds this close to a TMDS pad of a U/J/D part (tmdscheck)
RIP_MAX = 2              # rip-ups of one net per round
WIN = 10.0               # search window around source and target first (mm), then the board
TMDS_ANY, TMDS_SB, TMDS_VIA = 0.5, 1.0, 1.0
HOLE_R = 0.2 + 0.25 + RES / 2  # around a via's drill edge: largest drill radius + hole-to-hole
SIDEBAND = ('*_SCL', '*_SDA', '*HPD*', '*_CEC', '*SCL', '*SDA')
WIDTH = {'Power': 0.2, 'Supply': 0.5, 'USB': 0.2}
WIDTH_DEFAULT = 0.15
NECK = {'Power': (0.15,), 'Supply': (0.3, 0.2)}   # fallback widths where the class width does not get out
VIA = {'Supply': (0.8, 0.4)}
VIA_DEFAULT = (0.5, 0.3)
COST = (30.0, 1.0, 1.0, 12.0, 1.45)   # via, F.Cu step, B.Cu step, step over routed copper, A* weight
PEN_BAND = 64                         # 1/16 units: +4 per step in the TMDS band
HIST = 16                             # added where a blocked connection had to cross routed copper
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)
MM = pcbnew.FromMM
IU = pcbnew.ToMM

_lib = None


def lib(build):
    global _lib
    if _lib is None:
        so = os.path.join(build, 'libgrt_multilayer.so')
        src = os.path.join(GEN, 'grt.c')
        if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
            subprocess.run(['cc', '-O2', '-shared', '-fPIC', '-o', so, src, '-lm'], check=True)
        _lib = ctypes.CDLL(so)
        _lib.grt_route.restype = ctypes.c_int
    return _lib


def ptr(a):
    return a.ctypes.data_as(ctypes.c_void_p)


def sideband(net):
    return any(fnmatch.fnmatchcase(net, p) for p in SIDEBAND)


def disk(r):
    k = int(math.ceil(r / RES))
    off = [(dx, dy) for dx in range(-k, k + 1) for dy in range(-k, k + 1) if (dx * dx + dy * dy) * RES * RES <= r * r]
    return np.array(off or [(0, 0)], np.int32).ravel(), len(off) or 1


def protect_island(grid, inner, margin=1.0):
    from main_finish import CTRL
    if CTRL:
        x0, y0, x1, y1 = CTRL
        sl = grid.win(x0-margin, y0-margin, x1+margin, y1+margin)
        if sl is not None:
            region = inner[sl]
            # Preserve stronger obstacles. Bit 4 allows vias but excludes tracks.
            region[region == 2] = 3  # also block non-sideband tracks in the TMDS fringe
            region[region == 0] = 4


def expansion_budget(grid, win):
    return 1_400_000 if win is not None else 4 * grid.hard.size


class Grid:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.nx, self.ny = int(round(w / RES)) + 1, int(round(h / RES)) + 1
        shp = (len(LAYERS), self.ny, self.nx)
        self.hard = np.zeros(shp, np.uint8)
        self.cnt, self.s1, self.s2 = np.zeros(shp, np.int16), np.zeros(shp, np.int32), np.zeros(shp, np.int64)
        self.rcnt, self.rs1, self.rs2 = np.zeros(shp, np.int16), np.zeros(shp, np.int32), np.zeros(shp, np.int64)
        self.pen = np.zeros(shp, np.uint8)
        self.hist = np.zeros(shp, np.uint8)
        self.novia = np.zeros((self.ny, self.nx), np.uint8)
        self.vblk = np.zeros((self.ny, self.nx), np.int16)    # hole-to-hole zones of existing vias
        self.pf = np.zeros((self.ny, self.nx), bool)          # pin fields

    def win(self, x0, y0, x1, y1):
        i0, i1 = max(0, int(math.floor(x0 / RES))), min(self.nx - 1, int(math.ceil(x1 / RES)))
        j0, j1 = max(0, int(math.floor(y0 / RES))), min(self.ny - 1, int(math.ceil(y1 / RES)))
        if i1 < i0 or j1 < j0:
            return None
        return slice(j0, j1 + 1), slice(i0, i1 + 1)

    def poly(self, pts):
        """cells (window, mask) touching a polygon given in mm (PIL fills every pixel it overlaps:
        shrink the polygon by RES / 2 for cells whose centre is inside)"""
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        sl = self.win(min(xs), min(ys), max(xs), max(ys))
        if sl is None:
            return None
        i0, j0 = sl[1].start, sl[0].start
        im = Image.new('1', (sl[1].stop - i0, sl[0].stop - j0), 0)
        ImageDraw.Draw(im).polygon([(x / RES - i0 + 0.5, y / RES - j0 + 0.5) for x, y in pts], fill=1)
        return sl, np.array(im, bool)

    def caps(self, a, b, r):
        (x0, y0), (x1, y1) = a, b
        sl = self.win(min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r)
        if sl is None:
            return None
        ys = np.arange(sl[0].start, sl[0].stop)[:, None] * RES
        xs = np.arange(sl[1].start, sl[1].stop)[None, :] * RES
        dx, dy = x1 - x0, y1 - y0
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            d2 = (xs - x0) ** 2 + (ys - y0) ** 2
        else:
            t = np.clip(((xs - x0) * dx + (ys - y0) * dy) / l2, 0, 1)
            d2 = (xs - x0 - t * dx) ** 2 + (ys - y0 - t * dy) ** 2
        return sl, d2 <= r * r

    def stamp(self, l, wm, net, sign, routed=False):
        if wm is None:
            return
        sl, m = wm
        self.cnt[l][sl][m] += sign
        self.s1[l][sl][m] += sign * net
        self.s2[l][sl][m] += sign * net * net
        if routed:
            self.rcnt[l][sl][m] += sign
            self.rs1[l][sl][m] += sign * net
            self.rs2[l][sl][m] += sign * net * net

    def free(self, l, wm, net, hardmask):
        """every cell of the window/mask free for net (fixed and routed copper)"""
        if wm is None:
            return False
        sl, m = wm
        c, a, b = self.cnt[l][sl][m].astype(np.int64), self.s1[l][sl][m].astype(np.int64), self.s2[l][sl][m]
        ok = (c == 0) | ((a == c * net) & (b == c * net * net))
        return bool(ok.all() and not (self.hard[l][sl][m] & (hardmask | 4)).any())


def item_polys(item, layer, clearance):
    ps = pcbnew.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(ps, layer, MM(clearance), MM(0.005), pcbnew.ERROR_OUTSIDE)
    out = []
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        out.append([(IU(o.CPoint(k).x), IU(o.CPoint(k).y)) for k in range(o.PointCount())])
    return out


class Router:
    def __init__(self, path, w, h, build, log=print):
        self.path, self.build, self.log = path, build, log
        self.b = pcbnew.LoadBoard(path)
        self.g = Grid(w, h)
        self.nets = {str(k): v for k, v in self.b.GetNetsByName().items()}
        self.routed = collections.defaultdict(list)      # net -> [('t', l, a, b[, w]) | ('v', (x, y))]
        self.ripped = collections.Counter()
        self.failed = []
        self.esc = {}
        self.hardc, self.penc, self.novc = {}, None, None
        self.open = self.adopt()
        self.load()
        for net, segs in self.kept.items():
            self.add(net, segs)

    # ---------------------------------------------------------------- board -> grid
    def adopt(self):
        """Unlocked tracks and vias are the router's own (everything placed before it is locked): keep
        those of complete nets as routed copper that may be ripped up, drop the rest. Returns the nets
        that still have open connections."""
        mine = [t for t in self.b.GetTracks() if not t.IsLocked() and t.GetNetCode() > 0 and
                t.GetNetname() != 'GND' and not is_tmds(t.GetNetname())]
        self.kept = collections.defaultdict(list)
        if not mine:
            return None
        ng = self.ngroups()
        nets = sorted({str(t.GetNetname()) for t in mine})
        bad = {n for n in nets if ng[self.nets[n].GetNetCode()] > 1}
        for t in mine:
            net = str(t.GetNetname())
            if net not in bad:
                if t.Type() == pcbnew.PCB_VIA_T:
                    self.kept[net].append(('v', (IU(t.GetPosition().x), IU(t.GetPosition().y))))
                else:
                    li = LAYERS.index(t.GetLayer())
                    s = ('t', li, (IU(t.GetStart().x), IU(t.GetStart().y)), (IU(t.GetEnd().x), IU(t.GetEnd().y)))
                    w = round(IU(t.GetWidth()), 3)
                    self.kept[net].append(s if w == self.params(net)[0] else s + (w,))
            self.b.Delete(t)
        return sorted(bad | {n for n in self.nets if n and n != 'GND' and not is_tmds(n) and n not in self.kept
                             and ng[self.nets[n].GetNetCode()] > 1})

    def load(self):
        g = self.g
        k = int(round(EDGE / RES)) + int(math.ceil(HW0 / RES))
        g.hard[:, :k, :] = g.hard[:, -k:, :] = g.hard[:, :, :k] = g.hard[:, :, -k:] = 3
        r0 = CLR + HW0 + MARGIN - RES / 2
        for fp in self.b.GetFootprints():
            for p in fp.Pads():
                if fp.GetReference()[0] in 'UJD' and is_tmds(p.GetNetname()):
                    c = (IU(p.GetPosition().x), IU(p.GetPosition().y))
                    wm = g.caps(c, c, PIN_FIELD - RES)
                    g.pf[wm[0]][wm[1]] = True
                net = p.GetNetCode()
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    d = IU(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2
                    x, y = IU(p.GetPosition().x), IU(p.GetPosition().y)
                    for li in range(len(LAYERS)):
                        wm = g.caps((x, y), (x, y), d + 0.25 + HW0 + MARGIN)
                        g.hard[li][wm[0]][wm[1]] = 3
                    wm = g.caps((x, y), (x, y), d + 0.25 + 0.25 + MARGIN)
                    g.novia[wm[0]][wm[1]] = 1
                    continue
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and p.GetDrillSize().x > 0:
                    c = (IU(p.GetPosition().x), IU(p.GetPosition().y))
                    wm = g.caps(c, c, IU(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2 + HOLE_R)
                    g.vblk[wm[0]][wm[1]] += 1
                for li, lay in enumerate(LAYERS):
                    if not p.IsOnLayer(lay):
                        continue
                    rc = max(CLR, IU(p.GetOwnClearance(lay)), IU(p.GetSolderMaskExpansion(lay)))
                    for pts in item_polys(p, lay, r0 + rc - CLR):
                        g.stamp(li, g.poly(pts), net if net else -1, 1)
                    if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                        for pts in item_polys(p, lay, VIA_DEFAULT[0] / 2 + 0.05):
                            wm = g.poly(pts)
                            g.novia[wm[0]][wm[1]] = 1
                    if is_tmds(p.GetNetname()):
                        for pts in item_polys(p, lay, TMDS_SB + HW0):
                            wm = g.poly(pts)
                            g.pen[li][wm[0]][wm[1]] = PEN_BAND
        for t in self.b.GetTracks():
            net = t.GetNetCode()
            tm = is_tmds(t.GetNetname())
            if t.Type() == pcbnew.PCB_VIA_T:
                c = (IU(t.GetPosition().x), IU(t.GetPosition().y))
                wm = g.caps(c, c, IU(t.GetDrillValue()) / 2 + HOLE_R)
                g.vblk[wm[0]][wm[1]] += 1
            for li, lay in enumerate(LAYERS):
                if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() != lay:
                    continue
                for pts in item_polys(t, lay, r0):
                    g.stamp(li, g.poly(pts), net, 1)
                if tm:
                    for rr, bit in ((TMDS_SB, 2), (TMDS_ANY, 3)):
                        for pts in item_polys(t, lay, rr + HW0 + MARGIN):
                            wm = g.poly(pts)
                            g.hard[li][wm[0]][wm[1]] |= bit
                    for pts in item_polys(t, lay, TMDS_SB + 0.5 + HW0):
                        wm = g.poly(pts)
                        g.pen[li][wm[0]][wm[1]] = PEN_BAND
                    for pts in item_polys(t, lay, TMDS_VIA + 0.4):
                        wm = g.poly(pts)
                        g.novia[wm[0]][wm[1]] = 1
        if pcbnew.In2_Cu in LAYERS:
            # Rev B: keep the bottom crossover reference plane and the control
            # supply island intact, including a margin around each perimeter.
            inner = g.hard[LAYERS.index(pcbnew.In2_Cu)]
            protect_island(g, inner)
            from transition import bounds
            x0, y0, x1, y1 = bounds(self.b)
            inner[int(y0/RES):int(y1/RES), int(x0/RES):int(x1/RES)] = 3
        for z in self.b.Zones():
            if not z.GetIsRuleArea() or not z.GetDoNotAllowTracks():
                continue
            for li, lay in enumerate(LAYERS):
                if z.IsOnLayer(lay):
                    o = z.Outline().Outline(0)
                    wm = g.poly([(IU(o.CPoint(k).x), IU(o.CPoint(k).y)) for k in range(o.PointCount())])
                    if wm:
                        g.hard[li][wm[0]][wm[1]] = 3

    def groups(self, net):
        """connected groups of a net's pads, tracks and vias (KiCad connectivity)"""
        self.b.BuildConnectivity()
        c = self.b.GetConnectivity()
        code = self.nets[net].GetNetCode()
        items = [p for fp in self.b.GetFootprints() for p in fp.Pads() if p.GetNetCode() == code]
        items += [t for t in self.b.GetTracks() if t.GetNetCode() == code]
        key = {it.m_Uuid.AsString(): k for k, it in enumerate(items)}
        par = list(range(len(items)))

        def find(a):
            while par[a] != a:
                par[a] = par[par[a]]
                a = par[a]
            return a
        for k, it in enumerate(items):
            for o in list(c.GetConnectedTracks(it)) + list(c.GetConnectedPads(it)):
                j = key.get(o.m_Uuid.AsString())
                if j is not None:
                    par[find(j)] = find(k)
        gr = collections.defaultdict(list)
        for k, it in enumerate(items):
            gr[find(k)].append(it)
        return list(gr.values())

    def item_cells(self, it):
        """(layer, window, mask) where a new track of the net may end and be connected"""
        g, out = self.g, []
        for li, lay in enumerate(LAYERS):
            if it.Type() == pcbnew.PCB_PAD_T:
                if not it.IsOnLayer(lay):
                    continue
                for pts in item_polys(it, lay, -0.03):
                    wm = g.poly(pts)
                    if wm is not None:
                        out.append((li,) + wm)
            elif it.Type() == pcbnew.PCB_VIA_T:
                c = (IU(it.GetPosition().x), IU(it.GetPosition().y))
                out.append((li,) + g.caps(c, c, IU(it.GetWidth(pcbnew.F_Cu)) / 2 - 0.05))
            elif it.GetLayer() == lay:
                a = (IU(it.GetStart().x), IU(it.GetStart().y))
                b = (IU(it.GetEnd().x), IU(it.GetEnd().y))
                out.append((li,) + g.caps(a, b, 0.03))
        return out

    # ---------------------------------------------------------------- routing
    def params(self, net):
        cls = self.nets[net].GetNetClassName()
        w = WIDTH.get(cls, WIDTH_DEFAULT)
        vd, vdr = VIA.get(cls, VIA_DEFAULT)
        return w, vd, vdr, (3 if sideband(net) else 1)

    def pinfield(self, net, groups):
        """pads of net closer to TMDS than its rule allows: no way out otherwise"""
        g, hm, out = self.g, self.params(net)[3], []
        for gr in groups:
            for it in gr:
                if it.Type() == pcbnew.PCB_PAD_T and it.IsOnLayer(pcbnew.F_Cu):
                    x, y = IU(it.GetPosition().x), IU(it.GetPosition().y)
                    j, i = int(round(y / RES)), int(round(x / RES))
                    if g.hard[0, j, i] & hm:
                        out.append((x, y))
        self.esc[net] = out

    def search(self, net, src, dst, soft, maxexp=None, win=None, w=None):
        g = self.g
        w0, vd, _, hm = self.params(net)
        w = w or w0
        if maxexp is None:
            maxexp = expansion_budget(g, win)
        st = np.zeros(g.hard.shape, np.uint8)
        bb = [g.nx, g.ny, 0, 0]
        for cells, bit in ((src, 1), (dst, 2)):
            for li, sl, m in cells:
                st[li][sl][m] |= bit
                if bit == 2:
                    ys, xs = np.nonzero(m)
                    if len(xs):
                        bb = [min(bb[0], xs.min() + sl[1].start), min(bb[1], ys.min() + sl[0].start),
                              max(bb[2], xs.max() + sl[1].start), max(bb[3], ys.max() + sl[0].start)]
        if win is None:
            win = [0, 0, g.nx - 1, g.ny - 1]
        else:
            sb = [g.nx, g.ny, 0, 0]
            for li, sl, m in src:
                ys, xs = np.nonzero(m)
                if len(xs):
                    sb = [min(sb[0], xs.min() + sl[1].start), min(sb[1], ys.min() + sl[0].start),
                          max(sb[2], xs.max() + sl[1].start), max(sb[3], ys.max() + sl[0].start)]
            k = int(win / RES)
            win = [max(0, min(sb[0], bb[0]) - k), max(0, min(sb[1], bb[1]) - k),
                   min(g.nx - 1, max(sb[2], bb[2]) + k), min(g.ny - 1, max(sb[3], bb[3]) + k)]
        toff, nt = disk(w / 2 - HW0 + RES / 2 if w / 2 > HW0 else 0.0)
        voff, nv = disk(vd / 2 - HW0 + RES / 2)
        if hm not in self.hardc:
            self.hardc[hm] = (g.hard & hm).astype(np.uint8) if hm != 3 else (g.hard != 0).astype(np.uint8)
            if pcbnew.In2_Cu in LAYERS:
                li = LAYERS.index(pcbnew.In2_Cu)
                self.hardc[hm][li][g.hard[li] == 4] = 4
        hard = self.hardc[hm]
        if self.esc.get(net):
            hard = hard.copy()
            for x, y in self.esc[net]:
                wm = g.caps((x, y), (x, y), ESC)              # pin-field escape: TMDS rule waived
                hard[0][wm[0]][wm[1] & g.pf[wm[0]]] = 0
        if self.novc is None:
            self.novc = np.maximum(g.novia, (g.vblk > 0).astype(np.uint8))
        if self.penc is None:
            self.penc = np.minimum(g.pen.astype(np.int32) + g.hist, 255).astype(np.uint8)
        out = np.zeros(3 * 200000, np.int32)
        code = self.nets[net].GetNetCode()
        n = lib(self.build).grt_route(
            len(LAYERS), g.nx, g.ny, ptr(hard), ptr(g.cnt), ptr(g.s1), ptr(g.s2), ptr(g.rcnt), ptr(g.rs1), ptr(g.rs2),
            ptr(self.penc), ptr(self.novc), ptr(st), ptr(np.array(bb + win, np.int32)), code, int(soft),
            ptr(toff), nt, ptr(voff), nv, ptr(np.array(COST, np.float32)), maxexp, ptr(out), 200000)
        if n <= 0:
            return None
        return [tuple(out[3 * k:3 * k + 3]) for k in range(n)][::-1]

    def segments(self, net, path, w=None):
        """grid path -> [('t', layer, a, b[, w]), ('v', (x, y))] with straight-line shortcuts; w only
        when it is not the net's width"""
        w0, vd, _, hm = self.params(net)
        w = w or w0
        runs, cur = [], [path[0]]
        for p in path[1:]:
            if p[0] != cur[-1][0]:
                runs.append(cur)
                cur = [p]
            else:
                cur.append(p)
        runs.append(cur)
        out = []
        for k, run in enumerate(runs):
            if k:
                out.append(('v', (run[0][1] * RES, run[0][2] * RES)))
            li = run[0][0]
            pts = [run[0]]
            for a, b, c in zip(run, run[1:], run[2:]):
                if (b[1] - a[1], b[2] - a[2]) != (c[1] - b[1], c[2] - b[2]):
                    pts.append(b)
            if len(run) > 1:
                pts.append(run[-1])
            pts = self.pull(net, li, [(p[1] * RES, p[2] * RES) for p in pts], w, hm)
            for a, b in zip(pts, pts[1:]):
                out.append(('t', li, a, b) if w == w0 else ('t', li, a, b, w))
        return out

    def seg_ok(self, net, li, a, b, w, hm):
        g = self.g
        wm = g.caps(a, b, max(0.0, w / 2 - HW0) + RES * 0.75)
        if not g.free(li, wm, self.nets[net].GetNetCode(), hm):
            return False
        sl, m = wm
        return not g.pen[li][sl][m].any()

    def pull(self, net, li, pts, w, hm):
        out, i = [pts[0]], 0
        while i < len(pts) - 1:
            j = len(pts) - 1
            while j > i + 1 and not self.seg_ok(net, li, pts[i], pts[j], w, hm):
                j -= 1
            out.append(pts[j])
            i = j
        return out

    def add(self, net, segs, sign=1):
        g = self.g
        w, vd, vdr, _ = self.params(net)
        code = self.nets[net].GetNetCode()
        for s in segs:
            if s[0] == 't':
                g.stamp(s[1], g.caps(s[2], s[3], sw(s, w) / 2 + CLR + HW0 + MARGIN), code, sign, True)
            else:
                for li in range(len(LAYERS)):
                    g.stamp(li, g.caps(s[1], s[1], vd / 2 + CLR + HW0 + MARGIN), code, sign, True)
                wm = g.caps(s[1], s[1], vdr / 2 + HOLE_R)
                g.vblk[wm[0]][wm[1]] += sign
                self.novc = None
        if sign > 0:
            self.routed[net] += segs

    def rip(self, net):
        self.add(net, self.routed.pop(net), -1)
        self.ripped[net] += 1

    def seg_cells(self, segs, r=0.03):
        g, out = self.g, []
        for s in segs:
            if s[0] == 't':
                out.append((s[1],) + g.caps(s[2], s[3], r))
            else:
                out += [(li,) + g.caps(s[1], s[1], max(r, 0.1)) for li in range(len(LAYERS))]
        return out

    def conflicts(self, net, segs, w=None):
        """routed nets whose copper the segments of net come too close to"""
        w0, vd, _, _ = self.params(net)
        w = w or w0
        hit = set()
        bx = bbox(segs)
        for other, osegs in self.routed.items():
            if other == net:
                continue
            ob = bbox(osegs)
            if ob[0] > bx[2] + 1 or ob[2] < bx[0] - 1 or ob[1] > bx[3] + 1 or ob[3] < bx[1] - 1:
                continue
            ow, ovd, _, _ = self.params(other)
            for s in segs:
                for o in osegs:
                    lim = (w if s[0] == 't' else vd) / 2 + (sw(o, ow) if o[0] == 't' else ovd) / 2 + CLR + 0.02
                    if s[0] == 't' and o[0] == 't' and s[1] != o[1]:
                        continue
                    a, b = (s[2], s[3]) if s[0] == 't' else (s[1], s[1])
                    c, d = (o[2], o[3]) if o[0] == 't' else (o[1], o[1])
                    if seg_dist(a, b, c, d) < lim:
                        hit.add(other)
                        break
                if other in hit:
                    break
        return hit

    def route_net(self, net, allow_rip=True):
        """Grow a tree over the net's groups, nearest group first, searching from the part of the tree
        near it; returns the nets ripped up for it."""
        groups = self.groups(net)
        if len(groups) < 2:
            return set()
        if net not in self.esc:
            self.pinfield(net, groups)
        cells = [[c for it in gr for c in self.item_cells(it)] for gr in groups]
        ctr = [[centre(c) for c in cs] for cs in cells]
        tree = cells[0] + self.seg_cells(self.routed.get(net, []))
        tc = [rect(c) for c in tree]
        start = len(tree)
        left = list(range(1, len(groups)))
        ripped = set()
        cls = self.nets[net].GetNetClassName()
        P = [np.array(c) for c in ctr]

        def nearest(R):
            return {k: float(rdist(P[k], R).min()) if len(P[k]) and len(R) else 1e9 for k in left}
        dmin = nearest(np.array(tc))
        while left:
            k = min(left, key=dmin.get)
            dt = rdist(P[k], np.array(tc)).min(axis=0)
            near = [tree[i] for i in np.nonzero(dt <= dmin[k] + 3.0)[0]]
            for w in (self.params(net)[0],) + NECK.get(cls, ()):
                path = self.find(net, near, cells[k], allow_rip, ripped, w)    # tree copper is passable
                if path is not None:
                    break
            left.remove(k)
            del dmin[k]
            if path is None:
                self.failed.append((net, 1))
                if len(tree) == start:                      # nothing joined yet: go on from this group
                    tree, tc = list(cells[k]), [rect(c) for c in cells[k]]
                    start = len(tree)
                    dmin = nearest(np.array(tc))
                continue
            segs = self.segments(net, path, w)
            self.add(net, segs)
            new = cells[k] + self.seg_cells(segs)
            tree += new
            tc += [rect(c) for c in new]
            R = np.array([rect(c) for c in new])
            for k2, d in nearest(R).items():
                dmin[k2] = min(dmin[k2], d)
        return ripped

    def find(self, net, tree, dst, allow_rip, ripped, w):
        path = self.search(net, tree, dst, False, win=WIN, w=w) or self.search(net, tree, dst, False, w=w)
        if path is None and allow_rip:
            path = self.search(net, tree, dst, True, win=WIN, w=w) or self.search(net, tree, dst, True, w=w)
            # conflicts() is geometric: it also sees a wide track or via whose centre cells stay clear,
            # and a path the grid margins call soft but that keeps the real clearance is accepted
            raw = self.segments_raw(path) if path is not None else None
            hit = self.conflicts(net, raw, w) if raw else set()
            if hit:
                for li, sl, m in self.seg_cells(raw, 0.3):
                    h = self.g.hist[li][sl]
                    h[m] = np.minimum(h[m].astype(np.int32) + HIST, 200).astype(np.uint8)
                self.penc = None
                for o in hit:
                    if self.ripped[o] < RIP_MAX:
                        self.rip(o)
                        ripped.add(o)
                path = self.search(net, tree, dst, False, win=WIN, w=w) or self.search(net, tree, dst, False, w=w)
        return path

    def segments_raw(self, path):
        """grid path -> segments at the corners, no shortcuts"""
        out, run = [], [path[0]]
        for p in path[1:] + [None]:
            if p is not None and p[0] == run[-1][0] and (len(run) < 2 or
                                                         (p[1] - run[-1][1], p[2] - run[-1][2]) ==
                                                         (run[-1][1] - run[-2][1], run[-1][2] - run[-2][2])):
                run.append(p)
                continue
            if len(run) > 1:
                out.append(('t', run[0][0], (run[0][1] * RES, run[0][2] * RES), (run[-1][1] * RES, run[-1][2] * RES)))
            if p is None:
                break
            if p[0] != run[-1][0]:
                out.append(('v', (p[1] * RES, p[2] * RES)))
            run = [run[-1], p] if p[0] == run[-1][0] else [p]
        return out

    def run(self, nets, rounds=6):
        first = ('Supply', 'Power')
        pf = self.unescaped()
        order = sorted(nets, key=lambda n: (n not in pf, n not in pf and self.nets[n].GetNetClassName() not in first,
                                           self.span(n)))
        t0 = self.saved = time.time()
        for rnd in range(rounds):
            queue = collections.deque(order)
            done = 0
            while queue:
                net = queue.popleft()
                if net in self.routed:
                    continue
                t1 = time.time()
                for o in sorted(self.route_net(net), key=self.span):
                    queue.appendleft(o)
                if time.time() - t1 > 20:
                    self.log('  slow: %s %.0f s' % (net, time.time() - t1))
                done += 1
                if time.time() - self.saved > 600:
                    self.checkpoint()
                if done % 20 == 0:
                    self.log('round %d: %d nets, %d in queue, %.0f s' % (rnd, done, len(queue), time.time() - t0))
            bad = []
            for n, _ in self.failed:
                if n not in bad:
                    bad.append(n)
            self.log('round %d: %d nets open %s' % (rnd, len(bad), bad))
            if not bad or rnd == rounds - 1:
                break
            self.checkpoint()
            for n in bad:
                if n in self.routed:
                    self.rip(n)
            self.failed = []
            self.ripped.clear()
            order = bad + [n for n in order if n not in bad]

    def unescaped(self):
        """nets with a pad on a TMDS part that has no track yet: their escapes go first"""
        ends = collections.defaultdict(list)
        for t in self.b.GetTracks():
            if t.Type() != pcbnew.PCB_VIA_T:
                ends[t.GetNetCode()] += [t.GetStart(), t.GetEnd()]
        out = set()
        for fp in self.b.GetFootprints():
            pads = list(fp.Pads())
            if not any(is_tmds(p.GetNetname()) for p in pads):
                continue
            for p in pads:
                n = p.GetNetname()
                if n and n != 'GND' and not is_tmds(n) and not any(p.HitTest(e, MM(0.05)) for e in ends[p.GetNetCode()]):
                    out.add(n)
        return out

    def span(self, net):
        code = self.nets[net].GetNetCode()
        xs, ys = [], []
        for fp in self.b.GetFootprints():
            for p in fp.Pads():
                if p.GetNetCode() == code:
                    xs.append(IU(p.GetPosition().x))
                    ys.append(IU(p.GetPosition().y))
        return (max(xs) - min(xs) + max(ys) - min(ys)) if xs else 0

    def emit(self):
        """put the routed copper on the board"""
        out = []
        for net, segs in self.routed.items():
            w, vd, vdr, _ = self.params(net)
            ni = self.nets[net]
            for s in segs:
                if s[0] == 't':
                    t = pcbnew.PCB_TRACK(self.b)
                    t.SetStart(pt(s[2]))
                    t.SetEnd(pt(s[3]))
                    t.SetWidth(MM(sw(s, w)))
                    t.SetLayer(LAYERS[s[1]])
                else:
                    t = pcbnew.PCB_VIA(self.b)
                    t.SetPosition(pt(s[1]))
                    t.SetWidth(MM(vd))
                    t.SetDrill(MM(vdr))
                    t.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                t.SetNet(ni)
                self.b.Add(t)
                out.append(t)
        return out

    def save(self):
        tmp = self.path + '.tmp'
        self.b.Save(tmp)
        os.replace(tmp, self.path)

    def checkpoint(self):
        """save what is routed so far (a later run continues from it) and take it off the board again"""
        added = self.emit()
        self.save()
        for t in added:
            self.b.Delete(t)
        self.saved = time.time()

    def write(self):
        self.emit()
        n = self.prune()
        if n:
            self.log('pruned %d dangling vias and stubs' % n)
        pcbnew.ZONE_FILLER(self.b).Fill(self.b.Zones())
        self.save()

    def ngroups(self):
        """number of connected groups per net code (one connectivity build)"""
        self.b.BuildConnectivity()
        c = self.b.GetConnectivity()
        items = [p for fp in self.b.GetFootprints() for p in fp.Pads()] + list(self.b.GetTracks())
        items = [it for it in items if it.GetNetCode() > 0]
        key = {it.m_Uuid.AsString(): k for k, it in enumerate(items)}
        par = list(range(len(items)))

        def find(a):
            while par[a] != a:
                par[a] = par[par[a]]
                a = par[a]
            return a
        for k, it in enumerate(items):
            for o in list(c.GetConnectedTracks(it)) + list(c.GetConnectedPads(it)):
                j = key.get(o.m_Uuid.AsString())
                if j is not None and o.GetNetCode() == it.GetNetCode():    # a short joins other nets
                    par[find(j)] = find(k)
        out = collections.Counter()
        for k in {find(k): k for k in range(len(items))}.values():
            out[items[k].GetNetCode()] += 1
        return out

    @staticmethod
    def trim_point(s, segs, vias, k):
        """where to cut end k of track s that touches nothing: the point of its body nearest to that
        end where another track of the net ends or a via sits (a junction made in the middle of s)"""
        a, b = (s.GetStart(), s.GetEnd()) if k == 1 else (s.GetEnd(), s.GetStart())
        dx, dy = b.x - a.x, b.y - a.y
        l2 = float(dx * dx + dy * dy)
        best = None
        pts = [(q, o.GetWidth()) for o in segs if o is not s and o.GetLayer() == s.GetLayer()
               for q in (o.GetStart(), o.GetEnd())]
        pts += [(v.GetPosition(), v.GetWidth(pcbnew.F_Cu)) for v in vias]
        for q, ow in pts:
            t = ((q.x - a.x) * dx + (q.y - a.y) * dy) / l2
            if not s.GetWidth() / math.sqrt(l2) < t < 1:         # a junction at the other end: a stub
                continue
            px, py = a.x + t * dx, a.y + t * dy
            # junction centre within the wider end cap: the joint keeps most of the track width
            if math.hypot(q.x - px, q.y - py) <= max(s.GetWidth(), ow) / 2 and (best is None or t > best[0]):
                best = (t, pcbnew.VECTOR2I(int(round(px)), int(round(py))))
        return best[1] if best else None

    def prune(self):
        """Drop vias that reach copper on one layer only and tracks with an end that touches nothing,
        until none is left. A track ending off-centre in a dropped via gets a bridge to the via centre
        (inside the via's copper) instead of being moved. A dangling end of a track that another track
        joins in the middle is cut back to the junction. GND, TMDS and nets that are still open are left
        alone; a removal that breaks a connection is undone."""
        before = self.ngroups()
        gnd = self.nets['GND'].GetNetCode() if 'GND' in self.nets else -1
        pads = collections.defaultdict(list)
        for fp in self.b.GetFootprints():
            for p in fp.Pads():
                pads[p.GetNetCode()].append(p)
        undo = collections.defaultdict(list)          # net code -> [step]; step = [(op, item, data)]

        def touching(s, q, segs, vias, code):
            hw = s.GetWidth() / 2
            return ({id(o) for o in segs if o is not s and o.GetLayer() == s.GetLayer() and
                     seg_dist((q.x, q.y), (q.x, q.y), (o.GetStart().x, o.GetStart().y),
                              (o.GetEnd().x, o.GetEnd().y)) < hw + o.GetWidth() / 2 - 1000} |
                    {id(v) for v in vias if math.hypot(q.x - v.GetPosition().x, q.y - v.GetPosition().y)
                     < v.GetWidth(pcbnew.F_Cu) / 2 + hw - 1000} |
                    {id(p) for p in pads[code] if p.IsOnLayer(s.GetLayer()) and p.HitTest(q, int(hw))})

        while True:
            tracks = collections.defaultdict(list)
            for it in self.b.GetTracks():
                code = it.GetNetCode()
                if code > 0 and code != gnd and not is_tmds(it.GetNetname()) and before[code] <= 1:
                    tracks[code].append(it)
            changed = False
            for code, its in tracks.items():
                vias = [v for v in its if v.Type() == pcbnew.PCB_VIA_T]
                segs = [s for s in its if s.Type() != pcbnew.PCB_VIA_T]
                seen, keep = set(), []
                for v in vias:
                    key = (v.GetPosition().x, v.GetPosition().y)
                    if key in seen:                     # a second via on the same spot
                        self.b.Remove(v)
                        undo[code].append([('del', v, None)])
                        changed = True
                    else:
                        seen.add(key)
                        keep.append(v)
                vias = keep
                for v in list(vias):
                    c, r = v.GetPosition(), v.GetWidth(pcbnew.F_Cu) / 2
                    lays = set()
                    for s in segs:
                        if seg_dist((s.GetStart().x, s.GetStart().y), (s.GetEnd().x, s.GetEnd().y),
                                    (c.x, c.y), (c.x, c.y)) < r + s.GetWidth() / 2 - 1000:
                            lays.add(s.GetLayer())
                    for p in pads[code]:
                        for lay in LAYERS:
                            if p.IsOnLayer(lay) and p.HitTest(c, int(r)):
                                lays.add(lay)
                    if len(lays) >= 2:
                        continue
                    step = []
                    for s in list(segs):
                        for q in (s.GetStart(), s.GetEnd()):
                            if 0 < math.hypot(q.x - c.x, q.y - c.y) < r:
                                br = pcbnew.PCB_TRACK(self.b)
                                br.SetStart(pcbnew.VECTOR2I(q))
                                br.SetEnd(pcbnew.VECTOR2I(c))
                                br.SetWidth(s.GetWidth())
                                br.SetLayer(s.GetLayer())
                                br.SetNetCode(code)
                                self.b.Add(br)
                                segs.append(br)
                                step.append(('add', br, None))
                    self.b.Remove(v)
                    vias = [x for x in vias if x is not v]
                    step.append(('del', v, None))
                    undo[code].append(step)
                    changed = True
                for s in list(segs):
                    ends = [touching(s, q, segs, vias, code) for q in (s.GetStart(), s.GetEnd())]
                    if not s.IsLocked() and any(
                            o is not s and o.GetLayer() == s.GetLayer() and o.GetWidth() >= s.GetWidth() and
                            all(seg_dist((q.x, q.y), (q.x, q.y), (o.GetStart().x, o.GetStart().y),
                                         (o.GetEnd().x, o.GetEnd().y)) <= (o.GetWidth() - s.GetWidth()) / 2
                                for q in (s.GetStart(), s.GetEnd())) for o in segs):
                        pass                                 # inside the copper of another track
                    elif s.GetStart() != s.GetEnd() and bool(ends[0]) != bool(ends[1]):
                        k = 0 if not ends[0] else 1
                        cut = self.trim_point(s, segs, vias, k)
                        if cut is not None:
                            get, put = (s.GetStart, s.SetStart) if k == 0 else (s.GetEnd, s.SetEnd)
                            undo[code].append([('move', s, (get, put, cut, pcbnew.VECTOR2I(get())))])
                            put(cut)
                            changed = True
                            continue
                    elif s.GetStart() != s.GetEnd() and ends[0] and ends[1] and len(ends[0] | ends[1]) >= 2:
                        continue
                    self.b.Remove(s)
                    segs = [x for x in segs if x is not s]
                    undo[code].append([('del', s, None)])
                    changed = True
            if not changed:
                break

        def apply(op, it, data, saved):
            if op == 'del':
                self.b.Remove(it)
            elif op == 'add':
                self.b.Add(it)
            else:
                saved.append(pcbnew.VECTOR2I(data[0]()))
                data[1](data[2])

        def revert(op, it, data, saved):
            if op == 'del':
                self.b.Add(it)
            elif op == 'add':
                self.b.Remove(it)
            else:
                data[1](saved.pop())

        after = self.ngroups()
        n = 0
        for code, steps in undo.items():
            if after[code] <= before[code]:
                n += sum(op == 'del' for st in steps for op, _, _ in st)
                continue
            # one removal broke a connection: undo all (newest first), then redo the steps one by
            # one and keep each that leaves the net whole
            for st in reversed(steps):
                for op, it, data in reversed(st):
                    if op == 'move':
                        continue
                    revert(op, it, data, [])
            for st in reversed(steps):
                for op, it, data in reversed(st):
                    if op == 'move':
                        data[1](data[3])
            kept = 0
            for st in steps:
                saved = []
                for op, it, data in st:
                    apply(op, it, data, saved)
                if self.ngroups()[code] > before[code]:
                    kept += 1
                    for op, it, data in reversed(st):
                        revert(op, it, data, saved)
                else:
                    n += sum(op == 'del' for op, _, _ in st)
            self.log('prune: %s kept %d of %d changes' % (self.b.FindNet(code).GetNetname(), kept, len(steps)))
        return n

def centre(c):
    """centre in mm of a (layer, (y slice, x slice), mask) cell set"""
    sl = c[1]
    return ((sl[1].start + sl[1].stop - 1) * RES / 2, (sl[0].start + sl[0].stop - 1) * RES / 2)


def rect(c):
    """bounding box in mm of a cell set"""
    sl = c[1]
    return (sl[1].start * RES, sl[0].start * RES, (sl[1].stop - 1) * RES, (sl[0].stop - 1) * RES)


def rdist(P, R):
    """distances between points P (n, 2) and boxes R (m, 4): (n, m)"""
    dx = np.maximum(np.maximum(R[None, :, 0] - P[:, None, 0], P[:, None, 0] - R[None, :, 2]), 0)
    dy = np.maximum(np.maximum(R[None, :, 1] - P[:, None, 1], P[:, None, 1] - R[None, :, 3]), 0)
    return np.hypot(dx, dy)


def sw(s, w):
    """width of track segment s of a net whose width is w"""
    return s[4] if len(s) > 4 else w


def pt(p):
    return pcbnew.VECTOR2I(MM(float(p[0])), MM(float(p[1])))


def bbox(segs):
    pts = [p for s in segs for p in ((s[2], s[3]) if s[0] == 't' else (s[1],))]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _in(sl, m, x, y):
    j, i = y - sl[0].start, x - sl[1].start
    return 0 <= j < m.shape[0] and 0 <= i < m.shape[1] and bool(m[j, i])


def seg_dist(a, b, c, d):
    def pd(p, q, r):
        qx, qy, rx, ry = r[0] - q[0], r[1] - q[1], p[0] - q[0], p[1] - q[1]
        l2 = qx * qx + qy * qy
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, (rx * qx + ry * qy) / l2))
        return math.hypot(rx - t * qx, ry - t * qy)

    def cross(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    if (cross(a, b, c) * cross(a, b, d) < 0) and (cross(c, d, a) * cross(c, d, b) < 0):
        return 0.0
    return min(pd(a, c, d), pd(b, c, d), pd(c, a, b), pd(d, a, b))


def route(path, w, h, build, nets=None, log=print, rounds=6):
    """route every open net of the board; tracks the router made before are kept (see adopt)"""
    r = Router(path, w, h, build, log)
    if nets is None:
        nets = r.open if r.open is not None else sorted(n for n in r.nets if n and n != 'GND' and not is_tmds(n))
    log('%d nets to route' % len(nets))
    r.run(nets, rounds)
    r.write()
    return r
