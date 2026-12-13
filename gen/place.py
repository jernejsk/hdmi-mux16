"""Occupancy grid for scripted placement and escape vias (0.1 mm cells).

`tm` holds the TMDS copper grown by the TMDS clearance, `ob` other copper (pads, vias, stubs, keep-outs)
tagged with an owner id so a stub may touch its own pad, `cy` the courtyards of placed parts.
"""
import fnmatch
import math

import numpy as np
import pcbnew

R = 0.1
TMDS_GAP = 0.5         # spec: TMDS pair to any other copper
SB_GAP = 1.0           # spec: TMDS pair to DDC / HPD / CEC
PIN_FIELD = 2.0        # around a TMDS pad of a U, J or D part both rules are waived (gen/tmdscheck.py)
SIDEBAND = ('*_SCL', '*_SDA', '*HPD*', '*_CEC', '*SCL', '*SDA')
VIA_D, VIA_W = 0.5, 0.15
HOLE_PITCH = 0.6             # via drill 0.3 + hole-to-hole 0.25, rounded up to the grid


def is_tmds(net):
    return len(net) > 3 and net[-3:-1] in ('CK', 'D0', 'D1', 'D2') and net[-1] in 'PN'


def is_sb(net):
    return any(fnmatch.fnmatchcase(net, p) for p in SIDEBAND)


class Grid:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.nx, self.ny = int(round(w / R)) + 1, int(round(h / R)) + 1
        self.tm = np.zeros((self.ny, self.nx), bool)
        self.tc = np.zeros((self.ny, self.nx), bool)      # TMDS copper + plain clearance, never crossed
        self.ts = np.zeros((self.ny, self.nx), bool)      # TMDS tracks grown by the sideband gap
        self.pf = np.zeros((self.ny, self.nx), bool)      # pin fields: TMDS rules waived
        self.ob = np.zeros((self.ny, self.nx), np.int32)
        self.cy = np.zeros((self.ny, self.nx), bool)
        self.ids = {}

    def oid(self, key):
        return self.ids.setdefault(key, len(self.ids) + 1)

    def _win(self, x0, y0, x1, y1):
        i0, i1 = max(0, int(math.ceil(x0 / R - 1e-9))), min(self.nx, int(math.floor(x1 / R + 1e-9)) + 1)
        j0, j1 = max(0, int(math.ceil(y0 / R - 1e-9))), min(self.ny, int(math.floor(y1 / R + 1e-9)) + 1)
        return slice(j0, max(j0, j1)), slice(i0, max(i0, i1))

    def _caps(self, a, b, r):
        """slices + mask of cells within r of segment ab"""
        (x0, y0), (x1, y1) = a, b
        sl = self._win(min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r)
        ys = np.arange(sl[0].start, sl[0].stop)[:, None] * R
        xs = np.arange(sl[1].start, sl[1].stop)[None, :] * R
        dx, dy = x1 - x0, y1 - y0
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            d2 = (xs - x0) ** 2 + (ys - y0) ** 2
        else:
            t = np.clip(((xs - x0) * dx + (ys - y0) * dy) / l2, 0, 1)
            d2 = (xs - x0 - t * dx) ** 2 + (ys - y0 - t * dy) ** 2
        return sl, d2 <= r * r

    # ---- marking
    def mark_tm(self, a, b, r, track=True):
        sl, m = self._caps(a, b, r + TMDS_GAP)
        self.tm[sl] |= m
        sl, m = self._caps(a, b, r + CLR)
        self.tc[sl] |= m
        if track:                                   # the rules measure from TMDS tracks only
            sl, m = self._caps(a, b, r + SB_GAP + 0.75 * R)
            self.ts[sl] |= m

    def mark_pf(self, c):
        sl, m = self._caps(c, c, PIN_FIELD - R)
        self.pf[sl] |= m

    def mark_rect(self, x0, y0, x1, y1, owner):
        self.ob[self._win(x0, y0, x1, y1)] = owner

    def mark_cy(self, x0, y0, x1, y1):
        self.cy[self._win(x0, y0, x1, y1)] = True

    def mark_caps(self, a, b, r, owner):
        sl, m = self._caps(a, b, r)
        self.ob[sl][m] = owner

    def mark_border(self, w, h, m):
        k = int(round(m / R))
        for a in (self.ob, self.cy):
            a[:k, :] = -1
            a[-k:, :] = -1
            a[:, :k] = -1
            a[:, -k:] = -1

    # ---- queries
    def rect_free(self, x0, y0, x1, y1, tm=True):
        sl = self._win(x0, y0, x1, y1)
        if (sl[0].stop - sl[0].start) * R < y1 - y0 - 0.2 or (sl[1].stop - sl[1].start) * R < x1 - x0 - 0.2:
            return False                                           # outside the board
        return not (self.ob[sl].any() or self.cy[sl].any() or (tm and self.tm[sl].any()))

    def caps_free(self, a, b, r, allow=(), tm=True, sb=False):
        """tm=False waives the TMDS gap, but only inside a pin field; sb adds the sideband gap"""
        sl, m = self._caps(a, b, r)
        tmm = self.tm[sl] if tm else self.tm[sl] & ~self.pf[sl]
        if (self.tc[sl] & m).any() or (tmm & m).any() or (sb and (self.ts[sl] & ~self.pf[sl] & m).any()):
            return False
        v = self.ob[sl][m]
        return bool(np.isin(v, (0,) + tuple(allow)).all())


def pad_rect(pad, grow=0.0):
    bb = pad.GetBoundingBox()
    return (pcbnew.ToMM(bb.GetLeft()) - grow, pcbnew.ToMM(bb.GetTop()) - grow,
            pcbnew.ToMM(bb.GetRight()) + grow, pcbnew.ToMM(bb.GetBottom()) + grow)


class Placer:
    """Nearest-free-spot placement of footprints by courtyard boxes."""

    def __init__(self, pcb, grid, gap=0.3):
        self.pcb, self.g, self.gap = pcb, grid, gap
        self.placed = {}
        self._offs = {}

    def rel_box(self, ref, rot):
        fp = self.pcb.fps[ref]
        pos, o = fp.GetPosition(), fp.GetOrientationDegrees()
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(pcbnew.VECTOR2I(0, 0))
        bb = self.pcb.bbox(ref)
        fp.SetOrientationDegrees(o)
        fp.SetPosition(pos)
        return bb

    def offsets(self, radius, step):
        key = (radius, step)
        if key not in self._offs:
            n = int(radius / step)
            pts = [(i * step, j * step) for i in range(-n, n + 1) for j in range(-n, n + 1)
                   if (i * i + j * j) * step * step <= radius * radius]
            pts.sort(key=lambda p: (p[0] ** 2 + p[1] ** 2, p[1], p[0]))
            self._offs[key] = pts
        return self._offs[key]

    def fits(self, ref, x, y, rot, box=None, gap=None):
        g = (self.gap if gap is None else gap) / 2
        bx0, by0, bx1, by1 = self.rel_box(ref, rot)
        r = (x + bx0 - g, y + by0 - g, x + bx1 + g, y + by1 + g)
        if box and not (r[0] >= box[0] and r[1] >= box[1] and r[2] <= box[2] and r[3] <= box[3]):
            return None
        return r if self.g.rect_free(*r) else None

    def place(self, ref, x, y, rots=(0,), radius=6.0, step=0.2, box=None, gap=None, must=True):
        for dx, dy in self.offsets(radius, step):
            for rot in rots:
                r = self.fits(ref, x + dx, y + dy, rot, box, gap)
                if r:
                    self.pcb.put(ref, x + dx, y + dy, rot)
                    self.g.mark_cy(*r)
                    self.placed[ref] = (x + dx, y + dy, rot)
                    return x + dx, y + dy, rot
        if must:
            raise RuntimeError('no room for %s near (%.2f, %.2f)' % (ref, x, y))
        return None

    def fixed(self, ref, x, y, rot, gap=None):
        """place without search; marks the courtyard even if it collides"""
        g = (self.gap if gap is None else gap) / 2
        self.pcb.put(ref, x, y, rot)
        bx0, by0, bx1, by1 = self.rel_box(ref, rot)
        r = (x + bx0 - g, y + by0 - g, x + bx1 + g, y + by1 + g)
        e = 0.35   # parts may overhang the board edge
        if not self.g.rect_free(max(r[0], e), max(r[1], e), min(r[2], self.g.w - e), min(r[3], self.g.h - e)):
            print('warning: %s overlaps at (%.2f, %.2f)' % (ref, x, y))
        self.g.mark_cy(*r)
        self.placed[ref] = (x, y, rot)


CLR = 0.15             # copper clearance (all netclasses, gen/project.py)


def clr(net):
    return CLR


def net_owner(g, net, ref=None, num=None):
    return g.oid(('net', net)) if net and not net.startswith('unconnected') else g.oid(('pad', ref, num))


def init_grid(pcb, w, h, border=0.3, all_layers=False):
    """grid with every footprint, pad, track and via currently on the board; all_layers also marks
    tracks off F.Cu (for placing vias)"""
    g = Grid(w, h)
    g.mark_border(w, h, border)
    for ref, fp in pcb.fps.items():
        x, y = pcb.pos(ref)
        if abs(x) < 1e-6 and abs(y) < 1e-6:
            continue                                          # not placed yet
        g.mark_cy(*pcb.bbox(ref))
        for p in fp.Pads():
            net = p.GetNetname()
            r = pad_rect(p)
            if is_tmds(net):
                g.tm[g._win(r[0] - TMDS_GAP, r[1] - TMDS_GAP, r[2] + TMDS_GAP, r[3] + TMDS_GAP)] = True
                g.tc[g._win(r[0] - CLR, r[1] - CLR, r[2] + CLR, r[3] + CLR)] = True
                if ref[0] in 'UJD':
                    g.mark_pf(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))
            else:
                g.mark_rect(r[0] - CLR, r[1] - CLR, r[2] + CLR, r[3] + CLR, net_owner(g, net, ref, p.GetNumber()))
    for t in pcb.b.GetTracks():
        net = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            c = (pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y))
            r = pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2
            if is_tmds(net):
                g.mark_tm(c, c, r, track=False)
            else:
                g.mark_caps(c, c, r + CLR, net_owner(g, net))
            continue
        a = (pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y))
        b = (pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y))
        r = pcbnew.ToMM(t.GetWidth()) / 2
        if t.GetLayer() != pcbnew.F_Cu and not all_layers:
            continue                                          # inner/bottom copper: vias check holes only
        if is_tmds(net):
            g.mark_tm(a, b, r)
        else:
            g.mark_caps(a, b, r + CLR, net_owner(g, net))
    return g


def _seg_d(p, a, b):
    (x, y), (x0, y0), (x1, y1) = p, a, b
    dx, dy = x1 - x0, y1 - y0
    l2 = dx * dx + dy * dy
    t = 0 if l2 < 1e-12 else max(0, min(1, ((x - x0) * dx + (y - y0) * dy) / l2))
    return math.hypot(x - x0 - t * dx, y - y0 - t * dy)


def _seg_seg(a, b, c, d):
    return min(_seg_d(a, c, d), _seg_d(b, c, d), _seg_d(c, a, b), _seg_d(d, a, b))


FAN_PARAMS = [(s0, A, bs, bl, swap) for s0 in (0.4, 0.15) for A in (0.71, 1.0, 0.35, 1.41, 2.12, 0.0)
              for bs, bl in ((0.3, 1.0), (0.6, 1.3), (1.0, 1.7), (1.5, 2.2)) for swap in (False, True)]


def fan(pcb, g, ref, pins, t=None, width=0.15, skip=0.8, params=FAN_PARAMS, emit=True, wide=(), why=None):
    """Escape pads `pins` of footprint ref, ordered from the TMDS side outwards, to through vias:
    s0 straight out, a 45 degree step away from the TMDS side (along t), then straight out again,
    vias staggered. TMDS clearance is not checked for the first `skip` mm.
    Returns {pin: (net, (x, y))}."""
    fp = pcb.fps[ref]
    cx, cy = pcb.pos(ref)
    pads = {p.GetNumber(): p for p in fp.Pads()}
    info = []
    for n in pins:
        p = pads[n]
        x0, y0, x1, y1 = pad_rect(p)
        px, py = (x0 + x1) / 2, (y0 + y1) / 2
        if x1 - x0 > y1 - y0:
            d, half = (math.copysign(1, px - cx), 0.0), (x1 - x0) / 2
        else:
            d, half = (0.0, math.copysign(1, py - cy)), (y1 - y0) / 2
        info.append((n, p.GetNetname(), (px, py), d, half))
    d = info[0][3]
    if t is None:
        dx, dy = info[1][2][0] - info[0][2][0], info[1][2][1] - info[0][2][1]
        t = (math.copysign(1, dx), 0.0) if d[0] == 0 else (0.0, math.copysign(1, dy))
    for s0, A, bs, bl, swap in params:
        k = A / math.sqrt(2)
        paths = []
        for i, (n, net, (px, py), dd, half) in enumerate(info):
            E = (px + d[0] * half, py + d[1] * half)
            S = (E[0] + d[0] * s0, E[1] + d[1] * s0)
            D = (S[0] + (d[0] + t[0]) * k, S[1] + (d[1] + t[1]) * k)
            b = (bs, bl)[(i + swap) % 2]
            V = (D[0] + d[0] * b, D[1] + d[1] * b)
            paths.append((n, net, [p for j, p in enumerate([E, S, D, V]) if j == 0 or
                                   math.hypot(p[0] - [E, S, D, V][j - 1][0], p[1] - [E, S, D, V][j - 1][1]) > 1e-6]))
        r = _fan_ok(g, paths, width, skip, wide)
        if r is True:
            break
        if why is not None:
            why.append((s0, A, bs, bl, swap, r))
    else:
        raise RuntimeError('no escape for %s %s' % (ref, pins))
    out = {}
    for n, net, pts in paths:
        w = 0.3 if n in wide else width
        own = net_owner(g, net, ref, n)
        for a, b in zip(pts, pts[1:]):
            g.mark_caps(a, b, w / 2 + CLR, own)
        g.mark_caps(pts[-1], pts[-1], VIA_D / 2 + CLR, own)
        if emit:
            pcb.track(net, pts, pcbnew.F_Cu, w)
            pcb.via(net, *pts[-1])
        out[n] = (net, pts[-1])
    return out


def _split(pts, skip):
    """segments of polyline pts, and the segments beyond arc length skip"""
    segs = list(zip(pts, pts[1:]))
    out, acc = [], 0.0
    for a, b in segs:
        la = math.hypot(b[0] - a[0], b[1] - a[1])
        if acc + la <= skip:
            acc += la
            continue
        if acc < skip:
            f = (skip - acc) / la
            a = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
        out.append((a, b))
        acc += la
    return segs, out


def _fan_ok(g, paths, width, skip, wide):
    for i, (n, net, pts) in enumerate(paths):
        w = 0.3 if n in wide else width
        own = net_owner(g, net)
        sb = is_sb(net)
        V = pts[-1]
        if not g.caps_free(V, V, VIA_D / 2, allow=(own,), tm=False, sb=sb):
            return 'via %s' % n
        segs, segs_tm = _split(pts, skip)
        for a, b in segs:
            if not g.caps_free(a, b, w / 2, allow=(own,), tm=False, sb=sb):
                return 'stub ob %s' % n
        for a, b in segs_tm:
            if not g.caps_free(a, b, w / 2, allow=(own,), sb=sb):
                return 'stub tm %s' % n
        for j, (n2, net2, pts2) in enumerate(paths):
            if j == i or net2 == net:
                continue
            c2 = max(clr(net), clr(net2)) + 0.01
            if math.hypot(V[0] - pts2[-1][0], V[1] - pts2[-1][1]) < VIA_D + c2:
                return 'via-via %s %s' % (n, n2)
            for a, b in zip(pts2, pts2[1:]):
                if _seg_d(V, a, b) < VIA_D / 2 + w / 2 + c2:
                    return 'via-stub %s %s' % (n, n2)
            for a, b in zip(pts, pts[1:]):
                for c, d in zip(pts2, pts2[1:]):
                    if _seg_seg(a, b, c, d) < w + c2:
                        return 'stub-stub %s %s' % (n, n2)
    return True


def _dilate(m, r):
    """binary dilation of m by a disk of r cells"""
    out = m.copy()
    ny, nx = m.shape
    for dj in range(-r, r + 1):
        for di in range(-r, r + 1):
            if di * di + dj * dj > r * r + r or (di == 0 and dj == 0):
                continue
            ys, yd = (slice(0, ny - dj), slice(dj, ny)) if dj >= 0 else (slice(-dj, ny), slice(0, ny + dj))
            xs, xd = (slice(0, nx - di), slice(di, nx)) if di >= 0 else (slice(-di, nx), slice(0, nx + di))
            out[yd, xd] |= m[ys, xs]
    return out


DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]


def pad_end(pcb, ref, num):
    fp = pcb.fps[ref]
    cx, cy = pcb.pos(ref)
    p = [q for q in fp.Pads() if q.GetNumber() == num][0]
    x0, y0, x1, y1 = pad_rect(p)
    px, py = (x0 + x1) / 2, (y0 + y1) / 2
    if x1 - x0 > y1 - y0:
        d, half = (math.copysign(1, px - cx), 0.0), (x1 - x0) / 2
    else:
        d, half = (0.0, math.copysign(1, py - cy)), (y1 - y0) / 2
    return p, (px + d[0] * half, py + d[1] * half), d


def maze(pcb, g, ref, num, reserve=(), win=4.5, w=0.15, skip=0.8, turn=0.6, emit=True, open_=0.0, to=None,
         no_cy=False, vias=()):
    """Grid-routed escape of one pad: shortest 8-direction path with a turn penalty from the pad end
    to the nearest via site, or to pad `to` = (ref, num) (then no via). reserve: rects kept free.
    no_cy: no via inside another footprint's courtyard. vias: same-net via centres to keep the hole
    spacing from."""
    import heapq
    p, E, d = pad_end(pcb, ref, num)
    net = p.GetNetname()
    own = net_owner(g, net, ref, num)
    if to:
        q, T, dt = pad_end(pcb, *to)
        box = (min(E[0], T[0]) - 2, min(E[1], T[1]) - 2, max(E[0], T[0]) + 2, max(E[1], T[1]) + 2)
    else:
        box = (E[0] - win, E[1] - win, E[0] + win, E[1] + win)
    m = 1.0                    # obstacles this far outside the search box still count
    sl = g._win(box[0] - m, box[1] - m, box[2] + m, box[3] + m)
    oy, ox = sl[0].start, sl[1].start
    tm = g.tm[sl].copy()
    pf = g.pf[sl]
    ts = g.ts[sl] if is_sb(net) else np.zeros_like(tm)
    ob = g.ob[sl]
    other = (ob != 0) & (ob != own)
    for r in reserve:
        rs = g._win(*r)
        other[rs[0].start - oy:rs[0].stop - oy, rs[1].start - ox:rs[1].stop - ox] = True
    ny, nx = tm.shape
    ys = np.arange(ny)[:, None] * R + oy * R
    xs = np.arange(nx)[None, :] * R + ox * R
    near = (xs - E[0]) ** 2 + (ys - E[1]) ** 2 <= skip * skip
    if to:
        near |= (xs - T[0]) ** 2 + (ys - T[1]) ** 2 <= skip * skip
    rt = int(math.ceil(w / 2 / R))
    inside = (xs >= box[0] - 1e-6) & (xs <= box[2] + 1e-6) & (ys >= box[1] - 1e-6) & (ys <= box[3] + 1e-6)
    blk = _dilate(other, rt) | (_dilate(tm, rt) & ~(near & pf)) | (_dilate(ts, rt) & ~pf) | \
        _dilate(g.tc[sl], rt) | ~inside
    pr = pad_rect(p, 0.1)
    padm = (xs >= pr[0]) & (xs <= pr[2]) & (ys >= pr[1]) & (ys <= pr[3])
    rv = int(math.ceil(VIA_D / 2 / R))
    ro = int(math.ceil((VIA_D / 2 + open_) / R))
    if to:
        viaok = np.zeros_like(tm)
        tj, ti = int(round(T[1] / R)) - oy, int(round(T[0] / R)) - ox
        viaok[tj, ti] = True
    else:
        viaok = ~(_dilate(other, ro) | (_dilate(tm, ro) & ~pf) | _dilate(g.tc[sl], rv) | (_dilate(ts, ro) & ~pf) |
                  _dilate(padm, rv)) & \
            ((xs - E[0]) ** 2 + (ys - E[1]) ** 2 >= 0.6 ** 2)
        if no_cy:
            b = pcb.bbox(ref)
            mine = (xs >= b[0]) & (xs <= b[2]) & (ys >= b[1]) & (ys <= b[3])
            viaok &= ~(_dilate(g.cy[sl], rv) & ~mine)
        for vx, vy in vias:
            viaok &= (xs - vx) ** 2 + (ys - vy) ** 2 >= HOLE_PITCH ** 2
    si, sj = int(round(E[0] / R)) - ox, int(round(E[1] / R)) - oy
    start = (sj, si, DIRS.index((int(d[0]), int(d[1]))))
    dist = {start: 0.0}
    prev = {}
    pq = [(0.0, start)]
    goal = None
    while pq:
        c, st = heapq.heappop(pq)
        if c > dist.get(st, 1e9):
            continue
        j, i, k = st
        if viaok[j, i] and not (j == sj and i == si):
            goal = st
            break
        for dk in (-1, 0, 1):
            k2 = (k + dk) % 8
            di, dj = DIRS[k2]
            i2, j2 = i + di, j + dj
            if not (0 <= i2 < nx and 0 <= j2 < ny) or blk[j2, i2]:
                continue
            c2 = c + (1.414 if di and dj else 1.0) + (turn if dk else 0.0)
            s2 = (j2, i2, k2)
            if c2 < dist.get(s2, 1e9):
                dist[s2] = c2
                prev[s2] = st
                heapq.heappush(pq, (c2, s2))
    if goal is None:
        raise RuntimeError('maze: no escape for %s.%s' % (ref, num))
    cells = [goal]
    while cells[-1] in prev:
        cells.append(prev[cells[-1]])
    cells.reverse()
    pts = [E]
    keep = [cells[0]] + [cells[n] for n in range(1, len(cells) - 1) if cells[n][2] != cells[n + 1][2]] + [cells[-1]]
    for j, i, _ in keep[1:]:
        pts.append(((i + ox) * R, (j + oy) * R))
    pts = [q for n, q in enumerate(pts) if n == 0 or math.hypot(q[0] - pts[n - 1][0], q[1] - pts[n - 1][1]) > 1e-6]
    for a, b in zip(pts, pts[1:]):
        g.mark_caps(a, b, w / 2 + CLR, own)
    if not to:
        g.mark_caps(pts[-1], pts[-1], VIA_D / 2 + CLR, own)
    if emit:
        pcb.track(net, pts, pcbnew.F_Cu, w)
        if not to:
            pcb.via(net, *pts[-1])
    return net, pts


def escape_group(pcb, g, ref, pins, skip=0.8, **kw):
    """regular fan if it fits, else maze escapes (several pin orders and via-site openness)"""
    try:
        return fan(pcb, g, ref, pins, skip=skip, **kw)
    except RuntimeError:
        pass
    ends = {n: pad_end(pcb, ref, n) for n in pins}
    for open_ in (0.4, 0.2, 0.0):
        for order in (list(reversed(pins)), list(pins)):
            snap = g.ob.copy()
            done = {}
            try:
                for n in order:
                    res = []
                    for m in pins:
                        if m == n or m in done:
                            continue
                        _, (ex, ey), d = ends[m]
                        a, b = (ex + d[0] * 0.05, ey + d[1] * 0.05), (ex + d[0] * 0.6, ey + d[1] * 0.6)
                        res.append((min(a[0], b[0]) - 0.1, min(a[1], b[1]) - 0.1,
                                    max(a[0], b[0]) + 0.1, max(a[1], b[1]) + 0.1))
                    done[n] = maze(pcb, g, ref, n, reserve=res, emit=False, open_=open_, skip=skip)
            except RuntimeError:
                g.ob = snap
                continue
            out = {}
            for n, (net, pts) in done.items():
                pcb.track(net, pts, pcbnew.F_Cu, 0.15)
                pcb.via(net, *pts[-1])
                out[n] = (net, pts[-1])
            return out
    raise RuntimeError('no escape for %s %s' % (ref, pins))
