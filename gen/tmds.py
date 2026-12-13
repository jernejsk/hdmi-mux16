"""Scripted TMDS bundle geometry.

A bundle follows a centreline polyline C (45/90 degree corners). Every conductor is described by
its offset o(s) from C as a piecewise-linear function of the arc length s along C (positive =
left of travel). Breakpoints with equal s and different o give a step perpendicular to C, so
45 degree jogs (slope 1) and chamfered bumps are plain breakpoint lists. Offsets must be constant
across a corner of C; the conductor's corner point is then the miter of the two offset lines,
which keeps the perpendicular spacing of all conductors exactly.
"""
import math

W, S = 0.15, 0.35            # 100 ohm edge-coupled microstrip, JLC04161H-3313
SEP = W + S                  # P/N centre distance
T225 = math.tan(math.radians(22.5))


def unit(dx, dy):
    l = math.hypot(dx, dy)
    return dx / l, dy / l


def lnorm(u):
    """left-of-travel normal in board coordinates (y down)"""
    return u[1], -u[0]


class Line:
    def __init__(self, pts):
        self.pts = [tuple(p) for p in pts]
        self.s = [0.0]
        self.u = []
        for (x0, y0), (x1, y1) in zip(self.pts, self.pts[1:]):
            self.s.append(self.s[-1] + math.hypot(x1 - x0, y1 - y0))
            self.u.append(unit(x1 - x0, y1 - y0))
        self.len = self.s[-1]
        self.corners = self.s[1:-1]

    def seg(self, s):
        for k in range(len(self.u)):
            if s <= self.s[k + 1] + 1e-9:
                return k
        return len(self.u) - 1

    def at(self, s, o):
        k = self.seg(s)
        x0, y0 = self.pts[k]
        u = self.u[k]
        n = lnorm(u)
        t = s - self.s[k]
        return x0 + u[0] * t + n[0] * o, y0 + u[1] * t + n[1] * o

    def miter(self, k, o):
        """offset point at interior vertex k (1..n-2)"""
        n1, n2 = lnorm(self.u[k - 1]), lnorm(self.u[k])
        d = 1 + n1[0] * n2[0] + n1[1] * n2[1]
        x, y = self.pts[k]
        return x + o * (n1[0] + n2[0]) / d, y + o * (n1[1] + n2[1]) / d

    def project(self, x, y):
        """arc length of the nearest centreline point"""
        best = (1e9, 0.0)
        for k, ((x0, y0), u) in enumerate(zip(self.pts, self.u)):
            t = (x - x0) * u[0] + (y - y0) * u[1]
            t = min(max(t, 0.0), self.s[k + 1] - self.s[k])
            px, py = x0 + u[0] * t, y0 + u[1] * t
            d = math.hypot(x - px, y - py)
            if d < best[0]:
                best = (d, self.s[k] + t)
        return best[1]

    def retreat(self, k, o):
        """how far an offset conductor's corner point lies from the vertex, along the line"""
        return abs(o * math.tan(math.radians(self.turn(k)) / 2))

    def turn(self, k):
        """signed turn angle at vertex k, + = left"""
        a, b = self.u[k - 1], self.u[k]
        return math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1])) * -1


class Cond:
    """One conductor: net + offset breakpoints [(s, o), ...] (s non-decreasing)."""

    def __init__(self, net, o0):
        self.net = net
        self.bp = [(0.0, o0)]

    @property
    def o(self):
        return self.bp[-1][1]

    def jog(self, s, o_new):
        """45 degree move to o_new starting at s"""
        if abs(o_new - self.o) < 1e-9:
            return
        self.hold(s)
        self.bp.append((s + abs(o_new - self.o), o_new))

    def hold(self, s):
        if s < self.bp[-1][0] - 1e-9:
            raise ValueError('%s: breakpoint at s=%.3f before %.3f' % (self.net, s, self.bp[-1][0]))
        if s > self.bp[-1][0] + 1e-9:
            self.bp.append((s, self.o))

    def bump(self, s, h, side, c=0.05, t=0.15):
        """chamfered rectangular bump of height h on side (+1 left / -1 right) starting at s.
        Extra length 2h - 4c(2 - sqrt2)."""
        o = self.o
        self.hold(s)
        self.bp += [(s + c, o + side * c), (s + c, o + side * (h - c)), (s + 2 * c, o + side * h),
                    (s + 2 * c + t, o + side * h), (s + 3 * c + t, o + side * (h - c)),
                    (s + 3 * c + t, o + side * c), (s + 4 * c + t, o)]
        return 4 * c + t

    def value(self, s):
        bp = self.bp
        if s <= bp[0][0]:
            return bp[0][1]
        for (s0, o0), (s1, o1) in zip(bp, bp[1:]):
            if s0 - 1e-9 <= s <= s1 + 1e-9 and s1 > s0:
                return o0 + (o1 - o0) * (s - s0) / (s1 - s0)
        return bp[-1][1]

    def points(self, line):
        end = line.len
        bp = list(self.bp)
        if bp[-1][0] > end + 1e-6:
            raise ValueError('%s: breakpoint at s=%.3f past the end %.3f' % (self.net, bp[-1][0], end))
        if end > bp[-1][0] + 1e-9:
            bp.append((end, bp[-1][1]))
        items = [(s, 0, o) for s, o in bp if s <= end + 1e-9]
        for k, sc in enumerate(line.corners, start=1):
            items.append((sc, 1, k))
        items.sort(key=lambda it: (it[0], it[1] if it[1] else 0))
        pts = []
        for s, kind, v in sorted(items, key=lambda it: it[0]):
            if kind == 1:
                o = self.value(s)
                for ds in (-1e-3, 1e-3):
                    if abs(self.value(s + ds) - o) > 1e-6:
                        raise ValueError('%s: offset changes across corner at s=%.3f' % (self.net, s))
                pts.append((s, line.miter(v, o)))
            else:
                pts.append((s, line.at(s, v)))
        # every step must advance along the centreline (else a jog sits inside a miter retreat)
        for (sa, (x0, y0)), (sb, (x1, y1)) in zip(pts, pts[1:]):
            if sb - sa < 1e-6:
                continue
            u = line.u[line.seg((sa + sb) / 2)]
            if (x1 - x0) * u[0] + (y1 - y0) * u[1] < -1e-6:
                raise ValueError('%s: conductor runs backwards near s=%.2f' % (self.net, sa))
        out = [pts[0][1]]
        for _, p in pts[1:]:
            if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 1e-4:
                out.append(p)
        return out


def length(pts):
    return sum(math.hypot(x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(pts, pts[1:]))


def bump_plan(extra, hmax, c=0.05, t=0.15):
    """number of bumps and their height for a given extra length"""
    emax = 2 * hmax - 4 * c * (2 - math.sqrt(2))
    n = max(1, math.ceil(extra / emax - 1e-6))
    h = (extra / n + 4 * c * (2 - math.sqrt(2))) / 2
    return n, h, 4 * c + t


class Bundle:
    """Pairs along one centreline. pairs: list of (Pnet, Nnet, oP0, oN0) start offsets."""

    def __init__(self, pts, pairs):
        self.line = Line(pts)
        self.pairs = []
        for p, n, op, on in pairs:
            self.pairs.append((Cond(p, op), Cond(n, on)))

    def conds(self):
        return [c for pr in self.pairs for c in pr]

    def pair_to(self, s, centres, sep=SEP):
        """symmetric P/N move to sep around the current pair centre, then pair centres to
        `centres` (list or None) at s + max P/N move. Returns s after the moves."""
        s1 = s
        for cp, cn in self.pairs:
            c = (cp.o + cn.o) / 2
            sp = 1 if cp.o > cn.o else -1
            d = abs(cp.o - c - sp * sep / 2)
            cp.jog(s, c + sp * sep / 2)
            cn.jog(s, c - sp * sep / 2)
            s1 = max(s1, s + d)
        if centres is None:
            return s1
        return self.centres_to(s1, centres)

    def centres_to(self, s, centres):
        """move pair centres to `centres` with 45 degree jogs starting at s. Conductors moving the
        same way are staggered like a mitered corner, so their perpendicular spacing holds."""
        moves = []
        for (cp, cn), c in zip(self.pairs, centres):
            d = c - (cp.o + cn.o) / 2
            if abs(d) > 1e-9:
                moves += [(cp, d), (cn, d)]
        s1 = s
        for sgn in (1, -1):
            grp = [(c, d) for c, d in moves if d * sgn > 0]
            if not grp:
                continue
            ref = max(c.o * sgn for c, _ in grp)
            for c, d in grp:
                st = s + T225 * (ref - c.o * sgn)
                c.jog(st, c.o + d)
                s1 = max(s1, st + abs(d))
        return s1

    def fan_to(self, s, centres):
        """move pair centres to `centres` over one common length (the largest move at 45 degrees),
        so the gaps between pairs open evenly. P/N of a pair are mitered."""
        moves = [((cp, cn), c - (cp.o + cn.o) / 2) for (cp, cn), c in zip(self.pairs, centres)]
        L = max(abs(d) for _, d in moves)
        s1 = s
        for pair, d in moves:
            if abs(d) < 1e-9:
                continue
            sgn = 1 if d > 0 else -1
            t = math.tan(math.atan(abs(d) / L) / 2)
            ref = max(c.o * sgn for c in pair)
            for c in pair:
                st = s + t * (ref - c.o * sgn)
                c.hold(st)
                c.bp.append((st + L, c.o + d))
                s1 = max(s1, st + L)
        return s1

    def skew(self, ks):
        """per pair: length P - N added by the centreline corners ks"""
        out = []
        for cp, cn in self.pairs:
            d = 0.0
            for k in ks:
                sc = self.line.s[k]
                th = math.radians(self.line.turn(k))
                d += -2 * (cp.value(sc) - cn.value(sc)) * math.tan(th / 2)
            out.append(d)
        return out

    def compensate(self, ks, after=None, before=None, hmax=0.2, gap=0.1):
        """bumps on the shorter conductor of every pair for the skew of corners ks, placed on the
        straight after the last corner (`after`: earliest s) or ending before the first one
        (`before`: latest end s, default the first corner's retreat). Returns (s_start, s_end)."""
        line = self.line
        ret = max(line.retreat(k, c.value(line.s[k])) for k in ks for c in self.conds()) + 0.25
        plans = []
        need = 0.0
        for (cp, cn), d in zip(self.pairs, self.skew(ks)):
            if abs(d) < 0.02:
                plans.append(None)
                continue
            n, h, step = bump_plan(abs(d), hmax)
            plans.append((cp, cn, d, n, h, step))
            need = max(need, n * (step + gap))
        if after is not None:
            place = max(after, line.s[max(ks)] + ret)
        else:
            lim = line.s[min(ks)] - ret
            place = (lim if before is None else min(before, lim)) - need
        for pl in plans:
            if pl is None:
                continue
            cp, cn, d, n, h, step = pl
            short, other = (cn, cp) if d > 0 else (cp, cn)
            side = 1 if short.value(place) > other.value(place) else -1
            ss = place
            for _ in range(n):
                short.bump(ss, h, side)
                ss += step + gap
            other.hold(ss)
        return place, place + need

    def compensate_corner(self, k, place, hmax=0.2):
        """bumps (from arc length `place`) on the inner conductor of every pair for the skew of
        centreline corner k (1-based vertex index): -2 (oP - oN) tan(theta / 2)."""
        line = self.line
        sc = line.s[k]
        th = math.radians(line.turn(k))
        ret = max(line.retreat(k, c.value(sc)) for c in self.conds()) + 0.25
        if place >= sc:
            place = max(place, sc + ret)
        s_end = place
        for cp, cn in self.pairs:
            d = -2 * (cp.value(sc) - cn.value(sc)) * math.tan(th / 2)
            if abs(d) < 0.02:
                continue
            short, other = (cn, cp) if d > 0 else (cp, cn)
            side = 1 if short.value(place) > other.value(place) else -1
            n, h, step = bump_plan(abs(d), hmax)
            ss = place
            for _ in range(n):
                short.bump(ss, h, side)
                ss += step + 0.1
            other.hold(ss)
            s_end = max(s_end, ss)
        if place < sc and s_end > sc - ret:
            raise ValueError('pre-compensation for corner %d ends too late (%.2f > %.2f)' % (k, s_end, sc - ret))
        return s_end
