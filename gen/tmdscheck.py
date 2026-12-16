#!/usr/bin/env python3
"""Exact check of the TMDS spacing rules of hw/*/*.kicad_dru, with the pin-field exception.

python3 gen/tmdscheck.py <board.kicad_pcb> [-v]

Rules (F.Cu and B.Cu, edge to edge, from a TMDS track or via to a track or via of another net):
  sideband (DDC / HPD / CEC)   >= 1.0 mm
  three dedicated row return vias >= 0.18 mm
  any other net, GND included  >= 0.5 mm
Copper within PIN_FIELD of a TMDS pad of a U, J or D part is exempt: escapes start there between the
pairs. A track is checked piece by piece, so only its part inside the pin field is exempt.
"""
import collections
import fnmatch
import math
import sys

import numpy as np
import pcbnew

PIN_FIELD = 2.0
STEP = 0.05
SB_GAP, ANY_GAP = 1.0, 0.5
SIDEBAND = ('*_SCL', '*_SDA', '*HPD*', '*_CEC', '*SCL', '*SDA')
TOL = 0.001


def is_tmds(net):
    return len(net) > 3 and net[-3:-1] in ('CK', 'D0', 'D1', 'D2') and net[-1] in 'PN'


def gap_of(net):
    return SB_GAP if any(fnmatch.fnmatchcase(net, p) for p in SIDEBAND) else ANY_GAP


def mm(v):
    return pcbnew.ToMM(v)


def check(path):
    b = pcbnew.LoadBoard(path)
    return check_layer(b, pcbnew.F_Cu) + check_layer(b, pcbnew.B_Cu)


def check_layer(b, layer):
    pads = np.array([(mm(p.GetPosition().x), mm(p.GetPosition().y)) for f in b.GetFootprints()
                     if f.GetReference()[0] in 'UJD' for p in f.Pads() if is_tmds(p.GetNetname())])
    tm = []                                       # (ax, ay, bx, by, half width)
    for t in b.GetTracks():
        if not is_tmds(t.GetNetname()):
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
            tm.append((x, y, x, y, mm(t.GetWidth(layer)) / 2))
        elif t.GetLayer() == layer:
            tm.append((mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y),
                       mm(t.GetWidth()) / 2))
    if not tm:
        return []
    tm = np.array(tm)
    cell = 3.0
    buckets = collections.defaultdict(list)
    for k, (ax, ay, bx, by, _) in enumerate(tm):
        for i in range(int(min(ax, bx) // cell) - 1, int(max(ax, bx) // cell) + 2):
            for j in range(int(min(ay, by) // cell) - 1, int(max(ay, by) // cell) + 2):
                buckets[(i, j)].append(k)
    # Intentional reference stitches between adjacent pairs. Only the
    # three locked GND vias on these bisectors have a reduced clearance.
    stitches = set()
    if any(t.GetNetname() == 'MUX_D0P' and t.Type() == pcbnew.PCB_VIA_T for t in b.GetTracks()):
        from transition import banks
        row, _ = banks(b)
        for k in (1, 3, 5):
            stitches.add((round((row[k][0]+row[k+1][0])/2, 4), round(row[k][1]-.5025, 4)))
    hits = []
    for t in b.GetTracks():
        net = t.GetNetname()
        if is_tmds(net) or not t.IsOnLayer(layer):
            continue
        gap = gap_of(net)
        if t.Type() == pcbnew.PCB_VIA_T:
            pts = [(mm(t.GetPosition().x), mm(t.GetPosition().y))]
            hw = mm(t.GetWidth(layer)) / 2
            kind = 'via'
            if net == 'GND' and t.IsLocked() and tuple(round(v, 4) for v in pts[0]) in stitches:
                gap = .18
        else:
            ax, ay, bx, by = mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y)
            n = max(1, int(math.ceil(math.hypot(bx - ax, by - ay) / STEP)))
            pts = [(ax + (bx - ax) * k / n, ay + (by - ay) * k / n) for k in range(n + 1)]
            hw = mm(t.GetWidth()) / 2
            kind = 'track'
        worst = None
        for x, y in pts:
            if len(pads) and ((pads[:, 0] - x) ** 2 + (pads[:, 1] - y) ** 2).min() < PIN_FIELD ** 2:
                continue
            ks = buckets.get((int(x // cell), int(y // cell)))
            if not ks:
                continue
            s = tm[ks]
            dx, dy = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
            l2 = np.maximum(dx * dx + dy * dy, 1e-12)
            u = np.clip(((x - s[:, 0]) * dx + (y - s[:, 1]) * dy) / l2, 0, 1)
            d = np.hypot(s[:, 0] + u * dx - x, s[:, 1] + u * dy - y) - s[:, 4] - hw
            k = int(d.argmin())
            if d[k] < gap - TOL and (worst is None or d[k] < worst[0]):
                worst = (float(d[k]), x, y)
        if worst:
            hits.append((net, kind, t.IsLocked(), gap, worst[0], worst[1], worst[2]))
    return hits


def main():
    hits = check(sys.argv[1])
    agg = collections.defaultdict(list)
    for net, kind, locked, gap, d, x, y in hits:
        agg[('GND' if net == 'GND' else 'sideband' if gap == SB_GAP else 'other',
             kind, 'locked' if locked else 'router')].append((d, net, x, y))
    print('TMDS spacing: %d items too close (pin field %.1f mm exempt)' % (len(hits), PIN_FIELD))
    for k, v in sorted(agg.items()):
        v.sort()
        print('  %-8s %-5s %-6s %3d  worst %.3f mm  %s @%.2f,%.2f' % (k + (len(v),) + v[0]))
    if '-v' in sys.argv:
        for h in sorted(hits, key=lambda h: h[4]):
            print('%-14s %-5s %-6s gap %.3f < %.1f @%.2f,%.2f' % (h[0], h[1], 'locked' if h[2] else 'router',
                                                               h[4], h[3], h[5], h[6]))
    return 1 if hits else 0


if __name__ == '__main__':
    sys.exit(main())
